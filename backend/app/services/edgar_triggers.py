"""Market-wide SEC EDGAR trigger scan.

Finds small-to-mid-size public companies whose filings show a need for senior finance help
(restatement, auditor change, CFO departure, late filing, de-SPAC, new registration) and turns
them into Account Radar leads. Auditors named in Item 4.01 filings become referral-partner
accounts. Everything here is read-only public data; nothing is sent to anyone.

Size scope is a filer-status proxy, NOT a revenue or market-cap cutoff: accelerated,
non-accelerated and smaller-reporting filers (and registrants with unstated status) remain
eligible; large accelerated filers are excluded. Existing own-CIK, fund/trust and pre-merger
blank-check exclusions still apply. This is trigger discovery, not verified financial sizing.
"""
from __future__ import annotations

import html
import json
import re
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Account, AccountSignal, AuditEvent, utcnow

EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
PAGE_SIZE = 100
REQUEST_PAUSE = 0.13  # stay well under SEC's 10 requests/second fair-access limit
RETRY_STATUSES = {408, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
MAX_RETRY_AFTER = 10.0
MAX_SCAN_SECONDS = 1800.0  # asynchronous worker budget, including pacing and retry backoff
MAX_SCAN_REQUESTS = 5000  # includes failed requests, redirects and retries
MAX_SEARCH_REQUESTS = 2000  # shared safety ceiling, not a tiny per-query truncation
WINDOW_DAYS = 7
EFTS_MAX_RESULT_WINDOW = 10000  # Elasticsearch from + size must not exceed this window
MAX_PAGINATION_PASSES = 3  # relevance ties can move rows across page boundaries
FILER_SCOPE = ("Small-to-mid-size filer-status proxy: accelerated, non-accelerated, smaller "
               "reporting and unstated-status registrants; excludes large accelerated filers. "
               "No numerical revenue or market-cap cutoff; own CIKs, funds/trusts and "
               "pre-merger blank-check companies remain excluded.")


@dataclass(frozen=True)
class Trigger:
    key: str
    label: str
    forms: str
    queries: tuple[str, ...]
    weight: int
    service_fit: int
    item: str | None = None
    days: int = 45
    max_pages: int = 5
    context_only: bool = False
    pitch: str = ""


TRIGGERS: tuple[Trigger, ...] = (
    Trigger("non_reliance", "Non-reliance on prior financial statements (8-K Item 4.02)", "8-K", ('"Item 4.02"',), 25, 40, item="4.02",
            pitch="They have just told the market prior financials cannot be relied upon. They need a restatement plan, a 10-K/A or 10-Q/A, auditor coordination, and credible controls remediation, usually on a deadline."),
    Trigger("auditor_change", "Auditor change (8-K Item 4.01)", "8-K", ('"Item 4.01"',), 18, 38, item="4.01",
            pitch="A new audit firm means re-performed opening balances, fresh PBC requests, and heightened scrutiny of past accounting. Companies often need senior help to get the first audit with the new firm across the line."),
    Trigger("cfo_departure", "CFO departure (8-K Item 5.02)", "8-K",
            ('"Chief Financial Officer" resigned', '"Chief Financial Officer" resignation', '"Chief Financial Officer" terminated', '"Chief Financial Officer" "step down"'),
            20, 35, item="5.02",
            pitch="The finance seat is empty or about to be. The next 10-Q/10-K, SOX certifications and audit still have to happen; an interim or fractional CFO bridges the gap."),
    Trigger("interim_cfo", "Interim CFO appointed (8-K Item 5.02)", "8-K", ('"interim Chief Financial Officer"', '"interim CFO"'), 14, 32, item="5.02",
            pitch="An interim arrangement (often the CEO or controller doubling up) signals a search in progress or a stretched team."),
    Trigger("late_filing", "Late filing notice (NT 10-K / NT 10-Q)", "NT 10-K,NT 10-Q", ('"unreasonable effort or expense"',), 20, 38, days=60,
            pitch="They could not complete a periodic report on time. Missing the extension date risks delinquency, loss of S-3 eligibility, and exchange or OTC tier problems."),
    Trigger("despac", "De-SPAC / shell-status change (8-K Item 5.06)", "8-K", ('"Item 5.06"',), 15, 30, item="5.06", days=60,
            pitch="A newly public operating company inherits SEC reporting, SOX and audit obligations immediately, often before the finance team is built for it."),
    Trigger("new_registration", "New registration (S-1 / Form 10 / Reg A)", "S-1,10-12B,10-12G,1-A", ("",), 10, 28, days=30, max_pages=3,
            pitch="Going public requires audited financials, MD&A, a reporting calendar and a public-company finance function."),
    Trigger("going_concern", "Going-concern doubt in a recent 10-K/10-Q", "10-K,10-Q", ('"substantial doubt" "going concern"',), 8, 0, days=120, max_pages=25, context_only=True),
    Trigger("material_weakness", "Material weakness disclosed in a recent 10-K/10-Q", "10-K,10-Q", ('"material weakness"',), 6, 0, days=120, max_pages=25, context_only=True),
)
TRIGGER_BY_KEY = {t.key: t for t in TRIGGERS}

BLANK_CHECK_SIC = "6770"
FUND_SIC_PREFIXES = ("6722", "6726", "6189", "6221", "6798", "6792", "6795", "6799")
FUND_NAME_RE = re.compile(r"\b(fund|trust|etf|shares assets|securities fund)\b", re.I)
NON_OPERATING_ENTITY_TYPES = {"investment", "fund"}
LARGE_FIRM_RE = re.compile(r"(?i)ernst|pricewaterhouse|kpmg|deloitte|\bbdo\b|grant thornton|\brsm\b|forvis|baker tilly|crowe|cbiz|marcum|moss adams")
AUDITOR_RE = re.compile(
    r"([A-Z][A-Za-z0-9&'.\-]*(?:[ ,]+(?:&|and|[A-Z][A-Za-z0-9&'.\-]*)){0,6},?\s+(?:LLP|L\.L\.P\.|LLC|L\.L\.C\.|P\.C\.|PLLC|P\.L\.L\.C\.|CPAs?|Ltd\.?|Limited|CPA,? P\.C\.))"
)
AUDITOR_NOISE = {"the company", "the registrant", "inc", "corp", "corporation", "holdings", "board", "committee"}


@dataclass
class Hit:
    trigger: Trigger
    cik: str
    name: str
    adsh: str
    form: str
    file_date: date
    items: str
    doc: str
    sics: list[str]
    states: list[str]

    @property
    def url(self) -> str:
        base = f"https://www.sec.gov/Archives/edgar/data/{int(self.cik)}/{self.adsh.replace('-', '')}"
        return f"{base}/{self.doc}" if self.doc else base + "/"


@dataclass
class Candidate:
    cik: str
    name: str
    hits: list[Hit] = field(default_factory=list)
    context: list[Hit] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)


