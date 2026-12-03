from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import AuditEvent, CandidateProfile, JobSource
from app.schemas import JobSourcePayload
from app import main


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        session.add(CandidateProfile(full_name="Test", target_titles=["CFO"], skills=["SEC"]))
        session.commit()
        yield session
    engine.dispose()


def test_source_save_preserves_hidden_query_config(db):
    source = JobSource(name="Search", source_type="adzuna", identifier="CFO", config={"where": "United States", "query": "CFO", "cap": 20, "company": "Old"})
    db.add(source)
    db.commit()
    main.update_source(source.id, JobSourcePayload(name="Search", source_type="adzuna", identifier="CFO", config={"company": "New"}), db)
    assert source.config == {"where": "United States", "query": "CFO", "cap": 20, "company": "New"}


def test_failed_source_attempt_does_not_advance_last_success(db):
    success_at = datetime.now(timezone.utc) - timedelta(hours=2)
    failed_at = datetime.now(timezone.utc)
    source = JobSource(name="Failed", source_type="ashby", identifier="test", last_synced_at=failed_at, last_sync_status="error")
    db.add(source)
    db.add(AuditEvent(entity_type="source", entity_id="1", event_type="sync_success", detail={}, created_at=success_at))
    db.add(AuditEvent(entity_type="source", entity_id="1", event_type="sync_error", detail={}, created_at=failed_at))
    db.commit()
    dashboard = main.dashboard(db)
    assert dashboard["last_discovery_at"].replace(tzinfo=None) == success_at.replace(tzinfo=None)
    assert dashboard["last_discovery_attempt_at"].replace(tzinfo=None) == failed_at.replace(tzinfo=None)


def test_trigger_endpoint_exposes_both_success_and_attempt(db):
    db.add(AuditEvent(entity_type="sec_trigger_scan", entity_id="2026-12-02", event_type="scan_completed", detail={"status": "success", "scanned_filings": 100}))
    db.commit()
    db.add(AuditEvent(entity_type="sec_trigger_scan", entity_id="2026-12-03", event_type="scan_failed", detail={"status": "error", "errors": ["SEC unavailable"]}))
    db.commit()
    data = main.list_trigger_leads("companies", db)
    assert data["last_scan"]["status"] == "success"
    assert data["last_attempt"]["status"] == "error"
    assert data["leads"] == []


def test_paused_gmail_source_is_not_operationally_ready(db, monkeypatch):
    source = JobSource(name="Gmail", source_type="gmail_alert", identifier="alerts", enabled=False, last_sync_status="paused")
    db.add(source)
    db.commit()
    monkeypatch.setattr(main, "get_db", lambda: iter([db]))
    assert main._gmail_last_ok() is False
