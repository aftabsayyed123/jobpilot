"""Jobicy — public JSON API (https://jobicy.com/api/jobs).

Results only cover the last 7 days. Jobicy asks that automated polling runs at
most once an hour; we run twice a day. Keep Jobicy as the source and use the
canonical job URL.
"""
from __future__ import annotations

from ..models import Job, html_to_text, utc_from_iso

URL = "https://jobicy.com/api/jobs"


def parse(data: dict) -> list[Job]:
    jobs = []
    for j in data.get("jobs", []):
        lo, hi = j.get("salaryMin"), j.get("salaryMax")
        jobs.append(
            Job(
                source="jobicy",
                source_id=str(j.get("id")),
                title=j["jobTitle"],
                company=j.get("companyName", ""),
                url=j["url"],
                posted_at=utc_from_iso(j["pubDate"]),
                description=html_to_text(j.get("jobDescription") or j.get("jobExcerpt")),
                location=j.get("jobGeo") or "Anywhere",
                seniority="" if j.get("jobLevel") in (None, "Any") else j["jobLevel"],
                job_type=", ".join(j.get("jobType") or []),
                salary=f"{j.get('salaryCurrency', '')} {lo}–{hi}".strip() if lo and hi else "",
                tags=j.get("jobIndustry") or [],
            )
        )
    return jobs


def fetch(session, profile) -> list[Job]:
    out: list[Job] = []
    for tag in profile.jobicy_tags:
        r = session.get(URL, params={"count": 100, "tag": tag}, timeout=30)
        r.raise_for_status()
        out.extend(parse(r.json()))
    return out
