"""Normalize public ATS board URLs into the identifiers used by source connectors."""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class SourceInput:
    source_type: str
    identifier: str
    detected_from_url: bool = False


def normalize_source_input(source_type: str, identifier: str) -> SourceInput:
    """Accept a short connector identifier or a public board URL.

    This recognizes public job-board roots only. It does not scrape LinkedIn,
    Indeed, logged-in sites, or arbitrary application URLs.
    """
    raw = identifier.strip()
    if not raw:
        return SourceInput(source_type=source_type, identifier="")
    if not raw.lower().startswith(("https://", "http://")):
        return SourceInput(source_type=source_type, identifier=raw.strip("/"))

    parsed = urlparse(raw)
    host = parsed.netloc.lower().split(":", 1)[0]
    parts = [part for part in parsed.path.split("/") if part]
    if not parts:
        return SourceInput(source_type=source_type, identifier=raw)

    if host in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
        return SourceInput(source_type="greenhouse", identifier=parts[0], detected_from_url=True)
    if host == "jobs.lever.co" or host.endswith(".lever.co"):
        return SourceInput(source_type="lever", identifier=parts[0], detected_from_url=True)
    if host == "jobs.ashbyhq.com":
        return SourceInput(source_type="ashby", identifier=parts[0], detected_from_url=True)
    if host == "jobs.smartrecruiters.com":
        return SourceInput(source_type="smartrecruiters", identifier=parts[0], detected_from_url=True)
    return SourceInput(source_type=source_type, identifier=raw)
