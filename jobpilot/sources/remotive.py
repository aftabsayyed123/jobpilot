"""Remotive — public JSON API (https://remotive.com/api/remote-jobs).

Remotive delays its public feed by about 24 hours, so a 3-day window still
catches its jobs. Keep the source credit and the original URL.
"""
from __future__ import annotations

from ..models import Job, html_to_text, utc_from_iso

URL = "https://remotive.com/api/remote-jobs"


def parse(data: dict) -> list[Job]:
    return [
        Job(
            source="remotive",
            source_id=str(j.get("id")),
            title=j["title"],
            company=j.get("company_name", ""),
            url=j["url"],
            posted_at=utc_from_iso(j["publication_date"]),
            description=html_to_text(j.get("description")),
            location=j.get("candidate_required_location") or "Worldwide",
            job_type=j.get("job_type", ""),
            salary=j.get("salary") or "",
            tags=j.get("tags") or [],
        )
        for j in data.get("jobs", [])
    ]


def fetch(session, profile) -> list[Job]:
    out: list[Job] = []
    for q in profile.search_terms:
        r = session.get(URL, params={"search": q, "limit": 100}, timeout=30)
        r.raise_for_status()
        out.extend(parse(r.json()))
    return out
