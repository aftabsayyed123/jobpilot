"""AI steps: score fit, then tailor the resume.

Truthfulness rule: the AI may only CHOOSE, REORDER and REPHRASE facts that are
already in master_resume.json. It may not add skills, employers, numbers or
achievements. `validate_tailored` enforces this in code, so a made-up skill is
removed even if the model ignores the prompt.
"""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field, ValidationError, field_validator

from .models import Job

log = logging.getLogger(__name__)


# LLMs don't always return exactly the JSON shape we ask for. These helpers
# accept the common variations (a list where we wanted text, and so on)
# instead of throwing the whole answer away.

def _as_text(v):
    if isinstance(v, list):
        return " ".join(str(x).strip() for x in v)
    return v


def _as_list(v):
    if isinstance(v, str):
        return [s.strip() for s in v.replace(";", ",").split(",") if s.strip()]
    return v


class FitResult(BaseModel):
    fit_score: int = Field(ge=0, le=100)
    level: str            # "junior", "mid", "senior", "unclear"
    is_freelance: bool
    what_they_want: str   # 2–3 sentence summary of the role's needs
    matched_skills: list[str]
    missing_skills: list[str]
    reason: str

    _text = field_validator("what_they_want", "reason", "level", mode="before")(_as_text)
    _lists = field_validator("matched_skills", "missing_skills", mode="before")(_as_list)


class TailoredResume(BaseModel):
    headline: str
    summary: str
    skills: list[str]
    experience_bullets: dict[str, list[str]]   # company -> bullets (rephrased from master)
    project_order: list[str]                    # project names, most relevant first
    cover_note: str                             # 120–180 words, plain text

    _text = field_validator("headline", "summary", "cover_note", mode="before")(_as_text)
    _lists = field_validator("skills", "project_order", mode="before")(_as_list)

    @field_validator("experience_bullets", mode="before")
    @classmethod
    def _bullets_by_company(cls, v):
        """Accepts {"Company": [...]}, [{"company": ..., "bullets": [...]}],
        or a flat list of bullets. A flat list can't be matched to companies
        safely, so it becomes {} and validate_tailored() falls back to the
        original bullets for every company."""
        if isinstance(v, dict):
            return {k: _as_list(b) if isinstance(b, str) else b for k, b in v.items()}
        if isinstance(v, list):
            if all(isinstance(x, dict) and "company" in x for x in v):
                return {x["company"]: x.get("bullets", []) for x in v}
            return {}
        return v


FIT_PROMPT = """You screen remote jobs for one candidate. Score how well the job fits.
Candidate resume (JSON):
{resume}

Job:
Title: {title}
Company: {company}
Location: {location}
Description:
{description}

Rules: score 0-100. Be strict: 60+ means the candidate could realistically get an interview.
Score low (<40) if the role needs 4+ years of software engineering, a degree the candidate lacks,
on-site work, or skills mostly missing from the resume. Score below 30 if the posting is not written
in English, or if it is mainly data science, machine learning research, BI/analytics, sales or marketing.
Prefer AI automation, n8n/Make, AI agents, RAG, Python APIs, CRM and support automation,
junior, entry-level and fresher roles (the candidate is moving into AI automation from support),
then mid level; startups and freelance/contract work are welcome.
level must be one of: "junior", "mid", "senior", "unclear". is_freelance is true for contract,
freelance, part-time or project-based work.

Return only JSON in exactly this shape:
{{"fit_score": 72, "level": "mid", "is_freelance": false,
  "what_they_want": "2-3 sentences as ONE string",
  "matched_skills": ["skill", "skill"], "missing_skills": ["skill"],
  "reason": "one sentence"}}"""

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

Return only JSON in exactly this shape. experience_bullets is an OBJECT whose keys are the exact
company names from the resume:
{{"headline": "one line", "summary": "3-4 sentences as ONE string",
  "skills": ["skill", "skill"],
  "experience_bullets": {{"<company name>": ["bullet", "bullet"], "<company name>": ["bullet"]}},
  "project_order": ["<project name>", "<project name>"],
  "cover_note": "120-180 words as ONE string"}}"""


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


# ---------------------------------------------------------------- Apply agent

class ApplicationPack(BaseModel):
    email_subject: str
    email_body: str          # 120-180 words, to the hiring contact, mentions attached resume
    outreach_message: str    # under 300 characters, for LinkedIn / a short email
    why_this_company: str
    why_you: str
    best_project: str

    _text = field_validator("email_subject", "email_body", "outreach_message", "why_this_company",
                            "why_you", "best_project", mode="before")(_as_text)


APPLY_PROMPT = """Write application material for one candidate and one job. STRICT RULES:
- Use ONLY facts from the resume JSON. Never invent experience, tools, numbers, results or availability.
- Plain, confident, specific; no clichés ("passionate", "rockstar", "I am writing to apply").
- Mention the live SupportPilot demo only if it is relevant to the role.
- Do not promise salary, start dates or anything else not in the resume.

