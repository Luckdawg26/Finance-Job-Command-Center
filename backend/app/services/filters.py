from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

ANNUAL_HOURS = 2080
US_MARKERS = ("united states", "u.s.", "u.s.a", "usa", "us only", "remote - us", "remote, us")
US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "IA", "ID", "IL", "IN", "KS", "KY", "LA", "MA", "MD", "ME", "MI", "MN", "MO", "MS", "MT", "NC", "ND", "NE", "NH", "NJ", "NM", "NV", "NY", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VA", "VT", "WA", "WI", "WV", "WY", "DC",
}
TITLE_SIGNALS = (
    "fractional cfo", "interim cfo", "chief financial officer", "chief accounting officer",
    "controller", "fp&a", "financial planning", "technical accounting", "finance director",
    "finance consultant", "sec reporting", "capital markets", "strategic finance",
    "principal accounting officer", "head of finance", "head of accounting", "director of finance",
    "vp finance", "vp, finance", "vp of finance", "vice president, finance", "vice president of finance",
    "vice president finance", "external reporting", "financial reporting", "treasurer", "restructuring",
)
TITLE_PATTERNS = (re.compile(r"\bcfo\b"), re.compile(r"\bcao\b"), re.compile(r"\bvp\b.*\bfinance\b"))
SENIOR_SIGNALS = (
    "chief financial officer", "chief accounting officer", "principal accounting officer", "head of finance",
    "controller", "finance director", "director of finance", "vp finance", "vp, finance", "vp of finance",
    "vice president, finance", "vice president of finance", "vice president finance", "sec reporting",
    "treasurer", "fractional cfo", "interim cfo",
)
SENIOR_FRESHNESS_HOURS = 14 * 24
DEFAULT_FRESHNESS_HOURS = 72
GEORGIA_MARKERS = ("atlanta", "athens", "buckhead", "alpharetta", "roswell", "marietta", "sandy springs", "ga 3", "georgia", ", ga")


def is_senior_finance_title(title: str) -> bool:
    value = (title or "").lower()
    if "assistant controller" in value or "accounts payable" in value:
        return False
    return any(signal in value for signal in SENIOR_SIGNALS) or any(p.search(value) for p in TITLE_PATTERNS)


def freshness_hours_for(title: str) -> int:
    return SENIOR_FRESHNESS_HOURS if is_senior_finance_title(title) else DEFAULT_FRESHNESS_HOURS


@dataclass
class CompensationResult:
    verified: bool
    hourly_equivalent: float | None
    annual_min: float | None
    annual_max: float | None
    confidence: float
    reason: str


def clean_money(value: str) -> float:
    return float(value.replace("$", "").replace(",", "").strip())


def parse_compensation(text: str, supplied_min: float | None = None, supplied_max: float | None = None, interval: str | None = None) -> CompensationResult:
    """Only accepts compensation explicitly provided by the job source or listing text."""
    if supplied_min is not None:
        unit = (interval or "").lower()
        if unit in {"hour", "hourly", "hr"}:
            return CompensationResult(True, supplied_min, supplied_min * ANNUAL_HOURS, (supplied_max or supplied_min) * ANNUAL_HOURS, 1.0, "Verified hourly range supplied by source")
        if unit in {"year", "annual", "yearly"}:
            return CompensationResult(True, supplied_min / ANNUAL_HOURS, supplied_min, supplied_max or supplied_min, 1.0, "Verified annual range supplied by source")

    normalized = (text or "").lower().replace("–", "-").replace("—", "-")
    if not normalized:
        return CompensationResult(False, None, None, None, 0.0, "No compensation supplied")

    hourly = re.search(r"\$?\s*([\d,]+(?:\.\d+)?)\s*(?:-|to)\s*\$?\s*([\d,]+(?:\.\d+)?)\s*(?:/\s*(?:hr|hour)|per\s+hour|hourly)", normalized)
    if hourly:
        low, high = clean_money(hourly.group(1)), clean_money(hourly.group(2))
        return CompensationResult(True, low, low * ANNUAL_HOURS, high * ANNUAL_HOURS, 1.0, "Verified hourly range in listing")

    hourly_single = re.search(r"\$?\s*([\d,]+(?:\.\d+)?)\s*(?:/\s*(?:hr|hour)|per\s+hour|hourly)", normalized)
    if hourly_single:
        low = clean_money(hourly_single.group(1))
        return CompensationResult(True, low, low * ANNUAL_HOURS, low * ANNUAL_HOURS, 1.0, "Verified hourly rate in listing")

    annual = re.search(r"\$?\s*([\d,]{5,})\s*(?:-|to)\s*\$?\s*([\d,]{5,})\s*(?:per\s+year|annually|annual|base\s+salary|salary)?", normalized)
    if annual:
        low, high = clean_money(annual.group(1)), clean_money(annual.group(2))
        return CompensationResult(True, low / ANNUAL_HOURS, low, high, 1.0, "Verified annual range in listing")

    annual_single = re.search(r"\$?\s*([\d,]{6,})\s*(?:per\s+year|annually|annual\s+salary|base\s+salary)", normalized)
    if annual_single:
        low = clean_money(annual_single.group(1))
        return CompensationResult(True, low / ANNUAL_HOURS, low, low, 1.0, "Verified annual salary in listing")

    return CompensationResult(False, None, None, None, 0.0, "Compensation is missing or not expressed as a usable rate")