class ScanBudgetExceeded(RuntimeError):
    """A bounded scan stopped before complete coverage, not an empty successful search."""


class _DeadlineStream(httpx.SyncByteStream):
    """Check between response chunks so a slowly trickling body cannot run indefinitely."""

    def __init__(self, stream: httpx.SyncByteStream, deadline: float):
        self.stream = stream
        self.deadline = deadline

    def __iter__(self):
        for chunk in self.stream:
            if time.monotonic() >= self.deadline:
                raise ScanBudgetExceeded(f"SEC time budget exhausted ({MAX_SCAN_SECONDS:g} seconds)")
            yield chunk

    def close(self) -> None:
        self.stream.close()


class EdgarClient:
    def __init__(self, settings: Settings):
        if not settings.sec_ready:
            raise RuntimeError("SEC access is not configured. Set SEC_USER_AGENT and SEC_WATCH_ENABLED=true in the local .env, then restart the stack.")
        self.requests = 0
        self.deadline = time.monotonic() + MAX_SCAN_SECONDS
        self._request_limit: int | None = None
        self.client = httpx.Client(timeout=20, follow_redirects=True, max_redirects=3,
                                   event_hooks={"request": [self._before_request], "response": [self._bound_response]},
                                   headers={"User-Agent": settings.sec_user_agent.strip(), "Accept-Encoding": "gzip, deflate"})

    def _before_request(self, request: httpx.Request) -> None:
        # Hooks run for redirects too, so neither request counts nor fair-access pacing lie.
        if self._request_limit is not None and self.requests >= self._request_limit:
            raise ScanBudgetExceeded(f"SEC search/query request budget exhausted ({self._request_limit} requests)")
        self._pause(REQUEST_PAUSE)
        self.check_budget()
        self.requests += 1

    def _bound_response(self, response: httpx.Response) -> None:
        if time.monotonic() >= self.deadline:
            raise ScanBudgetExceeded(f"SEC time budget exhausted ({MAX_SCAN_SECONDS:g} seconds)")
        response.stream = _DeadlineStream(response.stream, self.deadline)

    def check_budget(self) -> float:
        remaining = self.deadline - time.monotonic()
        if self.requests >= MAX_SCAN_REQUESTS:
            raise ScanBudgetExceeded(f"SEC request budget exhausted ({MAX_SCAN_REQUESTS} requests)")
        if remaining <= 0:
            raise ScanBudgetExceeded(f"SEC time budget exhausted ({MAX_SCAN_SECONDS:g} seconds)")
        return remaining

    def _pause(self, seconds: float) -> None:
        if seconds >= self.check_budget():
            raise ScanBudgetExceeded("SEC time budget insufficient for the next request/backoff")
        time.sleep(seconds)

    @staticmethod
    def _retry_delay(response: httpx.Response | None, attempt: int) -> float:
        delay = float(2 ** attempt)
        if response is not None:
            value = response.headers.get("Retry-After", "")
            try:
                retry_after = float(value)
            except ValueError:
                try:
                    retry_after = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
                except (TypeError, ValueError, OverflowError):
                    retry_after = 0.0
            # Also clamp infinity and negative/stale dates. Backoff is never shortened.
            delay = max(delay, min(MAX_RETRY_AFTER, max(0.0, retry_after)))
        return min(MAX_RETRY_AFTER, delay)

    def get(self, url: str, params: dict[str, Any] | None = None, *, request_limit: int | None = None) -> httpx.Response:
        self._request_limit = request_limit
        try:
            for attempt in range(MAX_ATTEMPTS):
                if request_limit is not None and self.requests >= request_limit:
                    raise ScanBudgetExceeded(f"SEC search/query request budget exhausted ({request_limit} requests)")
                remaining = self.check_budget()
                try:
                    # Bound timeout components; deadline checks between chunks also stop
                    # trickling bodies. One in-flight read can overrun the deadline by <=20s.
                    with self.client.stream("GET", url, params=params, timeout=min(20.0, remaining / 4)) as response:
                        if response.status_code in RETRY_STATUSES and attempt < MAX_ATTEMPTS - 1:
                            delay = self._retry_delay(response, attempt)
                        else:
                            response.raise_for_status()
                            response.read()
                            if time.monotonic() >= self.deadline:
                                raise ScanBudgetExceeded(f"SEC time budget exhausted ({MAX_SCAN_SECONDS:g} seconds)")
                            return response  # buffered content remains usable after stream closes
                except httpx.TransportError:
                    if attempt == MAX_ATTEMPTS - 1:
                        raise
                    delay = self._retry_delay(None, attempt)
                self._pause(delay)
            raise RuntimeError("SEC retry loop exhausted")  # defensive; final attempts return or raise
        finally:
            self._request_limit = None

    def close(self) -> None:
        self.client.close()


