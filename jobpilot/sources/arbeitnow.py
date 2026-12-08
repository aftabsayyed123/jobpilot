"""Arbeitnow — free job board API (https://www.arbeitnow.com/api/job-board-api).

Mostly Europe; we keep only listings marked remote.
"""
from __future__ import annotations

from ..models import Job, html_to_text, utc_from_unix

URL = "https://www.arbeitnow.com/api/job-board-api"


def parse(data: dict) -> list[Job]:
    return [
        Job(
            source="arbeitnow",
            source_id=j.get("slug") or j["url"],
            title=j["title"],
            company=j.get("company_name", ""),
            url=j["url"],
            posted_at=utc_from_unix(j["created_at"]),
            description=html_to_text(j.get("description")),
            location=j.get("location") or "",
            job_type=", ".join(j.get("job_types") or []),
            tags=j.get("tags") or [],
        )
        for j in data.get("data", [])
        if j.get("remote")
    ]


def fetch(session, profile) -> list[Job]:
    out: list[Job] = []
    for page in (1, 2, 3):
        r = session.get(URL, params={"page": page}, timeout=30)
        r.raise_for_status()
        out.extend(parse(r.json()))
    return out
