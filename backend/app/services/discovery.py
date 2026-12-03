from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connectors import fetch_adzuna_jobs, fetch_ashby_jobs, fetch_gmail_alert_jobs, fetch_greenhouse_jobs, fetch_lever_jobs, fetch_smartrecruiters_jobs
from app.connectors.base import NormalizedJob
from app.models import ApplicationDraft, AuditEvent, CandidateProfile, Job, JobSource, utcnow
from app.services.filters import classify_workplace, hard_qualification, is_potential_pay_verification, parse_compensation
from app.services.scoring import score_job
from app.services.tailoring import build_materials
from app.services.source_catalog import repair_known_sources

MANUAL_STATES = {"applied", "interview", "rejected"}


def audit(db: Session, entity_type: str, entity_id: str, event_type: str, detail: dict) -> None:
    db.add(AuditEvent(entity_type=entity_type, entity_id=str(entity_id), event_type=event_type, detail=detail))


def _content_hash(item: NormalizedJob) -> str:
    text = "|".join([item.title, item.location_text, item.description_text, item.salary_text])
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def _profile(db: Session) -> CandidateProfile:
    profile = db.scalar(select(CandidateProfile).order_by(CandidateProfile.id.asc()))
    if not profile:
        profile = CandidateProfile()
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def persist_normalized_job(db: Session, source: JobSource | None, item: NormalizedJob) -> Job:
    profile = _profile(db)
    observed_at = datetime.now(timezone.utc)
    workplace_type = classify_workplace(item.location_text, item.workplace_type)
    comp = parse_compensation(item.salary_text, item.salary_min, item.salary_max, item.salary_interval)
    qualified, reason, location_verified, freshness_verified = hard_qualification(
        title=item.title,
        location=item.location_text,
        country_code=item.country_code,
        workplace_type=workplace_type,
        compensation=comp,
        source_updated_at=item.source_updated_at,
        observed_at=observed_at,
        targets=profile.target_titles,
        min_hourly_rate=profile.minimum_hourly_rate,
        min_annual_base=profile.minimum_annual_base,
        hybrid_zip=profile.hybrid_zip,
    )
    job = db.scalar(select(Job).where(Job.source_id == (source.id if source else None), Job.external_id == item.external_id))
    if not job and item.apply_url:
        job = db.scalar(select(Job).where(Job.apply_url == item.apply_url).order_by(Job.id.asc()))
        if job and source:
            audit(db, "job", str(job.id), "duplicate_source_observed", {"source": source.name, "source_type": source.source_type, "apply_url": item.apply_url})
    if not job:
        job = Job(source_id=source.id if source else None, external_id=item.external_id, source_type=source.source_type if source else "manual", title=item.title)
        db.add(job)
    previous_status = job.qualification_status
    job.company = item.company
    job.title = item.title
    job.apply_url = item.apply_url
    job.location_text = item.location_text
    job.workplace_type = workplace_type
    job.country_code = item.country_code
    job.description_html = item.description_html
    job.description_text = item.description_text
    job.salary_text = item.salary_text
    job.salary_min_annual = comp.annual_min
    job.salary_max_annual = comp.annual_max
    job.hourly_equivalent = comp.hourly_equivalent
    job.compensation_verified = comp.verified
    job.compensation_confidence = comp.confidence
    job.location_verified = location_verified
    job.freshness_verified = freshness_verified
    job.qualification_reason = reason
    job.source_updated_at = item.source_updated_at
    job.observed_at = observed_at
    job.content_hash = _content_hash(item)
    if previous_status in MANUAL_STATES:
        # Refresh source facts, never undo a person's recorded outcome or regenerate their draft.
        job.qualification_status = previous_status
        audit(db, "job", item.external_id, "refreshed_manual_state_preserved", {"state": previous_status, "current_screen": reason})
        db.commit()
        db.refresh(job)
        return job
    if source and source.source_type == "gmail_alert":
        job.match_score = None
        job.match_payload = {}
        job.match_summary = ""
        job.qualification_status = "discovered"
        job.qualification_reason = "Gmail job-alert lead: open the original listing to verify title, location, posting date, and compensation before screening."
        audit(db, "job", item.external_id, "gmail_alert_ingested", {"reason": job.qualification_reason})
        db.commit()
        db.refresh(job)
        return job
    potential, potential_reason, potential_location_verified, potential_freshness_verified = is_potential_pay_verification(
        title=item.title,
        location=item.location_text,
        country_code=item.country_code,
        workplace_type=workplace_type,
        compensation=comp,
        source_updated_at=item.source_updated_at,
        observed_at=observed_at,
        targets=profile.target_titles,
        hybrid_zip=profile.hybrid_zip,
    )
    if qualified:
        score, payload = score_job(profile, job)
        job.match_score = score
        job.match_payload = payload
        job.match_summary = "; ".join(payload["strengths"] + payload["caveats"])
        job.qualification_status = "pending_review" if score >= 80 else "matched"
        if score >= 80:
            draft = job.application
            draft_preserved = draft is not None
            if draft is None:
                draft = ApplicationDraft(job=job, state="pending_review")
                db.add(draft)
                materials = build_materials(profile, job)
                draft.cover_letter = materials["cover_letter"]
                draft.resume_bullet_plan = materials["resume_bullet_plan"]
                draft.question_answers = materials["question_answers"]
            audit(db, "job", item.external_id, "qualified", {"score": score, "reason": reason, "draft_preserved": draft_preserved})
        else:
            audit(db, "job", item.external_id, "matched_below_review_threshold", {"score": score, "reason": reason})
    elif potential:
        score, payload = score_job(profile, job)
        if score >= get_settings().potential_min_match_score:
            job.match_score = score
            job.match_payload = payload
            job.match_summary = "; ".join(payload["strengths"] + payload["caveats"])
            job.location_verified = potential_location_verified
            job.freshness_verified = potential_freshness_verified
            job.qualification_reason = potential_reason
            job.qualification_status = "potential"
            if job.application:
                job.application.state = "blocked_pay_verification"
            audit(db, "job", item.external_id, "potential_pay_verification", {"score": score, "reason": potential_reason})
        else:
            job.match_score = score
            job.match_payload = payload
            job.match_summary = "; ".join(payload["strengths"] + payload["caveats"])
            job.qualification_status = "excluded"
            job.qualification_reason = f"Excluded: compensation needs verification and match score {score}% is below the potential-lane threshold of {get_settings().potential_min_match_score:.0f}%"
            audit(db, "job", item.external_id, "excluded_low_potential_fit", {"score": score, "reason": job.qualification_reason})
    else:
        job.match_score = None
        job.match_payload = {}
        job.match_summary = ""
        job.qualification_status = "excluded"
        # When pay is absent, surface the location/date blocker that prevents the review lane.
        if not comp.verified:
            job.qualification_reason = potential_reason
            reason = potential_reason
        audit(db, "job", item.external_id, "excluded", {"reason": reason})
    db.commit()
    db.refresh(job)
    return job


