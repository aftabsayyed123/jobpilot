"""JobPilot daily run.

    python -m jobpilot.main              # full run
    python -m jobpilot.main --dry-run    # search + filter only, no AI, no sheet
    python -m jobpilot.main --sources himalayas,remotive

Pipeline: fetch all sources -> rule filters -> skip already-seen ->
AI fit score -> tailor resume for good fits -> write rows to the sheet.
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone

import requests

from . import ai, filters, resume_docx
from .config import ROOT, Settings, load_profile, resume_path
from .sheet import SheetWriter
from .sources import ALL_SOURCES
from .store import Store

log = logging.getLogger("jobpilot")


def make_session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "JobPilot/1.0 (personal job search; contact: github.com/aftabsayyed123)"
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


def run(dry_run: bool = False, only: list[str] | None = None) -> dict:
    settings = Settings.from_env()
    profile = load_profile()
    resume = json.loads(resume_path().read_text())

    jobs, errors = fetch_all(make_session(), profile, only)
    kept, stats = filters.apply_filters(jobs, profile)
    stats["errors"] = errors

    store = Store(settings.db_path)
    new = [j for j in kept if store.is_new(j.key)]
    stats["new"] = len(new)
    for j in new:  # cheap pre-rank so the best go to the AI first
        j.fit_score = filters.keyword_score(j, resume["skills"], profile)
    # Jobs anyone can apply to go first, so they get the tailored resumes first
    new.sort(key=lambda j: (not j.region_locked, j.is_junior, j.fit_score), reverse=True)

    if dry_run:
        for j in new[:30]:
            print(f"{j.fit_score:3d}  {j.posted_at:%m-%d}  {j.source:13s} {j.title} — {j.company}")
        log.info("stats: %s", stats)
        return stats

    client = None
    if settings.openai_api_key:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key)
    else:
        log.warning("No OPENAI_API_KEY: using keyword scores only, no tailored resumes")

    matches, tailored = [], 0
    run_dir = settings.output_dir / datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for j in new:
        if client:
            fit = ai.score_fit(client, settings.openai_model, j, resume)
            if fit:
                j.fit_score, j.fit_reason = fit.fit_score, fit.reason
                j.what_they_want = fit.what_they_want
                j.matched_skills, j.missing_skills = fit.matched_skills, fit.missing_skills
                j.level = fit.level
                j.is_freelance = j.is_freelance or fit.is_freelance
                j.is_junior = j.is_junior or fit.level == "junior"
                if fit.level == "senior":
                    j.fit_score = min(j.fit_score, 40)
                if not filters.matches_work_type(j, profile):
                    store.mark(j.key, j.title, j.company, j.fit_score)
                    continue
        store.mark(j.key, j.title, j.company, j.fit_score)
        if j.fit_score < profile.min_fit_score:
            continue
        if client and tailored < profile.max_tailored_per_run:
            t = ai.tailor(client, settings.openai_model, j, resume)
            if t:
                name = resume_docx.safe_filename(f"Aftab_Sayyed_{j.company}_{j.title}") + ".docx"
                path = resume_docx.build(resume, t, run_dir / name)
                j.resume_path, j.cover_note = path.name, t.cover_note
                tailored += 1
        matches.append(j)

    SheetWriter(settings.google_sheet_id, settings.google_credentials_file, ROOT / "output" / "jobs.csv").append(matches)
    stats.update(matches=len(matches), tailored=tailored)
    log.info("stats: %s", stats)
    return stats


def cli() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="JobPilot daily job search")
    ap.add_argument("--dry-run", action="store_true", help="search and filter only")
    ap.add_argument("--sources", help="comma-separated subset, e.g. himalayas,remotive")
    a = ap.parse_args()
    run(dry_run=a.dry_run, only=a.sources.split(",") if a.sources else None)


if __name__ == "__main__":
    cli()
