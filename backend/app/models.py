from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(180), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), default="")
    website_url: Mapped[str] = mapped_column(String(500), default="")
    location: Mapped[str] = mapped_column(String(180), default="")
    headline: Mapped[str] = mapped_column(String(500), default="")
    work_authorization: Mapped[str] = mapped_column(String(255), default="")
    notice_period: Mapped[str] = mapped_column(String(255), default="")
    resume_filename: Mapped[str | None] = mapped_column(String(500), nullable=True)
    resume_text: Mapped[str] = mapped_column(Text, default="")
    target_titles: Mapped[list[str]] = mapped_column(JSON, default=list)
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    standard_answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    minimum_hourly_rate: Mapped[float] = mapped_column(Float, default=100.0)
    minimum_annual_base: Mapped[float] = mapped_column(Float, default=208000.0)
    hybrid_zip: Mapped[str] = mapped_column(String(16), default="30642")
    hybrid_radius_miles: Mapped[int] = mapped_column(Integer, default=70)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class JobSource(Base):
    __tablename__ = "job_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    source_type: Mapped[str] = mapped_column(String(32))  # greenhouse, lever, gmail_alert, manual
    identifier: Mapped[str] = mapped_column(String(255))  # board token / Lever site / import name
    region: Mapped[str] = mapped_column(String(16), default="global")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str] = mapped_column(String(50), default="never")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    jobs: Mapped[list[Job]] = relationship(back_populates="source")


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_source_external_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("job_sources.id"), nullable=True)
    external_id: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(32), default="manual")
    company: Mapped[str] = mapped_column(String(255), default="")
    title: Mapped[str] = mapped_column(String(255))
    apply_url: Mapped[str] = mapped_column(String(1000), default="")
    location_text: Mapped[str] = mapped_column(String(500), default="")
    workplace_type: Mapped[str] = mapped_column(String(32), default="unknown")
    country_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    description_html: Mapped[str] = mapped_column(Text, default="")
    description_text: Mapped[str] = mapped_column(Text, default="")
    salary_text: Mapped[str] = mapped_column(String(1000), default="")
    salary_min_annual: Mapped[float | None] = mapped_column(Float, nullable=True)
    salary_max_annual: Mapped[float | None] = mapped_column(Float, nullable=True)
    hourly_equivalent: Mapped[float | None] = mapped_column(Float, nullable=True)
    compensation_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    compensation_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    location_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    freshness_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    qualification_status: Mapped[str] = mapped_column(String(40), default="discovered")
    qualification_reason: Mapped[str] = mapped_column(Text, default="")
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_summary: Mapped[str] = mapped_column(Text, default="")
    match_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    source: Mapped[JobSource | None] = relationship(back_populates="jobs")
    application: Mapped[ApplicationDraft | None] = relationship(back_populates="job", uselist=False, cascade="all, delete-orphan")


class ApplicationDraft(Base):
    __tablename__ = "application_drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    state: Mapped[str] = mapped_column(String(40), default="pending_review")
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    resume_bullet_plan: Mapped[list[str]] = mapped_column(JSON, default=list)
    question_answers: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    reviewer_notes: Mapped[str] = mapped_column(Text, default="")
    application_packet_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    autofill_state: Mapped[str] = mapped_column(String(40), default="not_started")
    screenshot_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    job: Mapped[Job] = relationship(back_populates="application")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(100))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SecScanJob(Base):
    """Latest background scan, durably shared by API and worker (singleton id=1)."""
    __tablename__ = "sec_scan_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(String(36), default="")
    state: Mapped[str] = mapped_column(String(16), default="idle")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    progress: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    website_url: Mapped[str] = mapped_column(String(1000), default="")
    ticker: Mapped[str] = mapped_column(String(32), default="")
    cik: Mapped[str] = mapped_column(String(16), default="")
    industry: Mapped[str] = mapped_column(String(255), default="")
    ownership: Mapped[str] = mapped_column(String(64), default="private")
    headquarters: Mapped[str] = mapped_column(String(255), default="")
    target_service: Mapped[str] = mapped_column(String(500), default="")
    outreach_stage: Mapped[str] = mapped_column(String(48), default="research")
    service_fit_score: Mapped[int] = mapped_column(Integer, default=0)
    trigger_score: Mapped[int] = mapped_column(Integer, default=0)
    reachability_score: Mapped[int] = mapped_column(Integer, default=0)
    practical_fit_score: Mapped[int] = mapped_column(Integer, default=0)
    next_action: Mapped[str] = mapped_column(String(500), default="")
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    signals: Mapped[list[AccountSignal]] = relationship(back_populates="account", cascade="all, delete-orphan")
    contacts: Mapped[list[AccountContact]] = relationship(back_populates="account", cascade="all, delete-orphan")
    activities: Mapped[list[OutreachActivity]] = relationship(back_populates="account", cascade="all, delete-orphan")


class AccountSignal(Base):
    __tablename__ = "account_signals"
    __table_args__ = (UniqueConstraint("account_id", "source_key", name="uq_account_signal_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    source_type: Mapped[str] = mapped_column(String(64))
    source_key: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(100), default="general")
    title: Mapped[str] = mapped_column(String(500))
    summary: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(String(1500), default="")
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    signal_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    weight: Mapped[int] = mapped_column(Integer, default=0)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    account: Mapped[Account] = relationship(back_populates="signals")


class AccountContact(Base):
    __tablename__ = "account_contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    name: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(String(255), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    linkedin_url: Mapped[str] = mapped_column(String(1000), default="")
    data_source: Mapped[str] = mapped_column(String(255), default="manual")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    account: Mapped[Account] = relationship(back_populates="contacts")


class OutreachActivity(Base):
    __tablename__ = "outreach_activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    activity_type: Mapped[str] = mapped_column(String(64), default="note")
    outcome: Mapped[str] = mapped_column(String(500), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    next_action: Mapped[str] = mapped_column(String(500), default="")
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    account: Mapped[Account] = relationship(back_populates="activities")
