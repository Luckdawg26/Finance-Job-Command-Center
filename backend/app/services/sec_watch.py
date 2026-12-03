from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Account, AccountSignal, utcnow

SEC_TICKER_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"


def _headers(settings: Settings) -> dict[str, str]:
    if not settings.sec_ready:
        raise RuntimeError("SEC Watch is not configured. Set SEC_USER_AGENT and SEC_WATCH_ENABLED=true in the local .env, then restart the stack.")
    return {"User-Agent": settings.sec_user_agent.strip(), "Accept-Encoding": "gzip, deflate"}


def _to_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc)
    except ValueError:
        return None


def _resolve_cik(account: Account, settings: Settings) -> str:
    if account.cik.strip():
        return account.cik.strip().zfill(10)
    if not account.ticker.strip():
        raise ValueError("Add a public-company ticker or CIK to monitor SEC filings for this account.")
    with httpx.Client(timeout=30, follow_redirects=True, headers=_headers(settings)) as client:
        response = client.get(SEC_TICKER_URL)
        response.raise_for_status()
        listings = response.json()
    for entry in listings.values():
        if str(entry.get("ticker", "")).upper() == account.ticker.strip().upper():
            cik = str(entry.get("cik_str", "")).zfill(10)
            account.cik = cik
            return cik
    raise ValueError(f"SEC could not resolve ticker {account.ticker.strip().upper()} to a CIK.")


def _classify(form: str, items: str) -> tuple[str, str, int] | None:
    upper_form = form.upper().strip()
    item_set = {item.strip() for item in (items or "").split(",") if item.strip()}
    if upper_form == "8-K":
        if "5.02" in item_set:
            return "finance_leadership", "Officer or director change disclosure", 20
        if "4.02" in item_set:
            return "financial_reporting", "Non-reliance or financial-reporting disclosure", 25
        if "2.01" in item_set:
            return "transaction", "Business-combination disclosure", 22
        if "2.03" in item_set or "1.01" in item_set:
            return "financing", "Material-agreement or direct-financial-obligation disclosure", 16
        return "corporate_event", "Current-report disclosure", 8
    if upper_form in {"S-1", "S-1/A", "S-3", "S-3ASR", "424B3", "424B4"}:
        return "capital_markets", "Registration statement or prospectus filing", 16
    if upper_form in {"10-Q", "10-K", "20-F", "40-F"}:
        return "reporting_cycle", "Periodic financial-reporting filing", 5
    return None


def _filing_url(cik: str, accession: str, primary_document: str) -> str:
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    return f"{base}/{primary_document}" if primary_document else base + "/"


def sync_sec_account(db: Session, account: Account, settings: Settings) -> dict[str, Any]:
    cik = _resolve_cik(account, settings)
    with httpx.Client(timeout=30, follow_redirects=True, headers=_headers(settings)) as client:
        response = client.get(SEC_SUBMISSIONS_URL.format(cik=cik))
        response.raise_for_status()
        payload = response.json()
    recent = (payload.get("filings") or {}).get("recent") or {}
    lookback = datetime.now(timezone.utc) - timedelta(days=settings.sec_signal_lookback_days)
    created = 0
    scanned = 0
    for index, form in enumerate(recent.get("form") or []):
        filing_date = _to_datetime((recent.get("filingDate") or [None])[index])
        if not filing_date or filing_date < lookback:
            continue
        items = str((recent.get("items") or [""])[index] or "")
        signal = _classify(str(form), items)
        if not signal:
            continue
        scanned += 1
        category, descriptor, weight = signal
        accession = str((recent.get("accessionNumber") or [""])[index])
        if not accession:
            continue
        existing = db.scalar(select(AccountSignal).where(AccountSignal.account_id == account.id, AccountSignal.source_key == accession))
        if existing:
            continue
        primary_doc = str((recent.get("primaryDocument") or [""])[index] or "")
        title = f"{form} · {descriptor}"
        summary = f"Public SEC filing dated {filing_date.date().isoformat()}. Flagged from the filing form/item metadata: {items or 'no item code supplied'}. Review the underlying filing before making outreach claims."
        db.add(AccountSignal(
            account_id=account.id,
            source_type="sec_edgar",
            source_key=accession,
            category=category,
            title=title,
            summary=summary,
            source_url=_filing_url(cik, accession, primary_doc),
            signal_date=filing_date,
            weight=weight,
            raw_payload={"form": form, "items": items, "accession": accession, "primary_document": primary_doc, "cik": cik},
        ))
        created += 1
    account.cik = cik
    db.commit()
    return {"account": account.name, "status": "success", "scanned": scanned, "created": created, "cik": cik}


def sync_all_sec_accounts(db: Session, settings: Settings) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    accounts = db.scalars(select(Account).where((Account.ticker != "") | (Account.cik != "")).order_by(Account.id.asc())).all()
    for account in accounts:
        try:
            results.append(sync_sec_account(db, account, settings))
        except Exception as exc:
            results.append({"account": account.name, "status": "error", "created": 0, "error": str(exc)})
    return results
