"""Shared data shape for a job, whatever board it came from.

Every source module turns its board's JSON/RSS into this one `Job` class, so the
rest of the pipeline (filters, scoring, resume tailoring, the sheet) never has
to know which board a job came from.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Job:
    source: str                 # e.g. "himalayas"
    source_id: str              # the board's own id or URL
    title: str
    company: str
    url: str                    # where you apply (always the original listing)
    posted_at: datetime         # timezone-aware UTC
    description: str = ""       # plain text, HTML stripped
    location: str = ""          # e.g. "Worldwide", "Europe", "USA only"
    seniority: str = ""         # board's own label if it gives one
    job_type: str = ""          # full-time, contract, freelance...
    salary: str = ""
    tags: list[str] = field(default_factory=list)

    # Filled in later by filters / scoring / tailoring
    region_locked: bool = False   # job says e.g. "US only"
    is_freelance: bool = False    # contract / freelance / part-time gig
    is_junior: bool = False       # junior, entry-level, graduate or fresher role
    level: str = ""               # AI's read of the level: junior / mid / senior
    fit_score: int = 0
    fit_reason: str = ""
    what_they_want: str = ""
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    resume_path: str = ""
    cover_note: str = ""

    # Filled in by the Apply agent
    apply_method: str = ""        # "Email" or "Form"
    apply_email: str = ""         # contact address when the post says "send your CV to ..."
    outreach_message: str = ""    # short LinkedIn / email note to the hiring manager
    form_answers: str = ""        # ready answers for common application-form questions

    @property
    def key(self) -> str:
        """Stable id used to avoid logging the same job twice.

        The same job is often cross-posted to several boards, so the key is built
        from company + title (normalised), not from the board's own id.
        Bracketed parts are dropped, so "Data Rater (Poland)" and
        "Data Rater (Latvia)" from one company count as the same job.
        """
        norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
        title = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", self.title)
        raw = f"{norm(self.company)}|{norm(title)}"
        return hashlib.sha1(raw.encode()).hexdigest()[:16]

    def age_days(self, now: datetime | None = None) -> float:
        now = now or datetime.now(timezone.utc)
        return (now - self.posted_at).total_seconds() / 86400


_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t]+")


def html_to_text(html: str | None) -> str:
    """Very small HTML → text converter (good enough for job descriptions)."""
    if not html:
        return ""
    import html as htmllib

    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", html)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = _TAG.sub("", text)
    text = htmllib.unescape(text)
    text = _WS.sub(" ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def utc_from_unix(ts: float | int | str) -> datetime:
    return datetime.fromtimestamp(int(float(ts)), tz=timezone.utc)


def utc_from_iso(value: str) -> datetime:
    value = value.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