def classify_workplace(location: str, workplace_hint: str | None = None) -> str:
    value = f"{workplace_hint or ''} {location or ''}".lower()
    if "remote" in value:
        return "remote"
    if "hybrid" in value:
        return "hybrid"
    return "onsite" if value.strip() else "unknown"


def is_us_role(location: str, country_code: str | None, workplace_type: str) -> bool:
    if country_code:
        return country_code.upper() in {"US", "USA"}
    text = (location or "").lower()
    if workplace_type == "remote" and any(marker in text for marker in US_MARKERS):
        return True
    state_codes = set(re.findall(r"\b[A-Z]{2}\b", location or ""))
    return workplace_type in {"remote", "hybrid"} and bool(state_codes & US_STATE_CODES)


def hybrid_location_is_reviewable(location: str, candidate_zip: str) -> tuple[bool, str]:
    """Strictly avoid pretending that an un-geocoded city is inside a radius.

    The app accepts explicit nearby city markers as a reviewable local hybrid job and tells the
    reviewer to confirm commute distance. A configured geocoder can later turn this into an exact gate.
    """
    text = (location or "").lower()
    nearby_markers = ("atlanta", "athens", "buckhead", "alpharetta", "roswell", "marietta", "sandy springs", "ga 3", "georgia")
    if any(marker in text for marker in nearby_markers):
        return True, "Hybrid location is in the configured Georgia review area; confirm actual commute distance before applying"
    if candidate_zip and candidate_zip.lower() in text:
        return True, "Hybrid location matches candidate ZIP"
    return False, "Hybrid location cannot be verified within the configured radius"


def is_fresh(source_updated_at: datetime | None, observed_at: datetime, hours: int = 72) -> bool:
    if source_updated_at is None:
        return False
    timestamp = source_updated_at
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp >= datetime.now(timezone.utc) - timedelta(hours=hours)


def title_is_in_scope(title: str, targets: Iterable[str]) -> bool:
    value = (title or "").lower()
    target_signals = [t.lower() for t in targets if t]
    return (any(signal in value for signal in target_signals) or any(signal in value for signal in TITLE_SIGNALS)
            or any(p.search(value) for p in TITLE_PATTERNS))


def _window_label(hours: int) -> str:
    return f"{hours // 24}-day" if hours > 72 and hours % 24 == 0 else f"{hours}-hour"


def freshness_failure_reason(source_updated_at: datetime | None, hours: int = DEFAULT_FRESHNESS_HOURS) -> str:
    if source_updated_at is None:
        return f"Excluded: source does not provide a posting date for the configured {_window_label(hours)} freshness gate"
    return f"Excluded: job is older than the configured {_window_label(hours)} freshness window"


