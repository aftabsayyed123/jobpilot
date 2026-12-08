"""Remote OK — public JSON API (https://remoteok.com/api).

The whole current board comes back as one array; item 0 is a legal notice, not a
job. Terms: link back to the job URL and mention Remote OK as the source.
"""
from __future__ import annotations

from ..models import Job, html_to_text, utc_from_iso, utc_from_unix

URL = "https://remoteok.com/api"


def parse(data: list) -> list[Job]:
    jobs = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue  # skips the legal-notice item
        posted = utc_from_unix(j["epoch"]) if j.get("epoch") else utc_from_iso(j["date"])
        lo, hi = j.get("salary_min"), j.get("salary_max")
        jobs.append(
            Job(
                source="remoteok",
                source_id=str(j.get("id") or j.get("url")),
                title=j["position"],
                company=j.get("company", ""),
                url=j.get("url") or j.get("apply_url", ""),
                posted_at=posted,
                description=html_to_text(j.get("description")),
                location=j.get("location") or "Worldwide",
                tags=j.get("tags") or [],
                salary=f"USD {lo}–{hi}" if lo and hi else "",
            )
        )
    return jobs


def fetch(session, profile) -> list[Job]:
    # Remote OK asks for a real User-Agent; the session sets one.
    r = session.get(URL, timeout=30)
    r.raise_for_status()
    return parse(r.json())
