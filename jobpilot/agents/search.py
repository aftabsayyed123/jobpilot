"""Search agent: finds jobs and freelance clients, then judges fit.

1. Pulls from every source (job boards, HN startups, startup career pages).
2. Cheap rule filters first: age, level, relevance, work type, duplicates.
3. Skips jobs already seen on earlier runs.
4. Asks the LLM to score each remaining job against your resume (0-100),
   summarise what the company wants, and label level and freelance.
5. Keeps jobs at or above `min_fit_score` and saves their full details.
"""
from __future__ import annotations

import logging

import requests

from .. import ai, filters
from ..sources import ALL_SOURCES
from .base import Context, PilotState

log = logging.getLogger("jobpilot.search")


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "JobPilot/2.0 (personal job search; github.com/aftabsayyed123/jobpilot)"
    return s


def fetch_all(session, profile, only: list[str] | None = None):
    jobs, errors = [], {}
    for name, fetch in ALL_SOURCES.items():
        if only and name not in only:
            continue
        try:
            got = fetch(session, profile)
            log.info("%-15s %4d jobs", name, len(got))
            jobs.extend(got)
        except Exception as e:  # one board down must not stop the run
            errors[name] = str(e)[:200]
            log.warning("%-15s FAILED: %s", name, e)
    return jobs, errors


def run(state: PilotState, ctx: Context, session=None) -> PilotState:
    profile, store = ctx.profile, ctx.store
    jobs, errors = fetch_all(session or make_session(), profile, state.get("only_sources"))
    kept, stats = filters.apply_filters(jobs, profile)
    stats["errors"] = errors

    new = [j for j in kept if store.is_new(j.key)]
    stats["new"] = len(new)
    for j in new:  # cheap pre-rank so the best go to the LLM first
        j.fit_score = filters.keyword_score(j, ctx.resume["skills"], profile)
    new.sort(key=lambda j: (not j.region_locked, j.is_junior, j.fit_score), reverse=True)

    if state.get("dry_run"):
        for j in new[:30]:
            tags = "".join(t for t, on in ((" [junior]", j.is_junior), (" [freelance]", j.is_freelance)) if on)
            print(f"{j.fit_score:3d}  {j.posted_at:%m-%d}  {j.source:13s} {j.title} — {j.company}{tags}")
        return {"matches": [], "stats": stats}

    matches = []
    for j in new:
        if ctx.llm is not None:
            fit = ai.score_fit(ctx.llm, ctx.model, j, ctx.resume)
            if fit:
                j.fit_score, j.fit_reason = fit.fit_score, fit.reason
                j.what_they_want = fit.what_they_want
                j.matched_skills, j.missing_skills = fit.matched_skills, fit.missing_skills
                j.level = fit.level
                j.is_freelance = j.is_freelance or fit.is_freelance
                j.is_junior = j.is_junior or fit.level == "junior"
                if fit.level == "senior":
                    j.fit_score = min(j.fit_score, 40)
        store.mark(j.key, j.title, j.company, j.fit_score)
        if j.fit_score >= profile.min_fit_score and filters.matches_work_type(j, profile):
            store.save_job(j)
            matches.append(j)

    stats["matches"] = len(matches)
    log.info("search: %d new, %d matches", len(new), len(matches))
    return {"matches": matches, "stats": stats}
