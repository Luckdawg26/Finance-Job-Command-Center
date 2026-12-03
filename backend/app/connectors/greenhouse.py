from __future__ import annotations

from datetime import datetime
from html import unescape
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.connectors.base import NormalizedJob
from app.services.filters import classify_workplace

BASE_URL = "https://boards-api.greenhouse.io/v1/boards"


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _text(html: str | None) -> str:
    return BeautifulSoup(unescape(html or ""), "html.parser").get_text(" ", strip=True)


async def fetch_greenhouse_jobs(board_token: str, company_name: str) -> list[NormalizedJob]:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.get(f"{BASE_URL}/{board_token}/jobs", params={"content": "true"})
        response.raise_for_status()
        jobs: list[dict[str, Any]] = response.json().get("jobs", [])
        normalized: list[NormalizedJob] = []
        for job in jobs:
            detail = job
            try:
                pay_response = await client.get(f"{BASE_URL}/{board_token}/jobs/{job['id']}", params={"pay_transparency": "true"})
                pay_response.raise_for_status()
                detail = pay_response.json()
            except httpx.HTTPError:
                # Keep discovery resilient; hard compensation gating will exclude missing pay.
                detail = job

            ranges = detail.get("pay_input_ranges") or []
            first_range = ranges[0] if ranges else {}
            salary_min = (first_range.get("min_cents") or 0) / 100 or None
            salary_max = (first_range.get("max_cents") or 0) / 100 or None
            location = (detail.get("location") or {}).get("name") or (job.get("location") or {}).get("name") or ""
            content = detail.get("content") or job.get("content") or ""
            salary_text = " ".join(filter(None, [first_range.get("title"), first_range.get("blurb")]))
            normalized.append(NormalizedJob(
                external_id=str(job["id"]),
                company=company_name,
                title=detail.get("title") or job.get("title") or "",
                apply_url=detail.get("absolute_url") or job.get("absolute_url") or "",
                location_text=location,
                workplace_type=classify_workplace(location),
                country_code="US" if "united states" in location.lower() or ", us" in location.lower() else None,
                description_html=content,
                description_text=_text(content),
                salary_text=salary_text,
                salary_min=salary_min,
                salary_max=salary_max,
                salary_interval="year" if salary_min else None,
                source_updated_at=_parse_datetime(detail.get("updated_at") or job.get("updated_at")),
                raw_payload=detail,
            ))
        return normalized