async def _fetch_source(source: JobSource) -> list[NormalizedJob]:
    company = str(source.config.get("company") or source.name)
    if source.source_type == "greenhouse":
        return await fetch_greenhouse_jobs(source.identifier, company)
    if source.source_type == "lever":
        return await fetch_lever_jobs(source.identifier, company, source.region)
    if source.source_type == "ashby":
        return await fetch_ashby_jobs(source.identifier, company)
    if source.source_type == "smartrecruiters":
        return await fetch_smartrecruiters_jobs(source.identifier, company)
    if source.source_type == "adzuna":
        query = str(source.config.get("query") or source.identifier)
        where = str(source.config.get("where") or "United States")
        return await fetch_adzuna_jobs(company, query, where, get_settings())
    if source.source_type == "gmail_alert":
        return fetch_gmail_alert_jobs(source, get_settings())
    return []


def sync_source(db: Session, source: JobSource) -> dict:
    if not source.enabled:
        return {"source": source.name, "status": "skipped", "count": 0}
    counts = {key: 0 for key in ("new", "updated", "unchanged", "excluded", "potential", "preserved")}
    processed = 0
    try:
        jobs = asyncio.run(_fetch_source(source))
        for item in jobs:
            previous = db.scalar(select(Job).where(Job.source_id == source.id, Job.external_id == item.external_id))
            if previous is None and item.apply_url:
                previous = db.scalar(select(Job).where(Job.apply_url == item.apply_url).order_by(Job.id.asc()))
            before = _refresh_facts(previous) if previous is not None else None
            job = persist_normalized_job(db, source, item)
            counts["new" if before is None else "unchanged" if before == _refresh_facts(job) else "updated"] += 1
            if job.qualification_status in {"excluded", "potential"}:
                counts[job.qualification_status] += 1
            if job.qualification_status in MANUAL_STATES:
                counts["preserved"] += 1
            processed += 1
        source.last_synced_at = utcnow()
        source.last_sync_status = "success"
        source.last_error = None
        audit(db, "source", str(source.id), "sync_success", {"count": processed, **counts})
        db.commit()
        return {"source": source.name, "status": "success", "count": processed, **counts}
    except Exception as exc:
        db.rollback()
        source.last_synced_at = utcnow()
        source.last_sync_status = "error"
        source.last_error = str(exc)[:1000]
        audit(db, "source", str(source.id), "sync_error", {"error": str(exc)[:1000], "count": processed, **counts})
        db.commit()
        return {"source": source.name, "status": "error", "count": processed, "error": str(exc), **counts}


def _refresh_facts(job: Job) -> tuple:
    # Observation time changes on every fetch; it is not a change in the published listing.
    posted = job.source_updated_at.isoformat() if job.source_updated_at else None
    return (job.content_hash, job.company, job.apply_url, job.workplace_type, job.country_code,
            job.salary_min_annual, job.salary_max_annual, job.compensation_verified, posted,
            job.qualification_status, job.qualification_reason, job.match_score)


def sync_all_sources(db: Session) -> list[dict]:
    repair_known_sources(db)
    sources = db.scalars(select(JobSource).where(JobSource.enabled.is_(True)).order_by(JobSource.id.asc())).all()
    return [sync_source(db, source) for source in sources]
