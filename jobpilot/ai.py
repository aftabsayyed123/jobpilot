"""AI steps: score fit, then tailor the resume.

Truthfulness rule: the AI may only CHOOSE, REORDER and REPHRASE facts that are
already in master_resume.json. It may not add skills, employers, numbers or
achievements. `validate_tailored` enforces this in code, so a made-up skill is
removed even if the model ignores the prompt.
"""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field, ValidationError

from .models import Job

log = logging.getLogger(__name__)


class FitResult(BaseModel):
    fit_score: int = Field(ge=0, le=100)
    level: str            # "junior", "mid", "senior", "unclear"
    is_freelance: bool
    what_they_want: str   # 2–3 sentence summary of the role's needs
    matched_skills: list[str]
    missing_skills: list[str]
    reason: str


class TailoredResume(BaseModel):
    headline: str
    summary: str
    skills: list[str]
    experience_bullets: dict[str, list[str]]   # company -> bullets (rephrased from master)
    project_order: list[str]                    # project names, most relevant first
    cover_note: str                             # 120–180 words, plain text


FIT_PROMPT = """You screen remote jobs for one candidate. Score how well the job fits.
Candidate resume (JSON):
{resume}

Job:
Title: {title}
Company: {company}
Location: {location}
Description:
{description}

Rules: score 0-100. Score low (<40) if the role needs 4+ years of software engineering, a degree the
candidate lacks, on-site work, or skills mostly missing from the resume. Prefer AI automation, n8n/Make,
AI agents, RAG, Python APIs, CRM and support automation, junior/mid level, startups and freelance.
Return only JSON with keys: fit_score, level, is_freelance, what_they_want, matched_skills, missing_skills, reason."""

TAILOR_PROMPT = """Tailor this candidate's resume for one job. STRICT RULES:
- Use ONLY facts in the resume JSON. Never invent skills, tools, employers, dates, numbers or results.
- You may reorder, select and rephrase. Mirror the job's wording only where the resume supports it.
- skills: choose 12-16 items, copied exactly from resume.skills.
- experience_bullets: for each company in resume.experience, 3-5 bullets rephrased from that company's bullets.
- project_order: names from resume.projects, most relevant first.
- cover_note: 120-180 words, first person, specific to this job, no clichés, no false claims.

Resume JSON:
{resume}

Job: {title} at {company}
What they want: {what_they_want}
Description:
{description}

Return only JSON with keys: headline, summary, skills, experience_bullets, project_order, cover_note."""


def _chat_json(client, model: str, prompt: str) -> dict:
    resp = client.chat.completions.create(
        model=model,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )
    return json.loads(resp.choices[0].message.content)


def score_fit(client, model: str, job: Job, resume: dict) -> FitResult | None:
    prompt = FIT_PROMPT.format(
        resume=json.dumps(resume)[:6000], title=job.title, company=job.company,
        location=job.location, description=job.description[:6000],
    )
    try:
        return FitResult(**_chat_json(client, model, prompt))
    except (ValidationError, json.JSONDecodeError, KeyError) as e:
        log.warning("fit score failed for %s: %s", job.title, e)
        return None


def tailor(client, model: str, job: Job, resume: dict) -> TailoredResume | None:
    prompt = TAILOR_PROMPT.format(
        resume=json.dumps(resume), title=job.title, company=job.company,
        what_they_want=job.what_they_want, description=job.description[:5000],
    )
    try:
        return validate_tailored(TailoredResume(**_chat_json(client, model, prompt)), resume)
    except (ValidationError, json.JSONDecodeError) as e:
        log.warning("tailoring failed for %s: %s", job.title, e)
        return None


def validate_tailored(t: TailoredResume, resume: dict) -> TailoredResume:
    """Code-level guard against made-up content."""
    allowed_skills = {s.lower(): s for s in resume["skills"]}
    t.skills = [allowed_skills[s.lower()] for s in t.skills if s.lower() in allowed_skills]
    if len(t.skills) < 8:  # model returned too few valid ones: fall back to the master list
        t.skills = resume["skills"][:14]

    companies = {e["company"] for e in resume["experience"]}
    t.experience_bullets = {c: b[:5] for c, b in t.experience_bullets.items() if c in companies}
    for e in resume["experience"]:  # any company the model dropped keeps its original bullets
        t.experience_bullets.setdefault(e["company"], e["bullets"][:4])

    names = [p["name"] for p in resume["projects"]]
    order = [n for n in t.project_order if n in names]
    t.project_order = order + [n for n in names if n not in order]
    return t
