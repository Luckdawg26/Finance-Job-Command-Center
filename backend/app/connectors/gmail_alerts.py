from __future__ import annotations

import email
import html
import imaplib
import re
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parsedate_to_datetime
from typing import Any

from app.config import Settings
from app.connectors.base import NormalizedJob
from app.models import JobSource

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
TARGET_LINK_MARKERS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "jobvite.com", "smartrecruiters.com")


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _message_text(message: Message) -> str:
    parts: list[str] = []
    candidates = message.walk() if message.is_multipart() else [message]
    for part in candidates:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        content_type = part.get_content_type()
        if content_type not in {"text/plain", "text/html"}:
            continue
        payload = part.get_payload(decode=True) or b""
        text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if content_type == "text/html":
            text = re.sub(r"<[^>]+>", " ", html.unescape(text))
        parts.append(text)
    return "\n".join(parts)[:120_000]


def _choose_apply_url(text: str) -> str:
    links = [item.rstrip(".,);]>") for item in URL_RE.findall(text)]
    return next((link for link in links if any(marker in link.lower() for marker in TARGET_LINK_MARKERS)), links[0] if links else "")


def _title_and_company(subject: str, sender: str) -> tuple[str, str]:
    clean = re.sub(r"\s+", " ", subject).strip()
    match = re.search(r"(.+?)\s+(?:at|@|[-–—])\s+(.+)", clean, re.IGNORECASE)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    address = re.search(r"@([A-Za-z0-9.-]+)", sender)
    company = address.group(1).split(".")[0].replace("-", " ").title() if address else "Gmail job alert"
    return clean or "Job alert requiring review", company


def _location_hint(text: str) -> tuple[str, str, str | None]:
    value = text.lower()
    if "remote" in value and any(marker in value for marker in ("united states", "u.s.", "usa", "us only", "remote - us")):
        return "Remote - United States", "remote", "US"
    if "remote" in value:
        return "Remote — source review required", "remote", None
    return "Location requires source-page review", "unknown", None


def _message_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def fetch_gmail_alert_jobs(source: JobSource, settings: Settings) -> list[NormalizedJob]:
    if not settings.gmail_ready:
        raise RuntimeError("Gmail alert intake is not configured. Run .\\connect-gmail-alerts.ps1, then restart the local stack.")

    client = imaplib.IMAP4_SSL(settings.gmail_imap_host, settings.gmail_imap_port)
    try:
        client.login(settings.gmail_imap_username, settings.gmail_app_password.get_secret_value())
        status, _ = client.select(settings.gmail_imap_mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Could not open Gmail label '{settings.gmail_imap_mailbox}'. Create the label and route job alerts into it first.")
        status, payload = client.uid("search", None, "ALL")
        if status != "OK":
            raise RuntimeError("Could not list messages in the configured Gmail label.")
        known = set(str(item) for item in (source.config or {}).get("processed_uids", []))
        uids = [item.decode() if isinstance(item, bytes) else str(item) for item in (payload[0] or b"").split()]
        selected = [uid for uid in uids[-settings.gmail_max_messages :] if uid not in known]
        collected: list[NormalizedJob] = []
        processed = list(known)
        for uid in selected:
            status, message_payload = client.uid("fetch", uid, "(RFC822)")
            if status != "OK" or not message_payload or not message_payload[0]:
                continue
            raw = message_payload[0][1]
            if not isinstance(raw, bytes):
                continue
            message = email.message_from_bytes(raw)
            subject = _decode(message.get("Subject"))
            sender = _decode(message.get("From"))
            text = _message_text(message)
            apply_url = _choose_apply_url(text)
            title, company = _title_and_company(subject, sender)
            location_text, workplace_type, country_code = _location_hint(text)
            received_at = _message_date(message.get("Date")) or datetime.now(timezone.utc)
            collected.append(
                NormalizedJob(
                    external_id=f"gmail-{uid}",
                    company=company,
                    title=title,
                    apply_url=apply_url,
                    location_text=location_text,
                    workplace_type=workplace_type,
                    country_code=country_code,
                    description_html="",
                    description_text=f"Gmail job-alert lead from {sender}. Subject: {subject}. Open the original listing to review full terms.",
                    salary_text="",
                    salary_min=None,
                    salary_max=None,
                    salary_interval=None,
                    source_updated_at=received_at,
                    raw_payload={"uid": uid, "subject": subject, "sender": sender, "apply_url": apply_url},
                )
            )
            processed.append(uid)
        source.config = {**(source.config or {}), "processed_uids": processed[-500:], "gmail_mailbox": settings.gmail_imap_mailbox}
        return collected
    finally:
        try:
            client.logout()
        except Exception:
            pass


_LOGIN_CACHE: dict[str, object] = {}


def check_gmail_login(settings: Settings) -> dict:
    """Real IMAP login + label check, cached for 10 minutes so the dashboard can report honest status."""
    import time as _time
    now = _time.time()
    cached = _LOGIN_CACHE.get("result")
    if cached and now - float(_LOGIN_CACHE.get("at", 0)) < 600:
        return cached  # type: ignore[return-value]
    result = {"ok": False, "detail": ""}
    try:
        client = imaplib.IMAP4_SSL(settings.gmail_imap_host, settings.gmail_imap_port)
        try:
            client.login(settings.gmail_imap_username, settings.gmail_app_password.get_secret_value())
            status, _ = client.select(settings.gmail_imap_mailbox, readonly=True)
            if status == "OK":
                result = {"ok": True, "detail": f"Signed in; label '{settings.gmail_imap_mailbox}' found."}
            else:
                result = {"ok": False, "detail": f"Signed in, but the Gmail label '{settings.gmail_imap_mailbox}' was not found. Create it and route alert emails into it."}
        finally:
            try:
                client.logout()
            except Exception:
                pass
    except imaplib.IMAP4.error as exc:
        result = {"ok": False, "detail": f"Gmail rejected the sign-in ({exc}). Create a new Google app password and run .\\connect-gmail-alerts.ps1."}
    except Exception as exc:  # network or TLS issue
        result = {"ok": False, "detail": f"Could not reach Gmail: {exc}"}
    _LOGIN_CACHE.update({"result": result, "at": now})
    return result
