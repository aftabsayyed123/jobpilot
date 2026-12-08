"""Cheap rule-based filters, run BEFORE any AI call so we only pay to score
jobs that could actually fit."""
from __future__ import annotations

from datetime import datetime

from .config import Profile
from .models import Job


def is_fresh(job: Job, p: Profile, now: datetime | None = None) -> bool:
    return job.age_days(now) <= p.max_age_days


def is_right_level(job: Job, p: Profile) -> bool:
    title = f" {job.title.lower()} "
    if any(w in title for w in p.exclude_title_words):
        return False
    seniority = job.seniority.lower()
    return not any(s in seniority for s in ("senior", "lead", "director", "executive", "manager"))


def is_region_locked(job: Job, p: Profile) -> bool:
    """True when the posting says only people in one country/region may apply."""
    loc = f"{job.location} {job.description[:600]}".lower()
    return any(w in loc for w in p.exclude_location_words)


def is_junior(job: Job, p: Profile) -> bool:
    title = f" {job.title.lower()} "
    seniority = job.seniority.lower()
    return any(w in title for w in p.junior_title_words) or "entry" in seniority


def is_freelance(job: Job, p: Profile) -> bool:
    """Board's job type first (most reliable), then title, then the start of the description."""
    if any(w in job.job_type.lower() for w in p.freelance_words):
        return True
    text = f" {job.title} {job.description[:400]} ".lower()
    return any(w in text for w in p.freelance_words)


def matches_work_type(job: Job, p: Profile) -> bool:
    if p.work_type == "fulltime":
        return not job.is_freelance
    if p.work_type == "freelance":
        return job.is_freelance
    return True


def title_is_core(job: Job, p: Profile) -> bool:
    title = f" {job.title.lower()} "
    return any(k in title for k in p.must_match_any)


# Too common to count in a description: almost every posting (and every AI
# company's "about us") says "AI". They still count when they're in the title.
GENERIC_TERMS = {" ai ", "ai-"}


def core_terms_in_description(job: Job, p: Profile) -> int:
    text = f" {' '.join(job.tags)} {job.description} ".lower()
    return sum(1 for k in p.must_match_any if k not in GENERIC_TERMS and k in text)


def is_relevant(job: Job, p: Profile) -> bool:
    """Strong signal in the title, or several different AI-automation terms in
    the description. One passing mention of 'python' or 'workflow' isn't enough."""
    return title_is_core(job, p) or core_terms_in_description(job, p) >= p.min_core_terms_in_description


def keyword_score(job: Job, skills: list[str], p: Profile | None = None) -> int:
    """0–100 pre-rank: share of your skills the posting mentions, plus a bonus
    when the title itself is an AI-automation title. Used to order jobs before
    the AI scores them, and as the score when no OpenAI key is set."""
    text = f"{job.title} {job.description}".lower()
    hits = sum(1 for s in skills if s.lower() in text)
    score = round(100 * hits / max(6, len(skills) // 3))
    if p is not None and title_is_core(job, p):
        score += 30
    if job.is_junior:
        score += 15   # junior / fresher roles first: they're the best odds of an interview
    return min(100, score)


def apply_filters(jobs: list[Job], p: Profile, now: datetime | None = None) -> tuple[list[Job], dict]:
    """Returns kept jobs (deduplicated) and counts of why others were dropped."""
    stats = {"fetched": len(jobs), "old": 0, "level": 0, "location": 0, "work_type": 0, "irrelevant": 0, "duplicate": 0}
    seen: set[str] = set()
    kept = []
    for j in sorted(jobs, key=lambda j: j.posted_at, reverse=True):
        j.region_locked = is_region_locked(j, p)
        j.is_junior = is_junior(j, p)
        j.is_freelance = is_freelance(j, p)
        if not is_fresh(j, p, now):
            stats["old"] += 1
        elif not is_right_level(j, p):
            stats["level"] += 1
        elif j.region_locked and p.drop_region_locked:
            stats["location"] += 1
        elif not matches_work_type(j, p):
            stats["work_type"] += 1
        elif not is_relevant(j, p):
            stats["irrelevant"] += 1
        elif j.key in seen:
            stats["duplicate"] += 1
        else:
            seen.add(j.key)
            kept.append(j)
    stats["kept"] = len(kept)
    stats["junior"] = sum(j.is_junior for j in kept)
    stats["freelance"] = sum(j.is_freelance for j in kept)
    return kept, stats