def _clean_name(display: str) -> str:
    name = re.sub(r"\s*\(CIK \d+\)\s*$", "", display).strip()
    name = re.sub(r"\s*\([A-Z0-9.\-, ]+\)\s*$", "", name).strip()
    return name


class SearchResults(list[Hit]):
    """List-compatible result: fetched hits survive failures, with explicit coverage."""

    def __init__(self) -> None:
        super().__init__()
        self.errors: list[str] = []
        self.scope: dict[str, Any] = {}


def _more_hits(payload: dict[str, Any], rows: list[Any], offset: int) -> bool:
    section = payload.get("hits") or {}
    total = section.get("total")
    if payload.get("timed_out"):
        raise ValueError("SEC search timed_out; returned rows do not prove complete coverage")
    if (payload.get("_shards") or {}).get("failed", 0):
        raise ValueError("SEC search shard failures; returned rows do not prove complete coverage")
    if isinstance(total, dict):
        relation = total.get("relation", "eq")
        total = total.get("value")
        if relation != "eq":
            if not rows:
                raise ValueError("SEC search empty page with an inexact hit total; coverage incomplete")
            return True
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise ValueError("SEC search missing/invalid hit total; coverage incomplete")
    if not rows and total > offset:
        raise ValueError(f"SEC search empty page before hit total ({offset} of {total}); coverage incomplete")
    return total > offset + len(rows)


