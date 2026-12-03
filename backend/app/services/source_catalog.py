from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, JobSource, utcnow


FINANCE_CATALOG_VERSION = "finance_focus_v2"
LEGACY_CATALOG_MARKERS = {"verified_starter", "finance_focus_v1"}

# These boards were checked through their documented public ATS endpoints. They are selected for
# finance-leadership relevance, not as a claim that every listed role is currently qualified.
STARTER_SOURCES = (
    {
        "name": "Arootah Advisor Network",
        "source_type": "lever",
        "identifier": "arootah",
        "region": "global",
        "config": {"company": "Arootah", "catalog": FINANCE_CATALOG_VERSION, "focus": "fractional_cfo_and_advisor_network"},
    },
    {
        "name": "Burkland Associates",
        "source_type": "ashby",
        "identifier": "burklandassociates",
        "region": "global",
        "config": {"company": "Burkland Associates", "catalog": FINANCE_CATALOG_VERSION, "focus": "fractional_cfo_consulting"},
    },
    {
        "name": "FinanceWithin",
        "source_type": "ashby",
        "identifier": "financewithin",
        "region": "global",
        "config": {"company": "FinanceWithin", "catalog": FINANCE_CATALOG_VERSION, "focus": "client_cfo_and_fractional_finance"},
    },
)

# These are direct, publicly reachable opportunities kept in a distinct open-lead lane because
# their public pages do not give a current ATS timestamp that can satisfy the user's 72-hour gate.
# They are never auto-qualified and never get a response packet inside the app.
CURATED_OPEN_LEADS = (
    {
        "external_id": "curated-arootah-fractional-cfo-advisor-network-2026-11-01",
        "company": "Arootah",
        "title": "Fractional Chief Financial Officer / Head of Finance — Advisor Network",
        "apply_url": "https://jobs.lever.co/arootah/4c19e264-cb1d-4636-a102-eceb401e154f/apply",
        "location_text": "Remote — United States",
        "workplace_type": "remote",
        "country_code": "US",
        "salary_text": "$225–$350 per hour stated on the public listing",
        "description_text": "Public advisor-network listing for senior CFO and finance leaders supporting alternative-investment clients on strategic, project-based engagements. The public page states that network membership does not guarantee a client engagement.",
        "qualification_reason": "Open public lead — advisor-network opportunity. The public listing states $225–$350/hour, but does not provide a current ATS date; confirm active availability and terms directly before responding.",
        "source_url": "https://jobs.lever.co/arootah/4c19e264-cb1d-4636-a102-eceb401e154f",
    },
    {
        "external_id": "curated-burkland-fractional-cfo-consultant-2026-11-01",
        "company": "Burkland Associates",
        "title": "Fractional CFO Consultant",
        "apply_url": "https://jobs.ashbyhq.com/burklandassociates/31104c98-9809-47c6-966f-001ef0f650dc/application",
        "location_text": "United States — Remote",
        "workplace_type": "remote",
        "country_code": "US",
        "salary_text": "$71,000–$340,000 project/contract basis stated on the public listing",
        "description_text": "Public remote fractional-CFO consultant listing for venture-backed AI/SaaS companies. The listing covers close, forecasting, capital planning, treasury, board work, fundraising, M&A, cash flow, and audit readiness.",
        "qualification_reason": "Open public lead — remote fractional-CFO consulting opportunity. The published range spans the configured annual threshold but does not establish an exact engagement rate; verify scope and terms directly before responding.",
        "source_url": "https://jobs.ashbyhq.com/burklandassociates/31104c98-9809-47c6-966f-001ef0f650dc",
    },
    {
        "external_id": "curated-financewithin-client-cfo-2026-11-01",
        "company": "FinanceWithin",
        "title": "Client CFO (Director) — CPG & E-Commerce",
        "apply_url": "https://jobs.ashbyhq.com/financewithin/753625a6-a8e5-4959-86be-54d135121dc1/application",
        "location_text": "Remote — United States",
        "workplace_type": "remote",
        "country_code": "US",
        "salary_text": "Compensation not disclosed on the public listing",
        "description_text": "Public remote Client CFO listing supporting consumer, e-commerce, retail, and CPG brands through fractional-CFO leadership, FP&A, capital planning, strategic advisory, and transaction support.",
        "qualification_reason": "Open public lead — remote client-CFO opportunity. The public page does not disclose compensation or a current ATS date; confirm active availability and terms directly before responding.",
        "source_url": "https://jobs.ashbyhq.com/financewithin/753625a6-a8e5-4959-86be-54d135121dc1",
    },
    {
        "external_id": "curated-branch-vp-finance-2026-11-01",
        "company": "Branch Financial",
        "title": "VP, Finance",
        "apply_url": "https://jobs.ashbyhq.com/branchinsurance/b31086aa-da07-45e6-b400-41bce3a5180a/application",
        "location_text": "United States — Remote; Georgia eligible",
        "workplace_type": "remote",
        "country_code": "US",
        "salary_text": "$165,900–$237,000 stated on the public listing",
        "description_text": "Public remote VP Finance listing for an insurance business, covering FP&A, product finance, business insights, long-range planning, forecasting, board materials, and fundraising support. The public listing says Georgia is an eligible location.",
        "qualification_reason": "Open public lead — senior finance leadership opportunity. The published minimum is below the configured $208,000 annual minimum and the posting date needs confirmation; review the source before deciding whether to respond.",
        "source_url": "https://jobs.ashbyhq.com/branchinsurance/b31086aa-da07-45e6-b400-41bce3a5180a",
    },
)


