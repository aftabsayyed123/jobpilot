"""Himalayas — free public JSON API (https://himalayas.app/api).

Terms: personal use is fine; always apply via `applicationLink`; credit Himalayas;
never republish the jobs to other sites. We only show them in your own sheet.
"""
from __future__ import annotations

import logging

from ..models import Job, html_to_text, utc_from_unix

log = logging.getLogger(__name__)
URL = "https://himalayas.app/jobs/api/search"


def parse(data: dict) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        try:
            jobs.append(
                Job(
                    source="himalayas",
                    source_id=j.get("guid") or j.get("applicationLink"),
                    title=j["title"],
                    company=j.get("companyName", ""),
                    url=j.get("applicationLink") or j.get("guid", ""),
                    posted_at=utc_from_unix(j["pubDate"]),
                    description=html_to_text(j.get("description") or j.get("excerpt")),
                    location=", ".join(j.get("locationRestrictions") or []) or "Worldwide",
                    seniority=", ".join(j["seniority"]) if isinstance(j.get("seniority"), list) else (j.get("seniority") or ""),
                    job_type=j.get("employmentType", ""),
                    salary=_salary(j),
                    tags=j.get("categories") or [],
                )
            )
        except (KeyError, ValueError, TypeError) as e:
            log.warning("himalayas: skipped malformed job: %s", e)
    return jobs


def _salary(j: dict) -> str:
    lo, hi = j.get("minSalary"), j.get("maxSalary")
    if not lo and not hi:
        return ""
    cur = j.get("currency") or ""
    per = j.get("salaryPeriod") or ""
    return f"{cur} {lo or '?'}–{hi or '?'} {per}".strip()


def fetch(session, profile) -> list[Job]:
    out: list[Job] = []
    base = {"sort": "recent", "seniority": ",".join(profile.himalayas_seniority), "page": 1}
    for q in profile.search_terms:
        r = session.get(URL, params={**base, "q": q}, timeout=30)
        r.raise_for_status()
        out.extend(parse(r.json()))
    if profile.work_type != "fulltime":
        # Extra pass for contractor / freelance roles
        for q in ("ai automation", "automation", "ai agent", "n8n", "python"):
            r = session.get(URL, params={**base, "q": q, "employment_type": "Contractor,Part Time"}, timeout=30)
            r.raise_for_status()
            out.extend(parse(r.json()))
    return out