def hard_qualification(
    *, title: str, location: str, country_code: str | None, workplace_type: str,
    compensation: CompensationResult, source_updated_at: datetime | None, observed_at: datetime,
    targets: Iterable[str], min_hourly_rate: float, min_annual_base: float, hybrid_zip: str,
) -> tuple[bool, str, bool, bool]:
    if not title_is_in_scope(title, targets):
        return False, "Excluded: title is outside the configured finance and accounting target roles", False, False
    window = freshness_hours_for(title)
    if not compensation.verified:
        return False, f"Excluded: {compensation.reason}", False, False
    if (compensation.hourly_equivalent or 0) < min_hourly_rate or (compensation.annual_min or 0) < min_annual_base:
        return False, "Excluded: verified compensation is below the configured $100/hour and $208,000 annual minimum", False, False
    if workplace_type not in {"remote", "hybrid"}:
        return False, "Excluded: role is neither fully remote nor hybrid", True, False
    if not is_us_role(location, country_code, workplace_type):
        return False, "Excluded: US work location cannot be verified", True, False
    if workplace_type == "hybrid":
        reviewable, reason = hybrid_location_is_reviewable(location, hybrid_zip)
        if not reviewable:
            return False, f"Excluded: {reason}", True, False
        if not is_fresh(source_updated_at, observed_at, window):
            return False, freshness_failure_reason(source_updated_at, window), True, False
        return True, f"Qualified pending hybrid commute confirmation: {reason}", True, True
    if not is_fresh(source_updated_at, observed_at, window):
        return False, freshness_failure_reason(source_updated_at, window), True, False
    return True, "Qualified: verified pay, US remote location, target title, and freshness requirements met", True, True


def _senior_location_review(location: str, country_code: str | None, workplace_type: str, hybrid_zip: str) -> tuple[bool, str]:
    """Senior finance roles: allow on-site/unspecified roles in the Georgia review area or with a US marker, flagged for confirmation."""
    text = (location or "").lower()
    if any(marker in text for marker in GEORGIA_MARKERS) or (hybrid_zip and hybrid_zip in text):
        return True, "Location is in the Georgia review area; confirm on-site/commute terms"
    us = ((country_code or "").upper() in {"US", "USA"} or any(m in text for m in US_MARKERS)
          or bool(set(re.findall(r"\b[A-Z]{2}\b", location or "")) & US_STATE_CODES))
    if workplace_type in {"unknown", "remote"} and (us or not text.strip()):
        return True, "Work arrangement or US eligibility not fully stated; confirm remote/on-site terms"
    return False, "Excluded: role is on-site outside the Georgia review area"


def is_potential_pay_verification(
    *, title: str, location: str, country_code: str | None, workplace_type: str,
    compensation: CompensationResult, source_updated_at: datetime | None, observed_at: datetime,
    targets: Iterable[str], hybrid_zip: str,
) -> tuple[bool, str, bool, bool]:
    """Potential lane: target-title roles whose only blocker is unverified pay.

    Senior finance titles get a 14-day window, tolerate an undisclosed posting date, and may be
    on-site in the Georgia review area; every relaxed condition is spelled out in the reason.
    """
    if compensation.verified:
        return False, "Compensation is already explicit", False, False
    if not title_is_in_scope(title, targets):
        return False, "Excluded: title is outside the configured finance and accounting target roles", False, False
    senior = is_senior_finance_title(title)
    window = freshness_hours_for(title)
    notes: list[str] = []
    location_verified = True
    if workplace_type in {"remote", "hybrid"} and is_us_role(location, country_code, workplace_type):
        if workplace_type == "hybrid":
            reviewable, reason = hybrid_location_is_reviewable(location, hybrid_zip)
            if not reviewable:
                return False, f"Excluded: {reason}", True, False
            notes.append(reason)
    elif senior:
        ok, reason = _senior_location_review(location, country_code, workplace_type, hybrid_zip)
        if not ok:
            return False, reason, False, False
        notes.append(reason)
        location_verified = False
    elif workplace_type not in {"remote", "hybrid"}:
        return False, "Excluded: role is neither fully remote nor hybrid", False, False
    else:
        return False, "Excluded: US work location cannot be verified", False, False
    fresh = is_fresh(source_updated_at, observed_at, window)
    if not fresh:
        if senior and source_updated_at is None:
            notes.append("Posting date not disclosed; confirm the role is still open")
        else:
            return False, freshness_failure_reason(source_updated_at, window), location_verified, False
    detail = ". ".join(notes) if notes else "Role otherwise meets title, US remote, and freshness gates"
    return True, f"Potential — pay to verify: {compensation.reason}. {detail}", location_verified, fresh
