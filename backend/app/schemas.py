from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class CandidateProfilePayload(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    linkedin_url: str = ""
    website_url: str = ""
    location: str = ""
    headline: str = ""
    work_authorization: str = ""
    notice_period: str = ""
    target_titles: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    standard_answers: dict[str, Any] = Field(default_factory=dict)
    minimum_hourly_rate: float = 100
    minimum_annual_base: float = 208000
    hybrid_zip: str = "30642"
    hybrid_radius_miles: int = 70


class JobSourcePayload(BaseModel):
    name: str
    source_type: str = Field(pattern="^(greenhouse|lever|ashby|smartrecruiters|adzuna|gmail_alert|manual)$")
    identifier: str
    region: str = Field(default="global", pattern="^(global|eu)$")
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class ManualJobPayload(BaseModel):
    title: str
    company: str
    apply_url: str
    location_text: str = ""
    workplace_type: str = "unknown"
    country_code: str | None = "US"
    description_text: str
    salary_text: str = ""
    source_updated_at: datetime | None = None


class ReviewActionPayload(BaseModel):
    state: str = Field(pattern="^(applied|rejected|interview)$")
    reviewer_notes: str = ""


class ApplicationEditPayload(BaseModel):
    cover_letter: str | None = None
    resume_bullet_plan: list[str] | None = None
    question_answers: dict[str, str] | None = None
    reviewer_notes: str | None = None


class SourceSyncResponse(BaseModel):
    status: str
    detail: str
    task_id: str | None = None
    results: list[dict[str, Any]] = Field(default_factory=list)


class AccountPayload(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    website_url: str = ""
    ticker: str = ""
    cik: str = ""
    industry: str = ""
    ownership: str = "private"
    headquarters: str = ""
    target_service: str = ""
    outreach_stage: str = Field(default="research", pattern="^(research|call_this_week|nurture|active_conversation|proposal|do_not_pursue)$")
    service_fit_score: int = Field(default=0, ge=0, le=40)
    trigger_score: int = Field(default=0, ge=0, le=25)
    reachability_score: int = Field(default=0, ge=0, le=20)
    practical_fit_score: int = Field(default=0, ge=0, le=15)
    next_action: str = ""
    next_action_at: datetime | None = None
    notes: str = ""


class AccountContactPayload(BaseModel):
    name: str = ""
    role: str = ""
    email: str = ""
    phone: str = ""
    linkedin_url: str = ""
    data_source: str = "manual"
    notes: str = ""


class AccountSignalPayload(BaseModel):
    category: str = "manual"
    title: str = Field(min_length=1, max_length=500)
    summary: str = ""
    source_url: str = ""
    signal_date: datetime | None = None
    weight: int = Field(default=0, ge=0, le=25)


class OutreachActivityPayload(BaseModel):
    activity_type: str = Field(default="note", pattern="^(call|email|research|meeting|note|proposal)$")
    outcome: str = ""
    notes: str = ""
    next_action: str = ""
    next_action_at: datetime | None = None
