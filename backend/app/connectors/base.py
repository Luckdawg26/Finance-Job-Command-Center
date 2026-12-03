from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class NormalizedJob:
    external_id: str
    company: str
    title: str
    apply_url: str
    location_text: str
    workplace_type: str
    country_code: str | None
    description_html: str
    description_text: str
    salary_text: str
    salary_min: float | None
    salary_max: float | None
    salary_interval: str | None
    source_updated_at: datetime | None
    raw_payload: dict
