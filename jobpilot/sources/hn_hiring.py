"""Hacker News "Ask HN: Who is hiring?" — via the free Algolia HN API.

This is where many startups post. Each top-level comment is one company's
post, usually formatted "Company | Role | Location | REMOTE | ...". We take
comments from the latest monthly thread that mention REMOTE.
"""
from __future__ import annotations

from ..models import Job, html_to_text, utc_from_unix

SEARCH = "https://hn.algolia.com/api/v1/search_by_date"


def find_thread_id(data: dict) -> str | None:
    for hit in data.get("hits", []):
        if hit.get("title", "").lower().startswith("ask hn: who is hiring"):
            return hit["objectID"]
    return None


def parse_comments(data: dict, story_id: str) -> list[Job]:
    jobs = []
    for c in data.get("hits", []):
        if str(c.get("parent_id")) != str(story_id):
            continue  # only top-level posts, not replies
        text = html_to_text(c.get("comment_text"))
        if "remote" not in text.lower():
            continue
        first_line = text.split("\n", 1)[0]
        parts = [p.strip() for p in first_line.split("|")]
        company = parts[0][:80] if parts else "HN startup"
        title = parts[1][:120] if len(parts) > 1 else first_line[:120]
        jobs.append(
            Job(
                source="hn_hiring",
                source_id=c["objectID"],
                title=title,
                company=company,
                url=f"https://news.ycombinator.com/item?id={c['objectID']}",
                posted_at=utc_from_unix(c["created_at_i"]),
                description=text,
                location="Remote (see post)",
                job_type="Startup",
            )
        )
    return jobs


def fetch(session, profile) -> list[Job]:
    r = session.get(
        SEARCH,
        params={"query": "Ask HN: Who is hiring", "tags": "story,author_whoishiring", "hitsPerPage": 5},
        timeout=30,
    )
    r.raise_for_status()
    story_id = find_thread_id(r.json())
    if not story_id:
        return []
    r = session.get(
        SEARCH, params={"tags": f"comment,story_{story_id}", "hitsPerPage": 1000}, timeout=30
    )
    r.raise_for_status()
    return parse_comments(r.json(), story_id)
