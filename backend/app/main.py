from __future__ import annotations

import csv
import io
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import create_tables, get_db
from app.models import Account, AccountContact, AccountSignal, ApplicationDraft, AuditEvent, CandidateProfile, Job, JobSource, OutreachActivity
from app.schemas import (
    AccountContactPayload,
    AccountPayload,
    AccountSignalPayload,
    ApplicationEditPayload,
    CandidateProfilePayload,
    JobSourcePayload,
    ManualJobPayload,
    OutreachActivityPayload,
    ReviewActionPayload,
    SourceSyncResponse,
)
from app.services.discovery import audit, persist_normalized_job, sync_all_sources, sync_source
from app.connectors.base import NormalizedJob
from app.services.tailoring import build_materials
from app.services.source_catalog import ensure_adzuna_presets, finance_catalog_sources, install_open_public_leads, install_starter_sources, repair_known_sources
from app.services.edgar_triggers import TRIGGER_BY_KEY, last_attempt, last_scan, run_trigger_scan
from app.connectors.gmail_alerts import check_gmail_login
from app.services.sec_watch import sync_all_sec_accounts, sync_sec_account
from app.services.source_input import normalize_source_input
from app.services.account_catalog import install_account_radar_targets
from app.services.source_coverage import coverage_status
from app.services.sec_scan_jobs import execute_job, latest_job, queue_scan, reserve_scan