def _is_system_catalog_source(source: JobSource) -> bool:
    return str((source.config or {}).get("catalog") or "") in LEGACY_CATALOG_MARKERS | {FINANCE_CATALOG_VERSION}


def finance_catalog_sources(db: Session) -> list[JobSource]:
    return [
        source
        for source in db.scalars(select(JobSource).where(JobSource.enabled.is_(True)).order_by(JobSource.id.asc())).all()
        if str((source.config or {}).get("catalog") or "") == FINANCE_CATALOG_VERSION
    ]


RETIRED_SOURCE_NAMES = {"branch financial"}
ADZUNA_PRESETS = (
    ("Adzuna · Fractional CFO (US)", "fractional cfo", "United States"),
    ("Adzuna · Interim CFO (US)", "interim cfo", "United States"),
    ("Adzuna · Chief Financial Officer (Atlanta)", "chief financial officer", "Atlanta, Georgia"),
    ("Adzuna · CFO remote (US)", "cfo remote", "United States"),
    ("Adzuna · Chief Accounting Officer (US)", "chief accounting officer", "United States"),
    ("Adzuna · VP Finance (Atlanta)", "vp finance", "Atlanta, Georgia"),
    ("Adzuna · SEC Reporting Director (US)", "sec reporting director", "United States"),
    ("Adzuna · Controller (Atlanta)", "corporate controller", "Atlanta, Georgia"),
)


def ensure_adzuna_presets(db: Session, adzuna_ready: bool) -> int:
    """Create the saved Adzuna searches; they switch on automatically once API keys are in .env."""
    existing = {source.name.casefold(): source for source in db.scalars(select(JobSource).where(JobSource.source_type == "adzuna")).all()}
    changes = 0
    for name, query, where in ADZUNA_PRESETS:
        source = existing.get(name.casefold())
        if source is None:
            db.add(JobSource(name=name, source_type="adzuna", identifier=query, region="us", enabled=adzuna_ready,
                             config={"query": query, "where": where, "catalog": "adzuna-presets-v1"},
                             last_sync_status="never" if adzuna_ready else "needs_keys",
                             last_error=None if adzuna_ready else "Add ADZUNA_APP_ID and ADZUNA_APP_KEY to .env (free at developer.adzuna.com), then restart."))
            changes += 1
        elif adzuna_ready and source.last_sync_status == "needs_keys":
            source.enabled = True
            source.last_sync_status = "never"
            source.last_error = None
            changes += 1
    if changes:
        db.commit()
    return changes


