from __future__ import annotations

from html import unescape
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.connectors.base import NormalizedJob
from app.services.filters import classify_workplace


def _text(html: str | None) -> str:
    return BeautifulSoup(unescape(html or ""), "html.parser").get_text(" ", strip=True)


async def fetch_lever_jobs(site: str, company_name: str, region: str = "global") -> list[NormalizedJob]:
    base = "https://api.eu.lever.co" if region == "eu" else "https://api.lever.co"
    postings: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"Accept": "application/json"}) as client:
        skip = 0
        while True:
            response = await client.get(f"{base}/v0/postings/{site}", params={"mode": "json", "skip": skip, "limit": 50})
            response.raise_for_status()
            page: list[dict[str, Any]] = response.json()
            postings.extend(page)
            if len(page) < 50:
                break
            skip += len(page)

    normalized: list[NormalizedJob] = []
    for job in postings:
        categories = job.get("categories") or {}
        location = categories.get("location") or ""
        all_locations = categories.get("allLocations") or []
        if all_locations:
            location = " | ".join(all_locations)
        description_html = job.get("description") or job.get("descriptionBody") or ""
        salary_range = job.get("salaryRange") or {}
        salary_description = job.get("salaryDescriptionPlain") or job.get("salaryDescription") or ""
        interval = salary_range.get("interval")
        normalized.append(NormalizedJob(
            external_id=str(job["id"]),
            company=company_name,
            title=job.get("text") or "",
            apply_url=job.get("applyUrl") or job.get("hostedUrl") or "",
            location_text=location,
            workplace_type=classify_workplace(location, job.get("workplaceType")),
            country_code=job.get("country"),
            description_html=description_html,
            description_text=job.get("descriptionPlain") or _text(description_html),
            salary_text=salary_description,
            salary_min=salary_range.get("min"),
            salary_max=salary_range.get("max"),
            salary_interval=interval,
            source_updated_at=None,  # Public Lever API does not document an updated timestamp.
            raw_payload=job,
        ))
    return normalized