settings = get_settings()
app = FastAPI(title="Finance Job Command Center", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def event_dict(event: AuditEvent) -> dict:
    return {"id": event.id, "entity_type": event.entity_type, "entity_id": event.entity_id, "event_type": event.event_type, "detail": event.detail, "created_at": event.created_at}


def profile_dict(profile: CandidateProfile) -> dict:
    return {
        "id": profile.id,
        "full_name": profile.full_name,
        "email": profile.email,
        "phone": profile.phone,
        "linkedin_url": profile.linkedin_url,
        "website_url": profile.website_url,
        "location": profile.location,
        "headline": profile.headline,
        "work_authorization": profile.work_authorization,
        "notice_period": profile.notice_period,
        "resume_filename": profile.resume_filename,
        "target_titles": profile.target_titles,
        "skills": profile.skills,
        "standard_answers": profile.standard_answers,
        "minimum_hourly_rate": profile.minimum_hourly_rate,
        "minimum_annual_base": profile.minimum_annual_base,
        "hybrid_zip": profile.hybrid_zip,
        "hybrid_radius_miles": profile.hybrid_radius_miles,
        "updated_at": profile.updated_at,
    }


def source_dict(source: JobSource) -> dict:
    return {
        "id": source.id, "name": source.name, "source_type": source.source_type, "identifier": source.identifier,
        "region": source.region, "enabled": source.enabled, "config": source.config, "last_synced_at": source.last_synced_at,
        "last_sync_status": source.last_sync_status, "last_error": source.last_error,
    }


def account_score(account: Account) -> int:
    return account.service_fit_score + account.trigger_score + account.reachability_score + account.practical_fit_score


def signal_dict(signal: AccountSignal) -> dict:
    return {
        "id": signal.id, "account_id": signal.account_id, "source_type": signal.source_type, "category": signal.category,
        "title": signal.title, "summary": signal.summary, "source_url": signal.source_url, "observed_at": signal.observed_at,
        "signal_date": signal.signal_date, "weight": signal.weight, "source_key": signal.source_key,
    }


def contact_dict(contact: AccountContact) -> dict:
    return {
        "id": contact.id, "account_id": contact.account_id, "name": contact.name, "role": contact.role,
        "email": contact.email, "phone": contact.phone, "linkedin_url": contact.linkedin_url,
        "data_source": contact.data_source, "notes": contact.notes, "created_at": contact.created_at,
    }


def activity_dict(activity: OutreachActivity) -> dict:
    return {
        "id": activity.id, "account_id": activity.account_id, "activity_type": activity.activity_type,
        "outcome": activity.outcome, "notes": activity.notes, "next_action": activity.next_action,
        "next_action_at": activity.next_action_at, "created_at": activity.created_at,
    }


def account_dict(account: Account, include_detail: bool = False) -> dict:
    data = {
        "id": account.id, "name": account.name, "website_url": account.website_url, "ticker": account.ticker, "cik": account.cik,
        "industry": account.industry, "ownership": account.ownership, "headquarters": account.headquarters,
        "target_service": account.target_service, "outreach_stage": account.outreach_stage,
        "service_fit_score": account.service_fit_score, "trigger_score": account.trigger_score,
        "reachability_score": account.reachability_score, "practical_fit_score": account.practical_fit_score,
        "account_score": account_score(account), "next_action": account.next_action, "next_action_at": account.next_action_at,
        "last_contacted_at": account.last_contacted_at, "notes": account.notes, "created_at": account.created_at, "updated_at": account.updated_at,
    }
    if include_detail:
        data["signals"] = [signal_dict(signal) for signal in sorted(account.signals, key=lambda item: (item.signal_date or item.observed_at), reverse=True)]
        data["contacts"] = [contact_dict(contact) for contact in sorted(account.contacts, key=lambda item: item.created_at, reverse=True)]
        data["activities"] = [activity_dict(activity) for activity in sorted(account.activities, key=lambda item: item.created_at, reverse=True)]
    return data


def job_dict(job: Job, include_draft: bool = False) -> dict:
    data = {
        "id": job.id, "source_id": job.source_id, "source_type": job.source_type, "external_id": job.external_id,
        "company": job.company, "title": job.title, "apply_url": job.apply_url, "location_text": job.location_text,
        "workplace_type": job.workplace_type, "country_code": job.country_code, "description_text": job.description_text,
        "salary_text": job.salary_text, "salary_min_annual": job.salary_min_annual, "salary_max_annual": job.salary_max_annual,
        "hourly_equivalent": job.hourly_equivalent, "compensation_verified": job.compensation_verified,
        "compensation_confidence": job.compensation_confidence, "location_verified": job.location_verified,
        "freshness_verified": job.freshness_verified, "qualification_status": job.qualification_status,
        "qualification_reason": job.qualification_reason, "match_score": job.match_score, "match_summary": job.match_summary,
        "match_payload": job.match_payload, "source_updated_at": job.source_updated_at, "observed_at": job.observed_at,
        "created_at": job.created_at, "updated_at": job.updated_at,
    }
    if include_draft and job.application:
        data["application"] = draft_dict(job.application)
    return data


def draft_dict(draft: ApplicationDraft) -> dict:
    return {
        "id": draft.id, "job_id": draft.job_id, "state": draft.state, "cover_letter": draft.cover_letter,
        "resume_bullet_plan": draft.resume_bullet_plan, "question_answers": draft.question_answers,
        "reviewer_notes": draft.reviewer_notes, "application_packet_path": draft.application_packet_path,
        "autofill_state": draft.autofill_state, "screenshot_path": draft.screenshot_path,
        "submitted_at": draft.submitted_at, "updated_at": draft.updated_at,
    }


def get_profile_or_seed(db: Session) -> CandidateProfile:
    profile = db.scalar(select(CandidateProfile).order_by(CandidateProfile.id.asc()))
    if profile:
        return profile
    payload: dict[str, Any] = {}
    if settings.seed_profile_path.exists():
        payload = json.loads(settings.seed_profile_path.read_text())
    profile = CandidateProfile(
        full_name=payload.get("full_name", ""), email=payload.get("email", ""), phone=payload.get("phone", ""),
        location=payload.get("location", ""), website_url=payload.get("website_url", ""), headline=payload.get("headline", ""),
        work_authorization=payload.get("work_authorization", ""), notice_period=payload.get("notice_period", ""),
        target_titles=payload.get("target_titles", []), skills=payload.get("skills", []),
        standard_answers=payload.get("standard_answers", {}), minimum_hourly_rate=payload.get("minimum_hourly_rate", settings.default_min_hourly_rate),
        minimum_annual_base=payload.get("minimum_annual_base", settings.default_min_annual_base),
        hybrid_zip=payload.get("hybrid_zip", settings.default_hybrid_zip), hybrid_radius_miles=payload.get("hybrid_radius_miles", settings.default_hybrid_radius_miles),
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    audit(db, "profile", str(profile.id), "seeded", {"source": "local seed profile"})
    db.commit()
    return profile


def extract_resume_text(path: Path) -> str:
    """Keep resume content local while making standard text/PDF uploads useful to matching."""
    if path.suffix.lower() in {".txt", ".md"}:
        return path.read_text(errors="replace")[:100_000]
    if path.suffix.lower() == ".pdf":
        try:
            result = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True, check=True, timeout=30)
            return result.stdout[:100_000]
        except (FileNotFoundError, subprocess.SubprocessError):
            return ""
    return ""


@app.on_event("startup")
def startup() -> None:
    create_tables()
    with next(get_db()) as db:
        get_profile_or_seed(db)
        repair_known_sources(db)
        ensure_adzuna_presets(db, settings.adzuna_ready)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok", "submission_mode": "review_first", "schedule_enabled": settings.scheduled_discovery_enabled,
        "gmail_configured": settings.gmail_configured, "gmail_ready": settings.gmail_ready and _gmail_last_ok(),
        "sec_ready": settings.sec_ready, "adzuna_ready": settings.adzuna_ready, "trigger_scan_scheduled": settings.trigger_scan_scheduled,
    }


def _gmail_last_ok() -> bool:
    """Intake is not ready when the Gmail source is missing, paused, or last failed.

    This is an operational readiness flag, not a sign-in probe. /gmail/status performs
    the real authentication check; health must remain a fast, network-free check.
    """
    with next(get_db()) as db:
        source = db.scalar(select(JobSource).where(JobSource.source_type == "gmail_alert"))
        return bool(source and source.enabled and source.last_sync_status != "error")


@app.get("/api/profile")
def get_profile(db: Session = Depends(get_db)) -> dict:
    return profile_dict(get_profile_or_seed(db))


@app.put("/api/profile")
def update_profile(payload: CandidateProfilePayload, db: Session = Depends(get_db)) -> dict:
    profile = get_profile_or_seed(db)
    for key, value in payload.model_dump().items():
        setattr(profile, key, value)
    audit(db, "profile", str(profile.id), "updated", {"fields": list(payload.model_dump().keys())})
    db.commit()
    db.refresh(profile)
    return profile_dict(profile)