def search_trigger(edgar: EdgarClient, trigger: Trigger, today: date) -> SearchResults:
    start = today - timedelta(days=trigger.days)
    result = SearchResults()
    hits: dict[str, Hit] = {}
    # max_pages is retained on Trigger for caller compatibility; it is NOT a coverage cap.
    result.scope = {"start_date": start.isoformat(), "end_date": today.isoformat(),
                    "queries": len(trigger.queries), "window_days": WINDOW_DAYS,
                    "query_request_budget": None, "search_request_budget": MAX_SEARCH_REQUESTS,
                    "sort": "file_date desc, _id desc (SEC sort=desc)",
                    "max_search_offset": EFTS_MAX_RESULT_WINDOW - PAGE_SIZE,
                    "windows_attempted": 0, "windows_completed": 0, "windows_split": 0,
                    "failed_windows": 0, "truncated_windows": 0, "queries_completed": 0,
                    "pagination_recovery_passes": 0, "max_pagination_passes": MAX_PAGINATION_PASSES,
                    "query_coverage": [], "partial": False}
    for query in trigger.queries:
        result.scope["query_coverage"].append({"query": query, "complete": False,
                                                "days_total": trigger.days + 1, "days_completed": 0,
                                                "completed_ranges": [], "sec_requests": 0})
    stop = False
    for query_index, query in enumerate(trigger.queries):
        query_scope = result.scope["query_coverage"][query_index]
        query_errors_started = len(result.errors)
        windows: deque[tuple[date, date]] = deque()
        end = today
        while end >= start:
            begin = max(start, end - timedelta(days=WINDOW_DAYS - 1))
            windows.append((begin, end))
            end = begin - timedelta(days=1)
        query_started = edgar.requests
        while windows:
            begin, end = windows.popleft()
            label = f"{trigger.key} query {query or '(all filings)'} [{begin}..{end}]"
            result.scope["windows_attempted"] += 1
            split = False
            offset = 0
            seen_rows: set[str] = set()
            first_total: Any = None
            pagination_pass = 1
            while True:
                try:
                    if edgar.requests >= MAX_SEARCH_REQUESTS:
                        raise ScanBudgetExceeded(f"SEC search request budget exhausted ({MAX_SEARCH_REQUESTS})")
                    if offset + PAGE_SIZE > EFTS_MAX_RESULT_WINDOW:
                        result.scope["truncated_windows"] += 1
                        result.errors.append(f"{label}: EFTS maximum result window ({EFTS_MAX_RESULT_WINDOW}) reached; retained fetched filings, coverage incomplete")
                        break
                    params: dict[str, Any] = {"forms": trigger.forms, "dateRange": "custom", "startdt": begin.isoformat(),
                                              "enddt": end.isoformat(), "from": offset, "size": PAGE_SIZE,
                                              "sort": "desc"}  # SEC adds _id as a stable tie-breaker
                    if query:
                        params["q"] = query
                    payload = edgar.get(EFTS_URL, params, request_limit=MAX_SEARCH_REQUESTS).json()
                    if not isinstance(payload, dict) or not isinstance(payload.get("hits"), dict):
                        raise ValueError("SEC search returned an invalid hits payload")
                    rows = payload["hits"].get("hits", [])
                    if not isinstance(rows, list):
                        raise ValueError("SEC search returned invalid filing rows")
                    row_keys = {str(row.get("_id")) if isinstance(row, dict) and row.get("_id")
                                else json.dumps(row, sort_keys=True) for row in rows}
                    for row in rows:
                        try:
                            src = row.get("_source") or {}
                            ciks = src.get("ciks") or []
                            if not ciks or (trigger.item and trigger.item not in (src.get("items") or [])):
                                continue
                            adsh = str(src.get("adsh") or str(row.get("_id", "")).split(":")[0])
                            doc = str(row.get("_id", "")).split(":", 1)[1] if ":" in str(row.get("_id", "")) else ""
                            cik = str(int(str(ciks[0]))).zfill(10)
                            if not adsh:
                                raise ValueError("missing accession")
                            key = f"{adsh}:{cik}"
                            if key in hits:
                                continue
                            file_date = date.fromisoformat(str(src.get("file_date")))
                            names = src.get("display_names") or [""]
                            hits[key] = Hit(trigger, cik, _clean_name(str(names[0])), adsh,
                                            str(src.get("form") or src.get("file_type") or ""), file_date,
                                            ",".join(src.get("items") or []), doc,
                                            [str(s) for s in (src.get("sics") or [])], [str(s) for s in (src.get("biz_states") or [])])
                        except (AttributeError, TypeError, ValueError) as exc:
                            result.errors.append(f"{label}: invalid filing skipped: {exc}")
                    more = _more_hits(payload, rows, offset)
                    total = payload["hits"].get("total")
                    if first_total is not None and total != first_total:
                        raise ValueError("SEC search hit total changed during pagination; coverage incomplete")
                    seen_rows.update(row_keys)
                    first_total = total
                    if not more:
                        expected = total.get("value") if isinstance(total, dict) else total
                        if len(seen_rows) != expected:
                            # Relevance-ranked ties may move a row between requests. Do
                            # not call overlap itself a failure if the missing unique rows
                            # can be recovered and reconciled to SEC's unchanged exact total.
                            if begin == end and len(seen_rows) < expected and pagination_pass < MAX_PAGINATION_PASSES:
                                pagination_pass += 1
                                result.scope["pagination_recovery_passes"] += 1
                                offset = 0
                                continue
                            raise ValueError(f"SEC search repeated/non-advancing rows: {len(seen_rows)} unique of {expected} reported after {pagination_pass} pagination passes; coverage incomplete")
                        result.scope["windows_completed"] += 1
                        query_scope["days_completed"] += (end - begin).days + 1
                        query_scope["completed_ranges"].append({"start_date": begin.isoformat(), "end_date": end.isoformat()})
                        break
                    if begin < end:
                        split = True
                        break
                    offset += len(rows)  # advance through actual returned rows, never skip short pages
                except ScanBudgetExceeded as exc:
                    result.scope["truncated_windows"] += len(windows) + 1
                    result.errors.append(f"{label}: {exc}; date coverage incomplete ({len(windows) + 1} windows pending)")
                    windows.clear()
                    stop = True
                    break
                except Exception as exc:
                    splittable = isinstance(exc, (httpx.TransportError, ValueError)) or (
                        isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in RETRY_STATUSES)
                    if begin < end and splittable:
                        split = True
                    else:
                        result.scope["failed_windows"] += 1
                        result.errors.append(f"{label}: {type(exc).__name__}: {exc}")
                    break
            if split:
                midpoint = begin + (end - begin) // 2
                # Non-overlapping children, newest first. Parent hits are deliberately retained.
                windows.appendleft((begin, midpoint))
                windows.appendleft((midpoint + timedelta(days=1), end))
                result.scope["windows_split"] += 1
            if stop:
                break
        query_scope["sec_requests"] = edgar.requests - query_started
        query_scope["complete"] = (query_scope["days_completed"] == query_scope["days_total"]
                                    and len(result.errors) == query_errors_started)
        result.scope["queries_completed"] += int(query_scope["complete"])
        if stop:
            result.errors.append(f"{trigger.key}: remaining query/date coverage omitted due to scan budget")
            break
    result.extend(hits.values())
    result.scope["partial"] = bool(result.errors) or result.scope["queries_completed"] != len(trigger.queries)
    return result


