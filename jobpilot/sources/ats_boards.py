"""Startup career pages on Greenhouse, Lever and Ashby (public job-board APIs).

These are the systems most startups use for hiring, and they publish open jobs
as JSON. Add companies you like to `ats_companies` in profile.toml, e.g.
    greenhouse = ["zapier"]   lever = ["n8n"]   ashby = ["langchain"]
"""
from __future__ import annotations

import logging

from ..models import Job, html_to_text, utc_from_iso, utc_from_unix

log = logging.getLogger(__name__)


def parse_greenhouse(data: dict, company: str) -> list[Job]:
    return [
        Job(
            source="greenhouse",
            source_id=str(j["id"]),
            title=j["title"],
            company=company,
            url=j["absolute_url"],
            posted_at=utc_from_iso(j.get("first_published") or j["updated_at"]),
            description=html_to_text(j.get("content")),
            location=(j.get("location") or {}).get("name", ""),
        )
        for j in data.get("jobs", [])
    ]


def parse_lever(data: list, company: str) -> list[Job]:
    return [
        Job(
            source="lever",
            source_id=j["id"],
            title=j["text"],
            company=company,
            url=j["hostedUrl"],
            posted_at=utc_from_unix(j["createdAt"] / 1000),
            description=j.get("descriptionPlain") or html_to_text(j.get("description")),
            location=(j.get("categories") or {}).get("location", ""),
            job_type=(j.get("categories") or {}).get("commitment", ""),
        )
        for j in data
    ]


def parse_ashby(data: dict, company: str) -> list[Job]:
    return [
        Job(
            source="ashby",
            source_id=j["id"],
            title=j["title"],
            company=company,
            url=j["jobUrl"],
            posted_at=utc_from_iso(j["publishedAt"]),
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml")),
            location=j.get("location", ""),
            job_type=j.get("employmentType", ""),
        )
        for j in data.get("jobs", [])
        if j.get("isRemote") or "remote" in (j.get("location") or "").lower()
    ]


def fetch(session, profile) -> list[Job]:
    out: list[Job] = []
    boards = profile.ats_companies
    for slug in boards.get("greenhouse", []):
        try:
            r = session.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"}, timeout=30)
            r.raise_for_status()
            out.extend(parse_greenhouse(r.json(), slug))
        except Exception as e:  # one bad company must not stop the rest
            log.warning("greenhouse %s failed: %s", slug, e)
    for slug in boards.get("lever", []):
        try:
            r = session.get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"}, timeout=30)
            r.raise_for_status()
            out.extend(parse_lever(r.json(), slug))
        except Exception as e:
            log.warning("lever %s failed: %s", slug, e)
    for slug in boards.get("ashby", []):
        try:
            r = session.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=30)
            r.raise_for_status()
            out.extend(parse_ashby(r.json(), slug))
        except Exception as e:
            log.warning("ashby %s failed: %s", slug, e)
    return out
