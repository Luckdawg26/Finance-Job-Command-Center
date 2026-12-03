from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from app.config import Settings
from app.connectors.base import NormalizedJob
from app.services.filters import classify_workplace


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def fetch_adzuna_jobs(source_name: str, query: str, where: str, settings: Settings) -> list[NormalizedJob]:
    if not settings.adzuna_ready or not settings.adzuna_app_key:
        raise RuntimeError("Adzuna is not configured. Add ADZUNA_APP_ID and ADZUNA_APP_KEY to the local .env, then restart the stack.")
    results: list[dict[str, Any]] = []
    params = {
        "app_id": settings.adzuna_app_id,
        "app_key": settings.adzuna_app_key.get_secret_value(),
        "what": query,
        "where": where,
        "results_per_page": settings.adzuna_results_per_page,
        "content-type": "application/json",
        "max_days_old": settings.adzuna_max_days_old,
        "sort_by": "date",
    }
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        for page in (1, 2):
            url = f"https://api.adzuna.com/v1/api/jobs/{settings.adzuna_country}/search/{page}"
            response = await client.get(url, params=params)
            response.raise_for_status()
            batch = response.json().get("results") or []
            results.extend(batch)
            if len(batch) < settings.adzuna_results_per_page:
                break
    normalized: list[NormalizedJob] = []
    for job in results:
        location = str((job.get("location") or {}).get("display_name") or "")
        predicted = str(job.get("salary_is_predicted") or "0") == "1"
        has_pay = bool(job.get("salary_min") and job.get("salary_max")) and not predicted
        normalized.append(NormalizedJob(
            external_id=str(job.get("id") or job.get("redirect_url") or job.get("title")),
            company=str((job.get("company") or {}).get("display_name") or source_name),
            title=str(job.get("title") or ""),
            apply_url=str(job.get("redirect_url") or ""),
            location_text=location,
            workplace_type=classify_workplace(location, "remote" if "remote" in f"{location} {job.get('title', '')}".lower() else "unknown"),
            country_code="US" if settings.adzuna_country.lower() == "us" else None,
            description_html=str(job.get("description") or ""),
            description_text=str(job.get("description") or ""),
            salary_text=f"${job.get('salary_min'):,.0f} - ${job.get('salary_max'):,.0f} per year (stated in listing)" if has_pay else "",
            salary_min=job.get("salary_min") if has_pay else None,
            salary_max=job.get("salary_max") if has_pay else None,
            salary_interval="year" if has_pay else None,
            source_updated_at=_parse_datetime(job.get("created")),
            raw_payload=job,
        ))
    return normalized