def _company_info(edgar: EdgarClient, cik: str) -> dict[str, Any]:
    data = edgar.get(SUBMISSIONS_URL.format(cik=cik)).json()
    recent = (data.get("filings") or {}).get("recent") or {}
    links: dict[str, str] = {}
    forms = recent.get("form") or []
    for index, form in enumerate(forms):
        wanted = {"DEF 14A": "proxy", "10-K": "annual_report", "10-Q": "quarterly_report"}.get(str(form))
        if wanted and wanted not in links:
            accession = str((recent.get("accessionNumber") or [""])[index])
            doc = str((recent.get("primaryDocument") or [""])[index] or "")
            links[wanted] = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{doc}"
        if len(links) == 3:
            break
    business = (data.get("addresses") or {}).get("business") or {}
    return {
        "name": data.get("name") or "",
        "tickers": data.get("tickers") or [],
        "exchanges": [e for e in (data.get("exchanges") or []) if e],
        "category": html.unescape(str(data.get("category") or "")).replace("<br>", "; ").strip("; "),
        "sic": str(data.get("sic") or ""),
        "sic_description": data.get("sicDescription") or "",
        "entity_type": data.get("entityType") or "",
        "city": business.get("city") or "",
        "state": business.get("stateOrCountry") or "",
        "phone": data.get("phone") or "",
        "website": data.get("website") or "",
        "links": links,
        "edgar_url": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=&dateb=&owner=include&count=40",
    }


def _excluded(info: dict[str, Any], hits: list[Hit], exclude_ciks: set[str], cik: str) -> str | None:
    if cik.lstrip("0") in exclude_ciks:
        return "excluded by TRIGGER_EXCLUDE_CIKS"
    category = info.get("category", "").lower()
    if "large accelerated filer" in category:
        return "large accelerated filer"
    # entityType "other" is common for companies that are registering but not yet reporting, so it is kept.
    if info.get("entity_type") in NON_OPERATING_ENTITY_TYPES:
        return f"entity type {info['entity_type']}"
    sic = info.get("sic", "")
    if sic.startswith(FUND_SIC_PREFIXES) or FUND_NAME_RE.search(info.get("name", "")):
        return "fund / trust"
    if sic == BLANK_CHECK_SIC and not any(h.trigger.key == "despac" for h in hits):
        return "pre-merger blank-check company"
    return None


def _recency_factor(file_date: date, today: date) -> float:
    age = (today - file_date).days
    return 1.0 if age <= 14 else 0.8 if age <= 30 else 0.6


def score_candidate(candidate: Candidate, today: date) -> dict[str, int]:
    best: dict[str, Hit] = {}
    for hit in candidate.hits + candidate.context:
        current = best.get(hit.trigger.key)
        if current is None or hit.file_date > current.file_date:
            best[hit.trigger.key] = hit
    raw = sum(h.trigger.weight * _recency_factor(h.file_date, today) for h in best.values())
    trigger_score = min(25, round(raw * 0.6))
    service_fit = max((h.trigger.service_fit for h in candidate.hits), default=20)
    info = candidate.info
    category = info.get("category", "").lower()
    exchanges = " ".join(info.get("exchanges", [])).upper()
    if "OTC" in exchanges or not exchanges:
        practical = 12
    elif "non-accelerated" in category or "smaller reporting" in category:
        practical = 10
    else:
        practical = 5
    if info.get("state") == "GA":
        practical += 3
    reachability = 12 if info.get("links", {}).get("proxy") else 8
    return {"trigger": trigger_score, "service_fit": service_fit, "practical": min(15, practical), "reachability": reachability}


def _target_service(candidate: Candidate) -> str:
    keys = {h.trigger.key for h in candidate.hits}
    if keys & {"non_reliance", "auditor_change", "late_filing"}:
        return "Restatement / SEC-reporting cleanup; interim or fractional CFO"
    if keys & {"cfo_departure", "interim_cfo"}:
        return "Interim or fractional CFO (finance seat vacant or covered on an interim basis)"
    if keys & {"despac", "new_registration"}:
        return "Public-company readiness: SEC reporting, SOX, audit, fractional CFO"
    return "Senior finance support"


def _find_account(db: Session, cik: str, name: str) -> Account | None:
    account = db.scalar(select(Account).where(Account.cik == cik))
    if account is None:
        account = db.scalar(select(Account).where(func.lower(Account.name) == name.lower()))
    return account


def _unique_name(db: Session, name: str, cik: str) -> str:
    clash = db.scalar(select(Account).where(func.lower(Account.name) == name.lower()))
    return name if clash is None or clash.cik in ("", cik) else f"{name} (CIK {int(cik)})"