Resume JSON:
{resume}

Job: {title} at {company}
What they want: {what_they_want}
Description:
{description}

Return only JSON in exactly this shape:
{{"email_subject": "short subject naming the role",
  "email_body": "120-180 words, greeting to the hiring team, why this role, 2 relevant proofs from the resume, that the resume is attached, sign-off with name",
  "outreach_message": "under 300 characters for LinkedIn to the hiring manager",
  "why_this_company": "2-3 sentences for a 'Why us?' form field",
  "why_you": "2-3 sentences for a 'Why are you a good fit?' form field",
  "best_project": "2-3 sentences describing the most relevant project from the resume"}}"""


def application_pack(client, model: str, job: Job, resume: dict) -> ApplicationPack | None:
    prompt = APPLY_PROMPT.format(
        resume=json.dumps(resume), title=job.title, company=job.company,
        what_they_want=job.what_they_want, description=job.description[:5000],
    )
    try:
        return ApplicationPack(**_chat_json(client, model, prompt))
    except (ValidationError, json.JSONDecodeError) as e:
        log.warning("application pack failed for %s: %s", job.title, e)
        return None


# ------------------------------------------------------- Interview prep agent

class PrepQuestion(BaseModel):
    question: str
    how_to_answer: str


class PrepStory(BaseModel):
    title: str
    situation_task: str
    action: str
    result: str
    use_for: str


class PrepPack(BaseModel):
    role_summary: str
    what_they_will_test: list[str]
    likely_questions: list[PrepQuestion]
    your_stories: list[PrepStory]
    technical_topics: list[str]
    gaps_and_how_to_handle: list[str]
    questions_to_ask: list[str]
    day_before_checklist: list[str]

    _text = field_validator("role_summary", mode="before")(_as_text)
    _lists = field_validator("what_they_will_test", "technical_topics", "gaps_and_how_to_handle",
                             "questions_to_ask", "day_before_checklist", mode="before")(_as_list)


PREP_PROMPT = """You are an interview coach. The candidate has an interview for this job.
Prepare them. STRICT RULES:
- Stories and example answers must use ONLY facts from the resume JSON. Never invent results or numbers.
- Company information may come only from the job description; say "check their website" where unsure.
- Be practical and specific to this role, written directly to the candidate ("you").

Resume JSON:
{resume}

Job: {title} at {company}
What they want: {what_they_want}
Skills the candidate matches: {matched}
Gaps: {gaps}
Description:
{description}

Return only JSON in exactly this shape:
{{"role_summary": "3-4 sentences",
  "what_they_will_test": ["...", "..."],
  "likely_questions": [{{"question": "...", "how_to_answer": "2-4 sentences using the candidate's real experience"}}],
  "your_stories": [{{"title": "...", "situation_task": "...", "action": "...", "result": "...", "use_for": "which questions this story answers"}}],
  "technical_topics": ["topic: what to revise and why"],
  "gaps_and_how_to_handle": ["gap: honest way to address it"],
  "questions_to_ask": ["...", "..."],
  "day_before_checklist": ["...", "..."]}}
Give 8-10 likely_questions (mix of behavioural and technical), 3-4 your_stories, 5-8 technical_topics."""


def prep_pack(client, model: str, job: Job, resume: dict) -> PrepPack | None:
    prompt = PREP_PROMPT.format(
        resume=json.dumps(resume), title=job.title, company=job.company,
        what_they_want=job.what_they_want, matched=", ".join(job.matched_skills) or "n/a",
        gaps=", ".join(job.missing_skills) or "n/a", description=job.description[:6000],
    )
    try:
        return PrepPack(**_chat_json(client, model, prompt))
    except (ValidationError, json.JSONDecodeError) as e:
        log.warning("prep pack failed for %s: %s", job.title, e)
        return None
