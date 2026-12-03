from __future__ import annotations

from datetime import datetime
from html import unescape
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.connectors.base import NormalizedJob

BASE_URL = "https://api.ashbyhq.com/posting-api/job-board"


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _text(html: str | None) -> str:
    return BeautifulSoup(unescape(html or ""), "html.parser").get_text(" ", strip=True)


def _country(job: dict[str, Any]) -> str | None:
    address = (job.get("address") or {}).get("postalAddress") or {}
    value = str(address.get("addressCountry") or "").upper()
    if value in {"US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"}:
        return "US"
    return None


def _compensation(job: dict[str, Any]) -> tuple[str, float | None, float | None, str | None]:
    compensation = job.get("compensation") or {}
    summary = str(compensation.get("scrapeableCompensationSalarySummary") or compensation.get("compensationTierSummary") or "")
    components = compensation.get("summaryComponents") or []
    for component in components:
        if str(component.get("compensationType", "")).lower() != "salary":
            continue
        interval = str(component.get("interval") or "").lower()
        if "year" not in interval:
            continue
        return summary or str(component.get("summary") or ""), component.get("minValue"), component.get("maxValue"), "year"
    return summary, None, None, None


async def fetch_ashby_jobs(board_name: str, company_name: str) -> list[NormalizedJob]:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.get(f"{BASE_URL}/{board_name}", params={"includeCompensation": "true"})
        response.raise_for_status()
        payload = response.json()
    normalized: list[NormalizedJob] = []
    for job in payload.get("jobs") or []:
        if job.get("isListed") is False:
            continue
        salary_text, salary_min, salary_max, salary_interval = _compensation(job)
        location = str(job.get("location") or "")
        normalized.append(NormalizedJob(
            external_id=str(job.get("id") or job.get("applyUrl") or job.get("jobUrl") or f"{job.get('title')}:{location}"),
            company=company_name,
            title=str(job.get("title") or ""),
            apply_url=str(job.get("applyUrl") or job.get("jobUrl") or ""),
            location_text=location,
            workplace_type=str(job.get("workplaceType") or "unknown").lower(),
            country_code=_country(job),
            description_html=str(job.get("descriptionHtml") or ""),
            description_text=str(job.get("descriptionPlain") or _text(job.get("descriptionHtml"))),
            salary_text=salary_text,
            salary_min=salary_min,
            salary_max=salary_max,
            salary_interval=salary_interval,
            source_updated_at=_parse_datetime(job.get("publishedAt")),
            raw_payload=job,
        ))
    return normalized