def _add_signal(db: Session, account: Account, hit: Hit, today: date) -> bool:
    source_key = f"{hit.adsh}:{hit.trigger.key}"
    if db.scalar(select(AccountSignal).where(AccountSignal.account_id == account.id, AccountSignal.source_key == source_key)):
        return False
    db.add(AccountSignal(
        account_id=account.id, source_type="sec_trigger", source_key=source_key, category=hit.trigger.key,
        title=hit.trigger.label,
        summary=(f"{hit.form} filed {hit.file_date.isoformat()}" + (f" (items {hit.items})" if hit.items else "")
                 + f". {hit.trigger.pitch} Matched by EDGAR full-text search; read the filing before relying on it."),
        source_url=hit.url,
        signal_date=datetime.combine(hit.file_date, datetime.min.time(), tzinfo=timezone.utc),
        weight=round(hit.trigger.weight * _recency_factor(hit.file_date, today)),
        raw_payload={"form": hit.form, "items": hit.items, "accession": hit.adsh, "cik": hit.cik, "trigger": hit.trigger.key},
    ))
    return True


def _extract_auditors(edgar: EdgarClient, hit: Hit, client_name: str) -> list[tuple[str, str]]:
    # The caller records failed optional lookups as partial without losing the company lead.
    text = edgar.get(hit.url).text
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text)
    client_tokens = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", client_name)}
    client_flat = re.sub(r"[^a-z]", "", client_name.lower())
    found: dict[str, str] = {}
    for sentence in re.split(r"(?<=[.;])\s+", text):
        lowered = sentence.lower()
        if not any(k in lowered for k in ("dismiss", "engag", "appoint", "resign", "declin", "independent registered")):
            continue
        for match in AUDITOR_RE.finditer(sentence):
            firm = re.sub(r"^(?:The|the|and|of|by|with|that|as)\s+", "", match.group(1)).strip(" ,")
            words = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", firm)}
            firm_core = re.sub(r"[^a-z]", "", re.sub(r"(?i)\b(LLP|LLC|PLLC|P\.?C\.?|Ltd\.?|Limited|CPAs?)(?=\W|$)", "", firm).lower())
            if len(firm) < 5 or firm.lower() in AUDITOR_NOISE or (words and words <= client_tokens) or (firm_core and firm_core in client_flat):
                continue
            role = "outgoing" if any(k in lowered for k in ("dismiss", "resign", "declin")) else "incoming"
            found.setdefault(firm, role)
        if len(found) >= 3:
            break
    return list(found.items())


def _upsert_partner(db: Session, firm: str, role: str, hit: Hit, client: str) -> bool:
    account = db.scalar(select(Account).where(func.lower(Account.name) == firm.lower()))
    if account is None:
        account = Account(
            name=firm[:255], ownership="referral_partner", industry="Public-company audit firm",
            target_service="Referral partner: their audit clients need restatement, close and SEC-reporting cleanup that auditor independence rules bar the firm from doing itself",
            outreach_stage="research", service_fit_score=30, trigger_score=10, reachability_score=14,
            practical_fit_score=5 if LARGE_FIRM_RE.search(firm) else 13,
            next_action="Find the engagement partner or managing partner; offer to be a vetted referral for clients needing remediation help.",
        )
        db.add(account)
        db.flush()
    source_key = f"{hit.adsh}:auditor:{role}"
    if db.scalar(select(AccountSignal).where(AccountSignal.account_id == account.id, AccountSignal.source_key == source_key)):
        return False
    verb = "engaged by" if role == "incoming" else "departing auditor of"
    db.add(AccountSignal(
        account_id=account.id, source_type="sec_trigger", source_key=source_key, category="auditor_client_change",
        title=f"{firm} {verb} {client}",
        summary=f"Named in {client}'s Item 4.01 8-K filed {hit.file_date.isoformat()} (role inferred from the filing text: {role}; confirm by reading it).",
        source_url=hit.url, signal_date=datetime.combine(hit.file_date, datetime.min.time(), tzinfo=timezone.utc), weight=8,
        raw_payload={"client": client, "client_cik": hit.cik, "role": role, "accession": hit.adsh},
    ))
    account.trigger_score = min(25, account.trigger_score + 3)
    return True


def _save_candidate(db: Session, candidate: Candidate, today: date) -> tuple[Account, bool, int]:
    """Additive upsert only: never reset existing contacts, stages, notes or signals."""
    info = candidate.info
    name = info.get("name") or candidate.name
    scores = score_candidate(candidate, today)
    account = _find_account(db, candidate.cik, name)
    is_new = account is None
    if account is None:
        links = info.get("links") or {}
        link_lines = [f"{label}: {url}" for label, url in (("Latest proxy (CEO, audit chair)", links.get("proxy")),
                                                        ("Latest 10-K", links.get("annual_report")),
                                                        ("Latest 10-Q", links.get("quarterly_report")),
                                                        ("EDGAR filings", info.get("edgar_url"))) if url]
        account = Account(
            name=_unique_name(db, name, candidate.cik)[:255], cik=candidate.cik,
            ticker=(info.get("tickers") or [""])[0][:32], website_url=info.get("website", "")[:1000],
            industry=info.get("sic_description", "")[:255], ownership="public",
            headquarters=", ".join(x for x in (info.get("city"), info.get("state")) if x)[:255],
            target_service=_target_service(candidate), outreach_stage="research",
            service_fit_score=scores["service_fit"], trigger_score=scores["trigger"],
            reachability_score=scores["reachability"], practical_fit_score=scores["practical"],
            next_action="Read the trigger filing; identify the CEO and audit committee chair from the latest proxy; decide whether to call.",
            notes=("Found by SEC trigger scan. Filer status: " + (info.get("category") or "not stated")
                   + "; listing: " + (", ".join(info.get("exchanges") or []) or "none listed")
                   + (f"; phone on file: {info['phone']}" if info.get("phone") else "") + ".\n" + "\n".join(link_lines)),
        )
        db.add(account)
        db.flush()
    else:
        account.cik = account.cik or candidate.cik
        account.trigger_score = max(account.trigger_score, scores["trigger"])
        if not account.service_fit_score:
            account.service_fit_score = scores["service_fit"]
        if not account.practical_fit_score:
            account.practical_fit_score = scores["practical"]
        if not account.reachability_score:
            account.reachability_score = scores["reachability"]
    signals = sum(int(_add_signal(db, account, hit, today)) for hit in candidate.hits + candidate.context)
    return account, is_new, signals