def repair_known_sources(db: Session) -> int:
    """Pause superseded system catalog rows while preserving every user-created source."""
    repairs = 0
    for source in db.scalars(select(JobSource)).all():
        if source.name.casefold() in RETIRED_SOURCE_NAMES and source.enabled:
            source.enabled = False
            source.last_sync_status = "paused"
            source.last_error = "Retired: a single startup's career page produced almost no finance-leadership roles."
            repairs += 1
            continue
        marker = str((source.config or {}).get("catalog") or "")
        if marker in LEGACY_CATALOG_MARKERS and source.enabled:
            source.enabled = False
            source.last_sync_status = "paused"
            source.last_error = "Paused by the Finance Focus catalog. This system source was replaced with finance-leadership boards."
            repairs += 1
    if repairs:
        db.commit()
    return repairs


def install_starter_sources(db: Session) -> dict:
    """Install the finance-focused catalog and immediately make its sources available for sync."""
    repair_known_sources(db)
    existing = {source.name.casefold(): source for source in db.scalars(select(JobSource)).all()}
    created: list[str] = []
    repaired: list[str] = []
    for item in STARTER_SOURCES:
        source = existing.get(item["name"].casefold())
        if source is None:
            source = JobSource(
                name=item["name"], source_type=item["source_type"], identifier=item["identifier"],
                region=item["region"], enabled=True, config=dict(item["config"]),
            )
            db.add(source)
            created.append(item["name"])
            continue
        changed = (
            source.source_type != item["source_type"]
            or source.identifier != item["identifier"]
            or source.region != item["region"]
            or str((source.config or {}).get("catalog") or "") != FINANCE_CATALOG_VERSION
        )
        source.source_type = item["source_type"]
        source.identifier = item["identifier"]
        source.region = item["region"]
        source.enabled = True
        source.config = {**(source.config or {}), **item["config"]}
        if changed:
            source.last_sync_status = "never"
            source.last_error = None
            repaired.append(item["name"])
    db.commit()
    return {"created": created, "repaired": repaired, "total": len(STARTER_SOURCES)}


def install_open_public_leads(db: Session) -> dict:
    """Seed source-linked public leads without representing them as fresh or qualified roles."""
    source = db.scalar(select(JobSource).where(JobSource.identifier == "curated-public-finance-leads"))
    if source is None:
        source = JobSource(
            name="Curated public finance leads", source_type="manual", identifier="curated-public-finance-leads",
            region="global", enabled=False,
            config={"catalog": FINANCE_CATALOG_VERSION, "purpose": "source_linked_open_leads"},
            last_synced_at=datetime.now(timezone.utc), last_sync_status="research",
        )
        db.add(source)
        db.flush()

    created: list[str] = []
    retained: list[str] = []
    for item in CURATED_OPEN_LEADS:
        job = db.scalar(select(Job).where(Job.source_id == source.id, Job.external_id == item["external_id"]))
        if job:
            retained.append(item["company"])
            continue
        job = Job(
            source_id=source.id, external_id=item["external_id"], source_type="curated",
            company=item["company"], title=item["title"], apply_url=item["apply_url"],
            location_text=item["location_text"], workplace_type=item["workplace_type"], country_code=item["country_code"],
            description_text=item["description_text"], salary_text=item["salary_text"],
            compensation_verified=False, compensation_confidence=0.0, location_verified=True, freshness_verified=False,
            qualification_status="evergreen", qualification_reason=item["qualification_reason"],
            match_summary="Source-linked public opportunity lead. Verify availability and terms before responding.",
            match_payload={"source_url": item["source_url"], "catalog": FINANCE_CATALOG_VERSION},
            source_updated_at=None, observed_at=utcnow(), content_hash=item["external_id"],
        )
        db.add(job)
        created.append(item["company"])
    db.commit()
    return {"created": created, "retained": retained, "total": len(CURATED_OPEN_LEADS)}
