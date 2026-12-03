from __future__ import annotations

import re
from collections import Counter

from app.models import CandidateProfile, Job


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9+&-]{3,}", value.lower())}


def score_job(profile: CandidateProfile, job: Job) -> tuple[float, dict]:
    title = (job.title or "").lower()
    body = f"{job.title}\n{job.description_text}".lower()
    target_titles = [value.lower() for value in (profile.target_titles or [])]
    skills = [value.lower() for value in (profile.skills or [])]

    title_hits = [target for target in target_titles if target in title]
    title_score = 34 if title_hits else 8

    skill_hits = [skill for skill in skills if skill in body]
    skill_score = min(42, len(skill_hits) * 4.5)

    senior_signals = ["cfo", "chief financial", "public company", "sec", "board", "capital markets", "m&a", "merger", "acquisition", "restructur", "financing", "sox", "10-k", "10-q", "8-k"]
    senior_hits = [signal for signal in senior_signals if signal in body]
    senior_score = min(20, len(senior_hits) * 2.5)

    comp_score = 6 if job.compensation_verified else 0
    location_score = 5 if job.location_verified else 0
    score = min(100, round(title_score + skill_score + senior_score + comp_score + location_score, 1))

    summary = {
        "score": score,
        "title_hits": title_hits[:5],
        "skill_hits": skill_hits[:10],
        "senior_signals": senior_hits[:8],
        "strengths": [
            *(["Target title alignment"] if title_hits else []),
            *([f"Matches {len(skill_hits)} profile skills"] if skill_hits else []),
            *(["Senior public-company / transaction signal coverage"] if len(senior_hits) >= 3 else []),
            *( ["Verified compensation and location gates passed"] if job.compensation_verified and job.location_verified else [] ),
        ],
        "caveats": [
            *( ["No exact configured title match"] if not title_hits else [] ),
            *( ["Few resume skill signals in the job description"] if len(skill_hits) < 3 else [] ),
            *( ["Hybrid commute requires reviewer confirmation"] if job.workplace_type == "hybrid" else [] ),
        ],
    }
    return score, summary
