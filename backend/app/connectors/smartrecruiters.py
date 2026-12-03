from __future__ import annotations

from datetime import datetime
from html import unescape
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.connectors.base import NormalizedJob

BASE_URL = "https://api.smartrecruiters.com/v1/companies"


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _text(value: Any) -> str:
    if isinstance(value, list):
        return " ".join(_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(_text(item) for item in value.values())
    return BeautifulSoup(unescape(str(value or "")), "html.parser").get_text(" ", strip=True)


def _location(job: dict[str, Any]) -> str:
    location = job.get("location") or job.get("jobAd", {}).get("location") or {}
    if isinstance(location, str):
        return location
    return ", ".join(str(location.get(key) or "") for key in ("city", "region", "country") if location.get(key))


def _country(job: dict[str, Any]) -> str | None:
    location = job.get("location") or job.get("jobAd", {}).get("location") or {}
    value = str(location.get("country") if isinstance(location, dict) else "").upper()
    return "US" if value in {"US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"} else None


def _company(job: dict[str, Any], fallback: str) -> str:
    value = job.get("company") or job.get("jobAd", {}).get("company") or fallback
    if isinstance(value, dict):
        return str(value.get("name") or value.get("displayName") or value.get("identifier") or fallback)
    return str(value or fallback)


def _salary(job: dict[str, Any]) -> tuple[str, float | None, float | None, str | None]:
    value = job.get("compensation") or job.get("compensationRange") or job.get("jobAd", {}).get("compensation") or {}
    if not isinstance(value, dict):
        return "", None, None, None
    minimum = value.get("min") or value.get("minimum") or value.get("minSalary")
    maximum = value.get("max") or value.get("maximum") or value.get("maxSalary")
    interval = str(value.get("period") or value.get("interval") or "").lower()
    currency = str(value.get("currency") or "USD")
    try:
        minimum_value = float(minimum) if minimum is not None else None
        maximum_value = float(maximum) if maximum is not None else None
    except (TypeError, ValueError):
        return "", None, None, None
    if minimum_value is None and maximum_value is None:
        return "", None, None, None
    label = f"{currency} {minimum_value:,.0f}" if minimum_value is not None else ""
    if maximum_value is not None:
        label += f" - {maximum_value:,.0f}" if label else f"{currency} {maximum_value:,.0f}"
    if interval:
        label += f" per {interval}"
    annual = "year" if any(word in interval for word in ("year", "annual")) else None
    hourly = "hour" if "hour" in interval else annual
    return label, minimum_value, maximum_value, hourly


async def fetch_smartrecruiters_jobs(company_identifier: str, company_name: str) -> list[NormalizedJob]:
    """Read public postings only for a user-approved SmartRecruiters company identifier."""
    offset = 0
    limit = 100
    postings: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        while offset < 500:
            response = await client.get(
                f"{BASE_URL}/{company_identifier}/postings",
                params={"limit": limit, "offset": offset},
            )
            response.raise_for_status()
            payload = response.json()
            page = payload.get("content") or payload.get("postings") or []
            postings.extend(item for item in page if isinstance(item, dict))
            total = int(payload.get("totalFound") or payload.get("total") or len(page))
            if not page or offset + len(page) >= total:
                break
            offset += len(page)

        normalized: list[NormalizedJob] = []
        for posting in postings:
            posting_id = str(posting.get("id") or posting.get("refNumber") or "")
            detail = posting
            if posting_id:
                detail_response = await client.get(f"{BASE_URL}/{company_identifier}/postings/{posting_id}")
                if detail_response.is_success:
                    detail = {**posting, **detail_response.json()}
            description_html = str(
                detail.get("jobAd", {}).get("sections")
                or detail.get("jobAd", {}).get("jobDescription")
                or detail.get("description")
                or ""
            )
            location = _location(detail)
            salary_text, salary_min, salary_max, salary_interval = _salary(detail)
            workplace_hint = " ".join(
                [location, str(detail.get("remote") or ""), str(detail.get("workplaceType") or ""), str(detail.get("jobAd", {}).get("workplaceType") or "")]
            ).lower()
            workplace = "remote" if "remote" in workplace_hint else "hybrid" if "hybrid" in workplace_hint else "unknown"
            normalized.append(NormalizedJob(
                external_id=posting_id or str(detail.get("postingUrl") or detail.get("name") or "smartrecruiters-posting"),
                company=_company(detail, company_name),
                title=str(detail.get("name") or detail.get("title") or ""),
                apply_url=str(detail.get("applyUrl") or detail.get("postingUrl") or ""),
                location_text=location,
                workplace_type=workplace,
                country_code=_country(detail),
                description_html=description_html,
                description_text=_text(description_html),
                salary_text=salary_text,
                salary_min=salary_min,
                salary_max=salary_max,
                salary_interval=salary_interval,
                source_updated_at=_parse_datetime(str(detail.get("releasedDate") or detail.get("releasedDateTime") or "") or None),
                raw_payload=detail,
            ))
    return normalized
