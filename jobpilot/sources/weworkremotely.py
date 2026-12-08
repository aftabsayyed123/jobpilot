"""We Work Remotely — public RSS feeds (https://weworkremotely.com/remote-job-rss-feed).

RSS titles look like "Company: Job Title". Parsed with the standard library, so
no extra dependency is needed.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from ..models import Job, html_to_text

FEEDS = [
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-customer-support-jobs.rss",
]


def parse(xml_text: str) -> list[Job]:
    root = ET.fromstring(xml_text)
    jobs = []
    for item in root.iter("item"):
        raw_title = (item.findtext("title") or "").strip()
        company, _, title = raw_title.partition(":")
        if not title:
            company, title = "", raw_title
        link = (item.findtext("link") or "").strip()
        jobs.append(
            Job(
                source="weworkremotely",
                source_id=link,
                title=title.strip(),
                company=company.strip(),
                url=link,
                posted_at=parsedate_to_datetime(item.findtext("pubDate")),
                description=html_to_text(item.findtext("description")),
                location=(item.findtext("region") or "Anywhere").strip(),
                job_type=(item.findtext("type") or "").strip(),
            )
        )
    return jobs


def fetch(session, profile) -> list[Job]:
    out: list[Job] = []
    for feed in FEEDS:
        r = session.get(feed, timeout=30)
        r.raise_for_status()
        out.extend(parse(r.text))
    return out
