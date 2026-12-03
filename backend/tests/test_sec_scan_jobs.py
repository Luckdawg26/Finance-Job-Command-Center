"""Offline background scan coordination and API regression tests."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main, tasks
from app.config import Settings
from app.database import Base
from app.models import AuditEvent, SecScanJob, utcnow
from app.services import sec_scan_jobs as jobs
from app.services.edgar_triggers import last_attempt, last_scan


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


@pytest.fixture
def settings():
    return Settings(_env_file=None, sec_watch_enabled=True, sec_user_agent="Offline test test@example.invalid")


def test_idle_status_initializes_and_survives_new_session(db):
    assert jobs.latest_job(db)["state"] == "idle"
    with Session(db.get_bind()) as another:
        assert jobs.latest_job(another)["job_id"] is None


def test_queued_duplicate_joins_without_dispatching_twice(db):
    dispatched = []
    first = jobs.queue_scan(db, dispatched.append)
    second = jobs.queue_scan(db, dispatched.append)
    assert first["state"] == second["state"] == "queued"
    assert first["job_id"] == second["job_id"]
    assert dispatched == [first["job_id"]]
    assert first["started_at"]


def test_running_duplicate_and_worker_redelivery_are_fenced(db, settings):
    job, _ = jobs.reserve_scan(db)
    called = []

    def runner(session, config, *, progress_callback):
        called.append(True)
        active = jobs.latest_job(session)
        assert active["state"] == "running"
        joined, created = jobs.reserve_scan(session)
        assert not created and joined["job_id"] == job["job_id"]
        assert jobs.execute_job(session, config, job["job_id"], runner=lambda *a, **k: pytest.fail("redelivery ran"))["status"] == "joined"
        progress_callback({"phase": "enriching", "candidates_total": 821, "candidates_processed": 400})
        with Session(session.get_bind()) as observer:
            assert jobs.latest_job(observer)["progress"]["candidates_total"] == 821
        return {"status": "success", "scanned_filings": 6000, "scope": {"complete": True}}

    result = jobs.execute_job(db, settings, job["job_id"], runner=runner)
    assert len(called) == 1 and result["status"] == "success"
    status = jobs.latest_job(db)
    assert status["state"] == "completed" and status["result"]["scanned_filings"] == 6000
    assert status["result"]["at"]
    assert jobs.execute_job(db, settings, job["job_id"], runner=runner)["status"] == "joined"


def test_partial_completion_is_not_falsified_success(db, settings):
    job, _ = jobs.reserve_scan(db)
    result = jobs.execute_job(db, settings, job["job_id"], runner=lambda *a, **k: {"status": "partial", "errors": ["SEC unavailable"], "scope": {"complete": False}})
    assert result["status"] == "partial"
    assert jobs.latest_job(db)["state"] == "completed"
    assert jobs.latest_job(db)["result"]["scope"]["complete"] is False


def test_worker_exception_is_failed_audited_and_can_retry(db, settings):
    job, _ = jobs.reserve_scan(db)

    def broken(*args, **kwargs):
        raise RuntimeError("worker exception")

    result = jobs.execute_job(db, settings, job["job_id"], runner=broken)
    assert result["status"] == "error" and "worker exception" in result["errors"][0]
    assert jobs.latest_job(db)["state"] == "failed"
    assert last_attempt(db)["status"] == "error" and last_scan(db) is None
    new, created = jobs.reserve_scan(db)
    assert created and new["job_id"] != job["job_id"]
    # A delayed/redelivered old task cannot run or overwrite the new reservation.
    assert jobs.execute_job(db, settings, job["job_id"], runner=broken)["status"] == "joined"
    jobs.finish_job(db, job["job_id"], {"status": "success"})
    assert jobs.latest_job(db)["job_id"] == new["job_id"]
    assert jobs.latest_job(db)["state"] == "queued"


def test_broker_failure_records_error_and_does_not_leave_permanent_queue(db):
    def broken(_):
        raise ConnectionError("Redis unavailable")

    with pytest.raises(RuntimeError, match="Could not queue"):
        jobs.queue_scan(db, broken)
    assert jobs.latest_job(db)["state"] == "failed"
    assert last_attempt(db)["status"] == "error"
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == 1
    assert jobs.reserve_scan(db)[1]


@pytest.mark.parametrize("state,age", [("queued", 6), ("running", 41)])
def test_interrupted_jobs_expire_honestly_once(db, state, age):
    job, _ = jobs.reserve_scan(db)
    row = db.get(SecScanJob, 1)
    row.state = state
    row.started_at = utcnow() - timedelta(minutes=age)
    row.progress = {"scanned_filings": 50, "candidates_total": 20}
    db.commit()
    status = jobs.latest_job(db)
    assert status["state"] == "failed"
    assert status["result"]["scanned_filings"] == 50
    assert status["result"]["candidates"] == 20
    assert status["result"]["scope"]["complete"] is False
    jobs.latest_job(db)
    assert db.scalar(select(func.count()).select_from(AuditEvent)) == 1


def test_newest_failed_job_does_not_replace_success_audit(db):
    db.add(AuditEvent(entity_type="sec_trigger_scan", entity_id="legacy", event_type="scan_completed", detail={"scanned_filings": 5581}, created_at=utcnow() - timedelta(days=6)))
    db.commit()
    job, _ = jobs.reserve_scan(db)
    jobs.fail_job(db, job["job_id"], "Could not start")
    assert last_scan(db)["scanned_filings"] == 5581
    assert last_attempt(db)["status"] == "error"
    assert last_attempt(db)["scanned_filings"] == 0


@pytest.fixture
def client(db, monkeypatch):
    main.app.dependency_overrides[main.get_db] = lambda: db
    monkeypatch.setattr(main, "settings", SimpleNamespace(sec_ready=True))
    client = TestClient(main.app)
    try:
        yield client
    finally:
        client.close()
        main.app.dependency_overrides.clear()


def test_start_endpoint_is_202_and_status_is_durable(client, db, monkeypatch):
    calls = []
    monkeypatch.setattr(tasks.run_sec_trigger_job, "apply_async", lambda **kw: calls.append(kw))
    first = client.post("/api/triggers/scan/start")
    second = client.post("/api/triggers/scan/start")
    assert first.status_code == second.status_code == 202
    assert first.json()["job_id"] == second.json()["job_id"]
    assert len(calls) == 1 and calls[0]["retry"] is False
    assert client.get("/api/triggers/scan/status").json()["state"] == "queued"
    assert client.post("/api/triggers/scan").status_code == 409


def test_start_endpoint_broker_failure_is_readable_503(client, db, monkeypatch):
    def broken(**kwargs):
        raise ConnectionError("unavailable")
    monkeypatch.setattr(tasks.run_sec_trigger_job, "apply_async", broken)
    response = client.post("/api/triggers/scan/start")
    assert response.status_code == 503 and "background worker" in response.json()["detail"]
    assert client.get("/api/triggers/scan/status").json()["state"] == "failed"


def test_unconfigured_sec_cannot_queue(client, monkeypatch):
    monkeypatch.setattr(main, "settings", SimpleNamespace(sec_ready=False))
    monkeypatch.setattr(tasks.run_sec_trigger_job, "apply_async", lambda **k: pytest.fail("queued unconfigured scan"))
    assert client.post("/api/triggers/scan/start").status_code == 400


def test_scheduled_scan_joins_existing_job(db, settings, monkeypatch):
    job, _ = jobs.reserve_scan(db)
    monkeypatch.setattr(tasks, "settings", SimpleNamespace(sec_ready=True, trigger_scan_scheduled=True))
    monkeypatch.setattr(tasks, "create_tables", lambda: None)
    # Keep the test fixture session open after the task's finally block.
    proxy = SimpleNamespace(**{name: getattr(db, name) for name in ["get", "scalar", "begin_nested", "flush", "add", "commit"]}, close=lambda: None)
    monkeypatch.setattr(tasks, "session_scope", lambda: proxy)
    assert tasks.scan_sec_triggers()["job_id"] == job["job_id"]
    assert jobs.latest_job(db)["state"] == "queued"
