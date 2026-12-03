from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from app.config import get_settings
from app.models import CandidateProfile, Job


def template_materials(profile: CandidateProfile, job: Job) -> dict[str, Any]:
    relevant_skills = [skill for skill in profile.skills if skill.lower() in job.description_text.lower()][:6]
    skill_phrase = ", ".join(relevant_skills) if relevant_skills else "public-company finance leadership, reporting, cash visibility, and strategic finance"
    cover_letter = f"""Dear Hiring Team,

I am interested in the {job.title} opportunity with {job.company}. I bring more than 25 years of senior finance leadership, including public-company CFO experience, SEC reporting and governance work, capital-markets activity, financing, restructuring, and transaction support.

Your role’s emphasis on {skill_phrase} aligns with the work I have led across public-company, growth, and advisory settings. I am particularly effective when leadership needs reliable reporting, credible cash visibility, and finance leadership that can stand up to board, lender, auditor, and transaction scrutiny.

I would welcome a private conversation about the priorities behind this role and how I can help {job.company} move them forward.

Sincerely,
{profile.full_name}"""
    bullets = [
        "Lead public-company-ready reporting, governance, and board-support work across complex finance environments.",
        "Strengthen cash forecasting, treasury discipline, and operating visibility ahead of financing, audit, or transaction pressure.",
        "Structure and execute debt/equity financings, capital-markets activity, restructurings, and M&A diligence support.",
    ]
    answers = {
        "work_authorization": profile.work_authorization or "Confirm with candidate before applying.",
        "location_and_hybrid": f"Based near {profile.location}; available for the configured remote or approved hybrid arrangement.",
        "compensation": f"Seeking a verified rate of at least ${profile.minimum_hourly_rate:,.0f}/hour or ${profile.minimum_annual_base:,.0f} annual base equivalent.",
        "notice_period": profile.notice_period or "Confirm with candidate before applying.",
    }
    return {"cover_letter": cover_letter, "resume_bullet_plan": bullets, "question_answers": answers, "mode": "template"}


def llm_materials(profile: CandidateProfile, job: Job) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    client = OpenAI(api_key=settings.openai_api_key)
    prompt = {
        "candidate": {
            "name": profile.full_name,
            "headline": profile.headline,
            "skills": profile.skills,
            "target_titles": profile.target_titles,
            "experience": "25+ years of senior finance leadership including public-company CFO, SEC reporting, capital markets, financing, restructuring, M&A, governance, cash management, and FP&A.",
        },
        "job": {"company": job.company, "title": job.title, "description": job.description_text[:14000]},
        "instruction": "Create factual, concise application materials. Never invent credentials, employers, results, or compliance claims. Return JSON with cover_letter (max 240 words), resume_bullet_plan (3 tailored bullets), and question_answers (object for work_authorization, location_and_hybrid, compensation, notice_period).",
    }
    try:
        response = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "You are a careful executive-recruiting writing assistant. Return JSON only."},
                {"role": "user", "content": json.dumps(prompt)},
            ],
            response_format={"type": "json_object"},
            temperature=0.25,
        )
        payload = json.loads(response.choices[0].message.content or "{}")
        if not isinstance(payload.get("cover_letter"), str):
            return None
        return {
            "cover_letter": payload["cover_letter"],
            "resume_bullet_plan": payload.get("resume_bullet_plan") or [],
            "question_answers": payload.get("question_answers") or {},
            "mode": "openai",
        }
    except Exception:
        return None


def build_materials(profile: CandidateProfile, job: Job) -> dict[str, Any]:
    return llm_materials(profile, job) or template_materials(profile, job)
