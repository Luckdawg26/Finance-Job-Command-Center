"""Durable SEC scan coordination using the existing PostgreSQL/Celery stack.

The singleton row is locked while reserving work. Duplicate clicks, browser reloads,
and scheduled invocations join the active run; task redelivery cannot start it twice.
No HTTP request needs to stay open while EDGAR is being checked.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AuditEvent, SecScanJob, utcnow
from app.services import edgar_triggers as sec

ACTIVE_STATES = ("queued", "running")
QUEUE_TIMEOUT = timedelta(minutes=5)
RUN_TIMEOUT = timedelta(minutes=40)  # exceeds scanner's 30-minute cooperative budget


def _json_safe(value: Any) -> Any:
    return json.loads(json.dumps(value, default=lambda v: v.isoformat() if isinstance(v, datetime) else str(v)))


def _failure(message: str) -> dict[str, Any]:
    return {"status": "error", "at": utcnow().isoformat(), "errors": [message],
            "scanned_filings": 0, "candidates": 0, "created": 0, "updated": 0,
            "new_signals": 0, "partner_signals": 0, "scope": {"complete": False}}


def _audit_failure(db: Session, job_id: str, result: dict[str, Any]) -> None:
    db.add(AuditEvent(entity_type="sec_trigger_scan", entity_id=job_id,
                      event_type="scan_failed", detail=result))


def ensure_job_row(db: Session) -> SecScanJob:
    row = db.get(SecScanJob, 1)
    if row is None:
        try:
            with db.begin_nested():
                db.add(SecScanJob(id=1, state="idle"))
                db.flush()
        except IntegrityError:
            pass  # another caller created the singleton; the savepoint alone rolled back
        row = db.get(SecScanJob, 1)
    if row is None:
        raise RuntimeError("Could not initialize SEC scan coordination")
    return row


def _locked_row(db: Session) -> SecScanJob:
    ensure_job_row(db)
    # populate_existing prevents a stale identity-map value after waiting for the lock.
    return db.scalar(select(SecScanJob).where(SecScanJob.id == 1)
                     .with_for_update().execution_options(populate_existing=True))


def _expire_locked(db: Session, row: SecScanJob) -> bool:
    if row.state not in ACTIVE_STATES:
        return False
    started = row.started_at or row.updated_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    timeout = QUEUE_TIMEOUT if row.state == "queued" else RUN_TIMEOUT
    if utcnow() - started <= timeout:
        return False
    detail = ("The background worker did not start this scan within five minutes. Check that the worker is running, then retry."
              if row.state == "queued" else
              "The scan was interrupted or exceeded its worker lifetime. Saved leads are retained; retry after checking the worker.")
    result = _failure(detail)
    progress = row.progress or {}
    for key in ("scanned_filings", "candidates"):
        result[key] = progress.get(key, progress.get("candidates_total", 0) if key == "candidates" else 0)
    row.state, row.result, row.updated_at = "failed", result, utcnow()
    _audit_failure(db, row.job_id, result)
    return True


def job_dict(row: SecScanJob) -> dict[str, Any]:
    return {"job_id": row.job_id or None, "state": row.state,
            "started_at": row.started_at, "updated_at": row.updated_at,
            "progress": row.progress or {}, "result": row.result}


def latest_job(db: Session) -> dict[str, Any]:
    row = _locked_row(db)
    _expire_locked(db, row)
    data = job_dict(row)
    db.commit()  # release reservation lock promptly; scans never hold it during HTTP I/O
    return data


def reserve_scan(db: Session) -> tuple[dict[str, Any], bool]:
    row = _locked_row(db)
    _expire_locked(db, row)
    if row.state in ACTIVE_STATES:
        data = job_dict(row)
        db.commit()
        return data, False
    row.job_id, row.state = str(uuid4()), "queued"
    row.started_at = row.updated_at = utcnow()
    row.progress = {"phase": "queued", "scanned_filings": 0, "candidates_total": 0,
                    "candidates_processed": 0, "sec_requests": 0}
    row.result = None
    db.commit()
    return job_dict(row), True


def finish_job(db: Session, job_id: str, result: dict[str, Any], *, audit_failure: bool = False) -> dict[str, Any]:
    result = _json_safe(result)
    result.setdefault("at", utcnow().isoformat())
    state = "failed" if result.get("status") == "error" else "completed"
    changed = db.execute(update(SecScanJob).where(SecScanJob.id == 1, SecScanJob.job_id == job_id,
                                                SecScanJob.state.in_(ACTIVE_STATES))
                         .values(state=state, result=result, updated_at=utcnow()))
    if changed.rowcount and audit_failure:
        _audit_failure(db, job_id, result)
    db.commit()
    return result


def fail_job(db: Session, job_id: str, message: str) -> dict[str, Any]:
    return finish_job(db, job_id, _failure(message), audit_failure=True)


def queue_scan(db: Session, dispatch: Callable[[str], Any]) -> dict[str, Any]:
    data, created = reserve_scan(db)
    if created:
        try:
            dispatch(data["job_id"])
        except Exception as exc:
            db.rollback()
            fail_job(db, data["job_id"], f"Could not queue SEC scan: {type(exc).__name__}: {exc}")
            raise RuntimeError("Could not queue SEC scan. Check Redis and the background worker, then retry.") from exc
    return latest_job(db)


def execute_job(db: Session, settings: Settings, job_id: str,
                runner: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    claimed = db.execute(update(SecScanJob).where(SecScanJob.id == 1, SecScanJob.job_id == job_id,
                                                 SecScanJob.state == "queued")
                          .values(state="running", updated_at=utcnow(), progress={"phase": "searching"}))
    db.commit()
    if not claimed.rowcount:
        return {"status": "joined", "detail": "This job was already claimed, completed, or superseded.", "job_id": job_id}

    bind = db.get_bind()

    def progress(data: dict[str, Any]) -> None:
        # Separate session: do not commit or roll back the scanner's account transaction.
        with Session(bind, expire_on_commit=False) as progress_db:
            progress_db.execute(update(SecScanJob).where(SecScanJob.id == 1, SecScanJob.job_id == job_id,
                                                        SecScanJob.state == "running")
                                .values(progress=_json_safe(data), updated_at=utcnow()))
            progress_db.commit()

    try:
        result = (runner or sec.run_trigger_scan)(db, settings, progress_callback=progress)
    except Exception as exc:
        db.rollback()
        return fail_job(db, job_id, f"Background SEC scan failed: {type(exc).__name__}: {exc}. Saved leads are retained.")
    return finish_job(db, job_id, result)
