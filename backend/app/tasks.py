from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.config import get_settings
from app.database import create_tables, session_scope
from app.services.discovery import sync_all_sources, sync_source
from app.services.sec_watch import sync_all_sec_accounts
from app.services.edgar_triggers import run_trigger_scan
from app.models import JobSource
from app.services.sec_scan_jobs import execute_job, reserve_scan

settings = get_settings()
celery_app = Celery("finance_job_command_center", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.timezone = "America/New_York"
celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.accept_content = ["json"]
celery_app.conf.broker_connection_timeout = 3
celery_app.conf.beat_schedule = {
    "daily-sec-trigger-scan": {
        "task": "app.tasks.scan_sec_triggers",
        "schedule": crontab(hour=settings.trigger_scan_hour, minute=15, day_of_week="mon-sat"),
    },
    "refresh-enabled-public-job-sources": {
        "task": "app.tasks.refresh_all_sources",
        "schedule": settings.discovery_interval_hours * 60 * 60,
        "options": {"expires": settings.discovery_interval_hours * 60 * 60 - 60},
    },
    "refresh-enabled-sec-account-watch": {
        "task": "app.tasks.refresh_sec_accounts",
        "schedule": settings.discovery_interval_hours * 60 * 60,
        "options": {"expires": settings.discovery_interval_hours * 60 * 60 - 60},
    },
}


@celery_app.task(name="app.tasks.refresh_all_sources")
def refresh_all_sources() -> dict:
    if not settings.scheduled_discovery_enabled:
        return {"status": "disabled", "detail": "Set SCHEDULED_DISCOVERY_ENABLED=true after reviewing sources."}
    create_tables()
    db = session_scope()
    try:
        return {"status": "complete", "results": sync_all_sources(db)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.refresh_sec_accounts")
def refresh_sec_accounts() -> dict:
    if not settings.scheduled_discovery_enabled or not settings.sec_ready:
        return {"status": "disabled", "detail": "Enable scheduled discovery and configure SEC Watch before automated account monitoring."}
    create_tables()
    db = session_scope()
    try:
        return {"status": "complete", "results": sync_all_sec_accounts(db, settings)}
    finally:
        db.close()


@celery_app.task(name="app.tasks.scan_sec_triggers")
def scan_sec_triggers() -> dict:
    if not settings.trigger_scan_scheduled or not settings.sec_ready:
        return {"status": "disabled", "detail": "Set TRIGGER_SCAN_SCHEDULED=true and configure SEC access to run the daily trigger scan."}
    create_tables()
    db = session_scope()
    try:
        job, created = reserve_scan(db)
        if not created:
            return {"status": "joined", "job_id": job["job_id"], "detail": "An SEC scan is already active."}
        return execute_job(db, settings, job["job_id"])
    finally:
        db.close()


@celery_app.task(name="app.tasks.run_sec_trigger_job", acks_late=True,
                 soft_time_limit=1900, time_limit=1920)
def run_sec_trigger_job(job_id: str) -> dict:
    create_tables()
    db = session_scope()
    try:
        return execute_job(db, settings, job_id)
    finally:
        db.close()


@celery_app.task(name="app.tasks.refresh_source")
def refresh_source(source_id: int) -> dict:
    create_tables()
    db = session_scope()
    try:
        source = db.get(JobSource, source_id)
        if not source:
            return {"status": "error", "detail": "Source not found"}
        return sync_source(db, source)
    finally:
        db.close()