@app.post("/api/profile/resume")
def upload_resume(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    allowed = {".pdf", ".txt", ".md", ".doc", ".docx"}
    extension = Path(file.filename or "").suffix.lower()
    if extension not in allowed:
        raise HTTPException(400, "Upload a PDF, text, Markdown, or Word resume.")
    directory = Path(settings.local_data_dir) / "uploads"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"resume{extension}"
    with target.open("wb") as output:
        shutil.copyfileobj(file.file, output)
    profile = get_profile_or_seed(db)
    profile.resume_filename = target.name
    profile.resume_text = extract_resume_text(target)
    audit(db, "profile", str(profile.id), "resume_uploaded", {"filename": target.name})
    db.commit()
    return {"status": "stored_local", "filename": target.name}


@app.get("/api/sources")
def list_sources(db: Session = Depends(get_db)) -> list[dict]:
    return [source_dict(source) for source in db.scalars(select(JobSource).order_by(JobSource.created_at.desc())).all()]


@app.get("/api/source-coverage")
def source_coverage() -> dict:
    """Explain supported private-sector intake lanes without suggesting restricted-board scraping."""
    return coverage_status(settings)


@app.get("/api/sources/parse-url")
def parse_source_url(url: str, source_type: str = "greenhouse") -> dict:
    """Show what will be saved when a user pastes a supported public careers URL."""
    parsed = normalize_source_input(source_type, url)
    return {"source_type": parsed.source_type, "identifier": parsed.identifier, "detected_from_url": parsed.detected_from_url}


@app.post("/api/sources/catalog")
def install_catalog(db: Session = Depends(get_db)) -> dict:
    """Install, immediately synchronize, and visibly report the finance-focused starter set."""
    result = install_starter_sources(db)
    sync_results = [sync_source(db, source) for source in finance_catalog_sources(db)]
    public_leads = install_open_public_leads(db)
    fetched = sum(item.get("count", 0) for item in sync_results)
    errors = [item["source"] for item in sync_results if item["status"] == "error"]
    result.update({
        "results": sync_results,
        "public_leads": public_leads,
        "detail": (
            f"Finance Focus catalog installed and checked now: {len(sync_results)} public boards, "
            f"{fetched} listings fetched, and {len(public_leads['created'])} open public lead(s) added."
        ) + (f" Sources needing attention: {', '.join(errors)}." if errors else ""),
    })
    audit(db, "source_catalog", "finance_focus_v2", "installed_and_synced", result)
    db.commit()
    return result


@app.post("/api/sources")
def create_source(payload: JobSourcePayload, db: Session = Depends(get_db)) -> dict:
    data = payload.model_dump()
    normalized = normalize_source_input(data["source_type"], data["identifier"])
    data["source_type"] = normalized.source_type
    data["identifier"] = normalized.identifier
    if not data["identifier"]:
        raise HTTPException(400, "Enter a provider-specific identifier or paste a public Greenhouse, Lever, Ashby, or SmartRecruiters careers URL.")
    source = JobSource(**data)
    db.add(source)
    db.commit()
    db.refresh(source)
    audit(db, "source", str(source.id), "created", {"source_type": source.source_type, "identifier": source.identifier})
    db.commit()
    return source_dict(source)


@app.put("/api/sources/{source_id}")
def update_source(source_id: int, payload: JobSourcePayload, db: Session = Depends(get_db)) -> dict:
    source = db.get(JobSource, source_id)
    if not source:
        raise HTTPException(404, "Source not found")
    data = payload.model_dump()
    normalized = normalize_source_input(data["source_type"], data["identifier"])
    data["source_type"] = normalized.source_type
    data["identifier"] = normalized.identifier
    if not data["identifier"]:
        raise HTTPException(400, "Enter a provider-specific identifier or paste a public Greenhouse, Lever, Ashby, or SmartRecruiters careers URL.")
    if data["source_type"] == source.source_type:
        data["config"] = {**(source.config or {}), **data["config"]}
    for key, value in data.items():
        setattr(source, key, value)
    audit(db, "source", str(source.id), "updated", {"source_type": source.source_type})
    db.commit()
    db.refresh(source)
    return source_dict(source)


@app.post("/api/sources/{source_id}/sync", response_model=SourceSyncResponse)
def sync_one_source(source_id: int, db: Session = Depends(get_db)) -> SourceSyncResponse:
    source = db.get(JobSource, source_id)
    if not source:
        raise HTTPException(404, "Source not found")
    result = sync_source(db, source)
    detail = f"{source.name}: {result['status']} — {result.get('count', 0)} published roles fetched."
    return SourceSyncResponse(status=result["status"], detail=detail, results=[result])


@app.post("/api/discovery/run", response_model=SourceSyncResponse)
def run_discovery(db: Session = Depends(get_db)) -> SourceSyncResponse:
    count = db.scalar(select(func.count(JobSource.id)).where(JobSource.enabled.is_(True))) or 0
    if count == 0:
        raise HTTPException(400, "Install the starter catalog or add at least one enabled Greenhouse, Lever, Ashby, Adzuna, or Gmail-alert source before running discovery.")
    results = sync_all_sources(db)
    succeeded = sum(1 for item in results if item["status"] == "success")
    errors = [item["source"] for item in results if item["status"] == "error"]
    fetched = sum(item.get("count", 0) for item in results)
    totals = {key: sum(item.get(key, 0) for item in results) for key in ("new", "updated", "unchanged", "excluded", "potential", "preserved")}
    detail = f"Discovery finished: {fetched} published roles fetched from {succeeded}/{count} sources."
    detail += f" {totals['new']} new, {totals['updated']} updated, {totals['unchanged']} unchanged; {totals['potential']} pay-to-verify, {totals['excluded']} excluded, {totals['preserved']} manual states preserved."
    if errors:
        detail += " Sources needing attention: " + ", ".join(errors) + "."
    return SourceSyncResponse(status="complete" if not errors else "complete_with_errors", detail=detail, results=results)


def _gmail_source(db: Session) -> JobSource:
    source = db.scalar(select(JobSource).where(JobSource.source_type == "gmail_alert", JobSource.identifier == "gmail-job-alerts"))
    if source:
        return source
    source = JobSource(
        name="Gmail job alerts",
        source_type="gmail_alert",
        identifier="gmail-job-alerts",
        region="global",
        enabled=True,
        config={"mailbox": settings.gmail_imap_mailbox, "scope": "label_only"},
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    audit(db, "source", str(source.id), "gmail_alert_source_created", {"mailbox": settings.gmail_imap_mailbox})
    db.commit()
    return source


@app.get("/api/gmail/status")
def gmail_status(db: Session = Depends(get_db)) -> dict:
    source = db.scalar(select(JobSource).where(JobSource.source_type == "gmail_alert", JobSource.identifier == "gmail-job-alerts"))
    login = check_gmail_login(settings) if settings.gmail_configured else {"ok": False, "detail": "Gmail is not configured."}
    return {
        "ready": settings.gmail_ready and login["ok"],
        "configured": settings.gmail_configured,
        "login_ok": login["ok"],
        "login_detail": login["detail"],
        "mailbox": settings.gmail_imap_mailbox,
        "source": source_dict(source) if source else None,
        "setup_command": ".\\connect-gmail-alerts.ps1",
    }


@app.post("/api/gmail/sync", response_model=SourceSyncResponse)
def sync_gmail_alerts(db: Session = Depends(get_db)) -> SourceSyncResponse:
    if not settings.gmail_ready:
        raise HTTPException(400, "Gmail is not configured. Run .\\connect-gmail-alerts.ps1 from the project folder, then restart the local stack.")
    source = _gmail_source(db)
    result = sync_source(db, source)
    detail = f"Gmail label '{settings.gmail_imap_mailbox}': {result['status']} — {result.get('count', 0)} new job-alert messages screened."
    return SourceSyncResponse(status=result["status"], detail=detail, results=[result])


@app.get("/api/sec/status")
def sec_status() -> dict:
    return {
        "ready": settings.sec_ready,
        "lookback_days": settings.sec_signal_lookback_days,
        "setup_hint": "Set SEC_USER_AGENT to an identifying contact string and SEC_WATCH_ENABLED=true in the local .env, then restart the stack.",
        "setup_command": ".\\configure-sec-watch.ps1",
    }


@app.post("/api/triggers/scan")
def scan_triggers(db: Session = Depends(get_db)) -> dict:
    if not settings.sec_ready:
        raise HTTPException(400, "SEC access is not configured. Run .\\configure-sec-watch.ps1, then restart the local stack.")
    job, created = reserve_scan(db)
    if not created:
        raise HTTPException(409, "An SEC scan is already queued or running. Read its progress instead of starting another.")
    return execute_job(db, settings, job["job_id"], runner=run_trigger_scan)


@app.post("/api/triggers/scan/start", status_code=202)
def start_trigger_scan(db: Session = Depends(get_db)) -> dict:
    if not settings.sec_ready:
        raise HTTPException(400, "SEC access is not configured. Run .\\configure-sec-watch.ps1, then restart the local stack.")
    from app.tasks import run_sec_trigger_job
    try:
        return queue_scan(db, lambda job_id: run_sec_trigger_job.apply_async(args=[job_id], task_id=job_id, retry=False))
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.get("/api/triggers/scan/status")
def trigger_scan_status(db: Session = Depends(get_db)) -> dict:
    return latest_job(db)


@app.get("/api/triggers")
def list_trigger_leads(kind: str = Query(default="companies"), db: Session = Depends(get_db)) -> dict:
    ownership = "referral_partner" if kind == "partners" else "public"
    accounts = db.scalars(select(Account).where(Account.ownership == ownership)).all()
    rows = []
    for account in accounts:
        trig = [s for s in account.signals if s.source_type == "sec_trigger"]
        if not trig:
            continue
        data = account_dict(account)
        latest = max((s.signal_date or s.observed_at) for s in trig)
        data["latest_trigger_at"] = latest
        data["triggers"] = sorted({s.category for s in trig})
        data["trigger_labels"] = sorted({s.title for s in trig}) if kind == "partners" else sorted({TRIGGER_BY_KEY[s.category].label for s in trig if s.category in TRIGGER_BY_KEY})
        data["signals"] = [signal_dict(s) for s in sorted(trig, key=lambda s: (s.signal_date or s.observed_at), reverse=True)][:6]
        rows.append(data)
    if kind == "partners":
        rows.sort(key=lambda r: (r["account_score"], r["latest_trigger_at"]), reverse=True)
    else:
        # Companies: newest filing day first, then highest score within the same day.
        rows.sort(key=lambda r: (r["latest_trigger_at"].date(), r["account_score"], r["latest_trigger_at"]), reverse=True)
    return {"last_scan": last_scan(db), "last_attempt": last_attempt(db), "sec_ready": settings.sec_ready, "leads": rows}


@app.get("/api/accounts")
def list_accounts(stage: str | None = Query(default=None), db: Session = Depends(get_db)) -> list[dict]:
    query = select(Account)
    if stage:
        query = query.where(Account.outreach_stage == stage)
    accounts = db.scalars(query).all()
    return [account_dict(account) for account in sorted(accounts, key=lambda item: (account_score(item), item.updated_at), reverse=True)]


@app.get("/api/accounts/call-queue")
def call_queue(db: Session = Depends(get_db)) -> list[dict]:
    accounts = db.scalars(select(Account).where(Account.outreach_stage == "call_this_week")).all()
    return [account_dict(account, include_detail=True) for account in sorted(accounts, key=lambda item: (item.next_action_at or datetime.max.replace(tzinfo=timezone.utc), -account_score(item)))]


@app.post("/api/accounts/catalog")
def install_account_catalog(db: Session = Depends(get_db)) -> dict:
    """Install researched account leads without overwriting any user-maintained record."""
    result = install_account_radar_targets(db)
    audit(db, "account_catalog", result["catalog_version"], "installed", {"created": result["created"], "retained": result["retained"], "signals_added": result["signals_added"]})
    db.commit()
    return result


@app.post("/api/accounts")
def create_account(payload: AccountPayload, db: Session = Depends(get_db)) -> dict:
    existing = db.scalar(select(Account).where(func.lower(Account.name) == payload.name.strip().lower()))
    if existing:
        raise HTTPException(409, "An account with that company name already exists. Open it from Account Radar to update it.")
    account = Account(**payload.model_dump())
    db.add(account)
    db.commit()
    db.refresh(account)
    audit(db, "account", str(account.id), "created", {"stage": account.outreach_stage, "ticker": account.ticker, "cik": account.cik})
    db.commit()
    return account_dict(account, include_detail=True)


@app.get("/api/accounts/{account_id}")
def get_account(account_id: int, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    return account_dict(account, include_detail=True)


@app.put("/api/accounts/{account_id}")
def update_account(account_id: int, payload: AccountPayload, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    for key, value in payload.model_dump().items():
        setattr(account, key, value)
    audit(db, "account", str(account.id), "updated", {"stage": account.outreach_stage, "score": account_score(account)})
    db.commit()
    db.refresh(account)
    return account_dict(account, include_detail=True)


@app.post("/api/accounts/{account_id}/contacts")
def add_account_contact(account_id: int, payload: AccountContactPayload, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    contact = AccountContact(account_id=account.id, **payload.model_dump())
    db.add(contact)
    audit(db, "account", str(account.id), "contact_added", {"role": contact.role, "source": contact.data_source})
    db.commit()
    db.refresh(contact)
    return contact_dict(contact)


@app.post("/api/accounts/{account_id}/signals")
def add_manual_signal(account_id: int, payload: AccountSignalPayload, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    signal = AccountSignal(
        account_id=account.id,
        source_type="manual",
        source_key=f"manual-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
        **payload.model_dump(),
    )
    db.add(signal)
    audit(db, "account", str(account.id), "manual_signal_added", {"category": signal.category, "weight": signal.weight})
    db.commit()
    db.refresh(signal)
    return signal_dict(signal)


@app.post("/api/accounts/{account_id}/activities")
def add_outreach_activity(account_id: int, payload: OutreachActivityPayload, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    activity = OutreachActivity(account_id=account.id, **payload.model_dump())
    account.next_action = activity.next_action
    account.next_action_at = activity.next_action_at
    if activity.activity_type in {"call", "email", "meeting"}:
        account.last_contacted_at = datetime.now(timezone.utc)
    audit(db, "account", str(account.id), "outreach_activity_recorded", {"type": activity.activity_type, "outcome": activity.outcome[:200]})
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return activity_dict(activity)


@app.get("/api/accounts/{account_id}/brief")
def account_brief(account_id: int, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    signals = sorted(account.signals, key=lambda item: (item.weight, item.signal_date or item.observed_at), reverse=True)[:3]
    primary_contact = next((contact for contact in account.contacts if contact.role), None)
    trigger_brief = _trigger_brief(account, signals)
    if trigger_brief:
        return {"account": account_dict(account, include_detail=True),
                "primary_contact": contact_dict(primary_contact) if primary_contact else None,
                "signals": [signal_dict(signal) for signal in signals], **trigger_brief,
                "disclaimer": "Read the linked filing and personalize every statement before calling. Do not reference non-public information about any other client. This draft does not send anything."}
    lead_signal = signals[0] if signals else None
    rationale = lead_signal.title if lead_signal else (account.target_service or "finance leadership and execution")
    opener = f"I work with leadership teams facing consequential finance moments. I noticed {rationale.lower()} at {account.name}, and wanted to understand whether an outside CFO perspective would be useful."
    questions = [
        "What finance decision or operating milestone is taking the most executive attention right now?",
        "Where does the team need more confidence: close and reporting, cash and forecasting, financing, transactions, or finance leadership capacity?",
        "If you brought in senior finance support for a defined period, what would a successful first 90 days look like?",
    ]
    objection = "We already have a finance team."
    response = "That makes sense. The question is not replacing the team; it is whether a defined outside operating resource could help them move a consequential initiative faster or with more confidence."
    follow_up = f"Subject: A finance-readiness question for {account.name}\n\nThank you for the conversation. Based on the public context and what you shared, I would be glad to outline a short, practical view of where senior finance support could reduce execution risk."
    return {
        "account": account_dict(account, include_detail=True),
        "primary_contact": contact_dict(primary_contact) if primary_contact else None,
        "signals": [signal_dict(signal) for signal in signals],
        "opener": opener,
        "questions": questions,
        "objection": objection,
        "response": response,
        "follow_up_draft": follow_up,
        "disclaimer": "Review the source links and personalize every statement before placing a call or sending a follow-up. This draft does not send anything.",
    }


TRIGGER_PLAYS = {
    "non_reliance": ("I saw the Item 4.02 filing. I have led public-company restatements end to end: the non-reliance analysis, the amended 10-K/A and 10-Q/A filings, auditor coordination and the controls remediation narrative.",
                     ["Who is quarterbacking the restatement today, and does the team have capacity alongside the regular close?",
                      "What is the target date for the amended filings, and what does the auditor still need?",
                      "Has the audit committee settled the scope (periods, errors, materiality conclusion)?"]),
    "auditor_change": ("I noticed the change in auditors. The first audit with a new firm is where opening balances, past judgments and documentation gaps get re-examined, and I help companies get through it cleanly.",
                       ["What is the new firm asking for that the team was not expecting?",
                        "Are there accounting positions from prior years you expect them to challenge?",
                        "Who owns the PBC list and the audit timeline internally?"]),
    "cfo_departure": ("I saw the CFO transition. The next periodic report, the SOX certifications and the audit do not wait for a search, and I step in as an interim or fractional CFO to cover exactly that gap.",
                      ["Who is signing the next 10-Q certification?",
                       "What has to be delivered in the next 90 days: close, filing, audit, financing?",
                       "Is the search for a permanent CFO under way, and what would an ideal bridge look like?"]),
    "interim_cfo": ("I saw the interim CFO arrangement. When someone is covering the role on top of another job, the filing calendar and audit are usually where the strain shows first.",
                    ["How is the interim arrangement working against the reporting calendar?",
                     "Which deliverables are most at risk this quarter?",
                     "Would a defined fractional engagement free the interim person to focus on their primary role?"]),
    "late_filing": ("I saw the notification of late filing. I help companies get delinquent or late reports completed and filed inside the extension window, working directly with the auditor.",
                    ["What is still open for the report: audit fieldwork, a technical accounting issue, or capacity?",
                     "Can the extension deadline be met, and what happens to listing status if it is not?",
                     "Who is the point person with the auditor right now?"]),
    "despac": ("Congratulations on completing the business combination. The first year as a public operating company is when SEC reporting, SOX and audit obligations land on a finance team that was built for a private company.",
               ["Is the finance team staffed for the first 10-Q and 10-K as a public company?",
                "Where are you on SOX 404 readiness and the disclosure committee process?",
                "Which of the combined company's accounting policies still need to be harmonized?"]),
    "new_registration": ("I saw the registration statement. I help companies build the public-company finance function: audited financials, MD&A, the reporting calendar and the controls to support certifications.",
                         ["Is the audit of the historical financials complete?",
                          "Who will own SEC reporting after effectiveness?",
                          "What does the finance team look like today?"]),
}


def _trigger_brief(account: Account, signals: list[AccountSignal]) -> dict | None:
    if account.ownership == "referral_partner":
        clients = [s.raw_payload.get("client") for s in account.signals if s.source_type == "sec_trigger" and (s.raw_payload or {}).get("client")]
        client_text = ", ".join(sorted(set(clients))[:3]) or "recent public-company clients"
        return {
            "opener": f"I am a CFO offering senior finance support to small and mid-size public companies on restatements, late filings and SEC-reporting cleanup. Your firm recently took on or changed engagements ({client_text}), and I would like to be a resource your clients can call for remediation work your independence rules keep your team from doing.",
            "questions": ["Which of your public clients are struggling with close, documentation or technical accounting right now?",
                          "When a client needs a restatement or remediation lead, who do you usually point them to?",
                          "What would you need to see from me to be comfortable making a referral?"],
            "objection": "We cannot recommend specific providers to audit clients.",
            "response": "Understood. Many firms keep a short list of qualified people that management can contact directly. I would be glad simply to be someone you know of when a client asks.",
            "follow_up_draft": f"Subject: CFO resource for your public-company clients\n\nThank you for your time. As discussed, I offer senior finance support to small and mid-size public companies on restatements, late or delinquent filings and SEC-reporting remediation. I would be glad to be a resource when a client of {account.name} needs that kind of help.",
        }
    trig = [s for s in sorted(account.signals, key=lambda s: (s.weight, s.signal_date or s.observed_at), reverse=True) if s.source_type == "sec_trigger" and s.category in TRIGGER_PLAYS]
    if not trig:
        return None
    lead = trig[0]
    opener, questions = TRIGGER_PLAYS[lead.category]
    filed = (lead.signal_date or lead.observed_at).date().isoformat()
    return {
        "opener": f"{opener} ({lead.title}, filed {filed}: {lead.source_url})",
        "questions": questions,
        "objection": "We are handling it internally / with our auditors.",
        "response": "That makes sense. Auditors cannot do the remediation work themselves, and internal teams are usually carrying the regular close at the same time. The question is whether a defined, senior resource for the next 60 to 90 days would reduce the risk to the timeline.",
        "follow_up_draft": f"Subject: {lead.title.split(' (')[0]} at {account.name}\n\nThank you for the conversation. I have led this kind of work for small public companies and would be glad to outline a 60-90 day plan, including the filings, auditor coordination and controls remediation involved.",
    }


@app.post("/api/accounts/{account_id}/sec/sync")
def sync_account_sec(account_id: int, db: Session = Depends(get_db)) -> dict:
    account = db.get(Account, account_id)
    if not account:
        raise HTTPException(404, "Account not found")
    if not settings.sec_ready:
        raise HTTPException(400, "SEC Watch is not configured. Add SEC_USER_AGENT and SEC_WATCH_ENABLED=true to .env, then restart the local stack.")
    try:
        result = sync_sec_account(db, account, settings)
    except (RuntimeError, ValueError, httpx.HTTPError) as exc:
        raise HTTPException(400, str(exc)) from exc
    audit(db, "account", str(account.id), "sec_signals_synced", result)
    db.commit()
    return result


@app.post("/api/accounts/sec/sync-all")
def sync_all_account_sec(db: Session = Depends(get_db)) -> dict:
    if not settings.sec_ready:
        raise HTTPException(400, "SEC Watch is not configured. Add SEC_USER_AGENT and SEC_WATCH_ENABLED=true to .env, then restart the local stack.")
    results = sync_all_sec_accounts(db, settings)
    audit(db, "sec_watch", "all_accounts", "sync_completed", {"count": len(results), "errors": sum(1 for item in results if item["status"] == "error")})
    db.commit()
    return {"results": results}


@app.post("/api/accounts/from-job/{job_id}")
def create_account_from_job(job_id: int, db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if not job.company.strip():
        raise HTTPException(400, "This job does not identify a company yet.")
    account = db.scalar(select(Account).where(func.lower(Account.name) == job.company.strip().lower()))
    if account is None:
        account = Account(
            name=job.company.strip(),
            target_service="Finance leadership / advisory conversation",
            outreach_stage="research",
            service_fit_score=25,
            trigger_score=10,
            next_action="Review hiring signal and decide whether to research for outreach.",
        )
        db.add(account)
        db.flush()
    source_key = f"job-{job.id}"
    existing = db.scalar(select(AccountSignal).where(AccountSignal.account_id == account.id, AccountSignal.source_key == source_key))
    if not existing:
        db.add(AccountSignal(
            account_id=account.id, source_type="job_listing", source_key=source_key, category="finance_hiring",
            title=f"Finance hiring signal: {job.title}",
            summary=f"Public job listing observed for {job.title}. Review the listing before drawing any conclusion about the company’s needs.",
            source_url=job.apply_url, signal_date=job.source_updated_at, weight=10,
        ))
    audit(db, "account", str(account.id), "created_or_updated_from_job", {"job_id": job.id})
    db.commit()
    db.refresh(account)
    return account_dict(account, include_detail=True)


@app.post("/api/jobs/manual")
def import_manual_job(payload: ManualJobPayload, db: Session = Depends(get_db)) -> dict:
    source = db.scalar(select(JobSource).where(JobSource.source_type == "manual", JobSource.identifier == "manual-import"))
    if not source:
        source = JobSource(name="Manual imports", source_type="manual", identifier="manual-import", enabled=True)
        db.add(source)
        db.commit()
        db.refresh(source)
    item = NormalizedJob(
        external_id=f"manual-{int(datetime.now(timezone.utc).timestamp() * 1000)}",
        company=payload.company, title=payload.title, apply_url=payload.apply_url, location_text=payload.location_text,
        workplace_type=payload.workplace_type, country_code=payload.country_code, description_html="",
        description_text=payload.description_text, salary_text=payload.salary_text, salary_min=None, salary_max=None,
        salary_interval=None, source_updated_at=payload.source_updated_at, raw_payload=payload.model_dump(mode="json"),
    )
    job = persist_normalized_job(db, source, item)
    return job_dict(job, include_draft=True)


@app.post("/api/jobs/import/csv")
def import_jobs_csv(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    """Import user-provided public job records with a deliberately small, auditable CSV contract."""
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(400, "Upload a CSV file.")
    raw = file.file.read().decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(raw)))
    required = {"title", "company", "apply_url", "description_text"}
    if not rows or not required.issubset(set(rows[0])):
        raise HTTPException(400, "CSV needs title, company, apply_url, and description_text columns.")
    source = db.scalar(select(JobSource).where(JobSource.source_type == "manual", JobSource.identifier == "csv-import"))
    if not source:
        source = JobSource(name="CSV imports", source_type="manual", identifier="csv-import", enabled=True)
        db.add(source)
        db.commit()
        db.refresh(source)
    imported = []
    for index, row in enumerate(rows):
        item = NormalizedJob(
            external_id=f"csv-{int(datetime.now(timezone.utc).timestamp() * 1000)}-{index}",
            company=row.get("company", ""), title=row.get("title", ""), apply_url=row.get("apply_url", ""),
            location_text=row.get("location_text", ""), workplace_type=row.get("workplace_type", "unknown"),
            country_code=row.get("country_code") or "US", description_html="", description_text=row.get("description_text", ""),
            salary_text=row.get("salary_text", ""), salary_min=None, salary_max=None, salary_interval=None,
            source_updated_at=None, raw_payload=row,
        )
        imported.append(persist_normalized_job(db, source, item).id)
    audit(db, "source", str(source.id), "csv_import", {"count": len(imported), "filename": file.filename})
    db.commit()
    return {"status": "imported", "count": len(imported), "job_ids": imported}


@app.get("/api/jobs")
def list_jobs(status: str | None = Query(default=None), limit: int = Query(default=100, le=300), db: Session = Depends(get_db)) -> list[dict]:
    query = select(Job).order_by(Job.updated_at.desc()).limit(limit)
    if status:
        query = query.where(Job.qualification_status == status)
    return [job_dict(job) for job in db.scalars(query).all()]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job_dict(job, include_draft=True)


@app.put("/api/jobs/{job_id}/status")
def update_job_status(job_id: int, payload: ReviewActionPayload, db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job.qualification_status == "potential" and payload.state != "rejected":
        raise HTTPException(400, "Potential roles require verified compensation before they can be advanced, prepared, or marked applied.")
    if payload.state in {"matched", "pending_review", "applied", "interview"} and not job.compensation_verified:
        raise HTTPException(400, "Only roles with verified compensation can enter the response workflow.")
    if payload.state == "applied":
        # This records a human-confirmed external action; it never sends one.
        if not job.application:
            raise HTTPException(400, "Prepare an application draft before marking this job as applied.")
        job.application.state = "applied"
        job.application.submitted_at = datetime.now(timezone.utc)
    elif job.application and payload.state in {"pending_review", "rejected", "interview"}:
        job.application.state = payload.state
    job.qualification_status = payload.state
    if job.application:
        job.application.reviewer_notes = payload.reviewer_notes
    audit(db, "job", str(job.id), "human_status_change", {"state": payload.state, "notes_present": bool(payload.reviewer_notes)})
    db.commit()
    db.refresh(job)
    return job_dict(job, include_draft=True)


@app.post("/api/jobs/{job_id}/prepare")
def prepare_application(job_id: int, db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    if job.qualification_status not in {"matched", "pending_review"} or not job.compensation_verified:
        raise HTTPException(400, "Only matched jobs can be prepared for review.")
    profile = get_profile_or_seed(db)
    materials = build_materials(profile, job)
    draft = job.application
    if draft is None:
        draft = ApplicationDraft(job=job, state="pending_review")
        db.add(draft)
    draft.cover_letter = materials["cover_letter"]
    draft.resume_bullet_plan = materials["resume_bullet_plan"]
    draft.question_answers = materials["question_answers"]
    job.qualification_status = "pending_review"
    audit(db, "job", str(job.id), "application_prepared", {"mode": materials["mode"]})
    db.commit()
    db.refresh(draft)
    return draft_dict(draft)


@app.put("/api/applications/{draft_id}")
def edit_application(draft_id: int, payload: ApplicationEditPayload, db: Session = Depends(get_db)) -> dict:
    draft = db.get(ApplicationDraft, draft_id)
    if not draft:
        raise HTTPException(404, "Application draft not found")
    for key, value in payload.model_dump(exclude_none=True).items():
        setattr(draft, key, value)
    audit(db, "application", str(draft.id), "edited_by_reviewer", {"fields": list(payload.model_dump(exclude_none=True).keys())})
    db.commit()
    db.refresh(draft)
    return draft_dict(draft)


@app.get("/api/applications/{draft_id}/packet", response_class=PlainTextResponse)
def download_packet(draft_id: int, db: Session = Depends(get_db)) -> str:
    draft = db.get(ApplicationDraft, draft_id)
    if not draft:
        raise HTTPException(404, "Application draft not found")
    job = draft.job
    if job.qualification_status == "potential" or not job.compensation_verified:
        raise HTTPException(400, "A response packet is unavailable until compensation is verified.")
    return f"""{job.title} — {job.company}\nApply URL: {job.apply_url}\n\nCOVER LETTER\n{draft.cover_letter}\n\nTAILORED RESUME BULLETS\n""" + "\n".join(f"• {item}" for item in draft.resume_bullet_plan) + "\n\nSTANDARD ANSWERS\n" + "\n".join(f"{key}: {value}" for key, value in draft.question_answers.items()) + "\n\nIMPORTANT: Review, edit, and manually submit this application. The command center does not submit applications.\n"


@app.get("/api/audit")
def list_audit(limit: int = Query(default=100, le=300), db: Session = Depends(get_db)) -> list[dict]:
    return [event_dict(event) for event in db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)).all()]


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict:
    profile = get_profile_or_seed(db)
    stages = ["discovered", "potential", "matched", "pending_review", "applied", "rejected", "interview", "evergreen", "excluded"]
    counts = {stage: db.scalar(select(func.count(Job.id)).where(Job.qualification_status == stage)) or 0 for stage in stages}
    source_count = db.scalar(select(func.count(JobSource.id))) or 0
    last_discovery_at = db.scalar(select(func.max(AuditEvent.created_at)).where(AuditEvent.entity_type == "source", AuditEvent.event_type == "sync_success"))
    last_discovery_attempt_at = db.scalar(select(func.max(JobSource.last_synced_at)))
    ready_profile = bool(profile.full_name and profile.target_titles and profile.skills)
    return {
        "counts": counts,
        "source_count": source_count,
        "profile_ready": ready_profile,
        "review_first": True,
        "schedule_enabled": settings.scheduled_discovery_enabled,
        "last_discovery_at": last_discovery_at,
        "last_discovery_attempt_at": last_discovery_attempt_at,
        "profile": profile_dict(profile),
    }