def run_trigger_scan(db: Session, settings: Settings, today: date | None = None,
                     max_companies: int | None = None,
                     progress_callback: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    today = today or datetime.now(timezone.utc).date()
    exclude = {c.strip().lstrip("0") for c in settings.trigger_exclude_ciks.split(",") if c.strip()}
    started = time.monotonic()
    edgar: EdgarClient | None = None
    candidates: dict[str, Candidate] = {}
    context: dict[str, list[Hit]] = {}
    trigger_counts: dict[str, int] = {}
    coverage: dict[str, Any] = {}
    errors: list[str] = []
    created = updated = signals = partners = enriched = completed_searches = 0
    processed = enrichment_attempted = 0
    trigger_index = 0
    skipped: dict[str, int] = {}
    leads: list[dict[str, Any]] = []
    if max_companies is not None:
        max_companies = max(0, max_companies)
    selected = 0

    def progress(phase: str, trigger: str | None = None) -> None:
        if progress_callback is not None:
            try:
                progress_callback({"phase": phase, "trigger": trigger, "trigger_index": trigger_index,
                                   "triggers_total": len(TRIGGERS), "scanned_filings": sum(trigger_counts.values()),
                                   "candidates_total": len(candidates), "candidates_processed": processed,
                                   "selected": selected, "enriched": enriched,
                                   "sec_requests": edgar.requests if edgar else 0})
            except Exception:
                # UI/status plumbing must not discard committed leads or stop SEC coverage.
                pass

    try:
        edgar = EdgarClient(settings)
        for trigger_index, trigger in enumerate(TRIGGERS, start=1):
            try:
                hits = search_trigger(edgar, trigger, today)
            except Exception as exc:
                errors.append(f"{trigger.key}: search failed: {type(exc).__name__}: {exc}")
                trigger_counts[trigger.key] = 0
                coverage[trigger.key] = {"partial": True, "error": str(exc)}
                progress("searching", trigger.key)
                continue
            errors.extend(getattr(hits, "errors", []))
            coverage[trigger.key] = getattr(hits, "scope", {})
            if coverage[trigger.key].get("partial") and not getattr(hits, "errors", []):
                errors.append(f"{trigger.key}: search reported incomplete configured-query coverage")
            completed_searches += coverage[trigger.key].get("windows_completed", int(not getattr(hits, "errors", [])))
            trigger_counts[trigger.key] = len(hits)
            for hit in hits:
                if trigger.context_only:
                    context.setdefault(hit.cik, []).append(hit)
                else:
                    candidates.setdefault(hit.cik, Candidate(hit.cik, hit.name)).hits.append(hit)
            progress("searching", trigger.key)
        for cik, hits in context.items():
            if cik in candidates:
                candidates[cik].context.extend(hits)

        # Ranking remains useful if a genuine safety limit is reached. Default selects ALL.
        ordered = sorted(candidates.values(), key=lambda c: score_candidate(c, today)["trigger"], reverse=True)
        if max_companies is not None:
            ordered = ordered[:max_companies]
        selected = len(ordered)
        candidate_truncated = selected < len(candidates)
        if candidate_truncated:
            errors.append(f"Candidate budget truncated enrichment: selected {selected} of {len(candidates)} companies (limit {max_companies})")
        progress("enriching")
        for index, candidate in enumerate(ordered):
            attempted = False
            try:
                try:
                    if hasattr(edgar, "check_budget"):
                        edgar.check_budget()
                    attempted = True
                    enrichment_attempted += 1
                    candidate.info = _company_info(edgar, candidate.cik)
                    enriched += 1  # successful lookups only, not failures or unattempted work
                except ScanBudgetExceeded as exc:
                    pending = len(ordered) - index
                    skipped["scan budget exhausted"] = pending
                    errors.append(f"Company/date coverage truncated: {exc}; {pending} selected companies not enriched")
                    break
                except Exception as exc:
                    skipped["company lookup failed"] = skipped.get("company lookup failed", 0) + 1
                    errors.append(f"Company lookup failed for CIK {candidate.cik}: {type(exc).__name__}: {exc}")
                    continue
                reason = _excluded(candidate.info, candidate.hits, exclude, candidate.cik)
                if reason:
                    skipped[reason] = skipped.get(reason, 0) + 1
                    continue
                try:
                    with db.begin_nested():
                        account, is_new, added = _save_candidate(db, candidate, today)
                    db.commit()
                except Exception as exc:
                    db.rollback()
                    skipped["account persistence failed"] = skipped.get("account persistence failed", 0) + 1
                    errors.append(f"Account lookup/save failed for CIK {candidate.cik}: {type(exc).__name__}: {exc}")
                    continue
                created += int(is_new)
                updated += int(not is_new)
                signals += added
                # Commit core account/signals BEFORE optional filing text and partner lookups.
                leads.append({"name": account.name, "score": account.service_fit_score + account.trigger_score + account.reachability_score + account.practical_fit_score,
                              "triggers": sorted({h.trigger.key for h in candidate.hits + candidate.context})})
                for hit in candidate.hits:
                    if hit.trigger.key == "auditor_change":
                        try:
                            firms = _extract_auditors(edgar, hit, account.name)
                        except Exception as exc:
                            errors.append(f"Auditor lookup failed for CIK {candidate.cik}, accession {hit.adsh}: {type(exc).__name__}: {exc}")
                            continue
                        for firm, role in firms:
                            try:
                                with db.begin_nested():
                                    added_partner = int(_upsert_partner(db, firm, role, hit, account.name))
                                db.commit()
                                partners += added_partner
                            except Exception as exc:
                                db.rollback()
                                errors.append(f"Partner lookup/save failed for {firm}: {type(exc).__name__}: {exc}")
            finally:
                processed += int(attempted)
                progress("enriching")
    except Exception as exc:
        # Initialization or an unexpected orchestration failure must still produce an audit.
        db.rollback()
        errors.append(f"Scan failed: {type(exc).__name__}: {exc}")
    finally:
        if edgar is not None:
            try:
                edgar.close()
            except Exception as exc:
                errors.append(f"SEC client close failed: {type(exc).__name__}: {exc}")
    usable = bool(completed_searches or sum(trigger_counts.values()) or leads)
    status = ("partial" if usable else "error") if errors else "success"
    result = {
        "at": utcnow().isoformat(), "status": status, "errors": errors,
        "scanned_filings": sum(trigger_counts.values()), "trigger_counts": trigger_counts,
        "candidates": len(candidates), "selected": selected, "enriched": enriched, "created": created, "updated": updated,
        "candidates_processed": processed, "enrichment_attempted": enrichment_attempted,
        "new_signals": signals, "partner_signals": partners, "skipped": skipped,
        "sec_requests": edgar.requests if edgar else 0, "seconds": round(time.monotonic() - started, 1),
        "scope": {"filer_status": FILER_SCOPE, "exclude_ciks": sorted(exclude), "as_of": today.isoformat(),
                  "lookback_days": {t.key: t.days for t in TRIGGERS}, "coverage": coverage,
                  "candidate_budget": max_companies, "candidate_truncated": selected < len(candidates),
                  "enrichment_complete": enriched == len(candidates),
                  "filing_deduplication": "CIK + accession within each trigger across date windows and queries; filings may match multiple triggers",
                  "request_budget": MAX_SCAN_REQUESTS, "search_request_budget": MAX_SEARCH_REQUESTS,
                  "max_seconds": MAX_SCAN_SECONDS, "max_inflight_read_seconds": 20, "complete": status == "success"},
        "top": sorted(leads, key=lambda x: x["score"], reverse=True)[:15],
    }
    event_type = {"success": "scan_completed", "partial": "scan_partial", "error": "scan_failed"}[status]
    db.add(AuditEvent(entity_type="sec_trigger_scan", entity_id=today.isoformat(), event_type=event_type,
                      created_at=datetime.fromisoformat(result["at"]),
                      detail={k: v for k, v in result.items() if k != "top"}))
    db.commit()
    progress("completed")
    return result


def last_scan(db: Session) -> dict[str, Any] | None:
    """Latest truly successful run, including legacy completed events with no status."""
    events = db.scalars(select(AuditEvent).where(AuditEvent.entity_type == "sec_trigger_scan",
                                                AuditEvent.event_type == "scan_completed")
                       .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()))
    for event in events:
        detail = event.detail or {}
        if detail.get("status", "success") == "success":
            return {"at": event.created_at, **detail, "status": "success"}
    return None


def last_attempt(db: Session) -> dict[str, Any] | None:
    """Latest scan outcome; failed/partial attempts never replace last_scan's success."""
    event = db.scalar(select(AuditEvent).where(AuditEvent.entity_type == "sec_trigger_scan",
                                               AuditEvent.event_type.in_(("scan_completed", "scan_partial", "scan_failed")))
                      .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()))
    if event is None:
        return None
    detail = event.detail or {}
    default_status = {"scan_completed": "success", "scan_partial": "partial", "scan_failed": "error"}[event.event_type]
    return {"at": event.created_at, **detail, "status": detail.get("status", default_status)}
