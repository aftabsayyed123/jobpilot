"""Interview prep agent: emails you a prep pack when a company invites you.

Trigger: you set a row's Status to "Interview" in the sheet. On the next run
this agent finds rows with Status starting "Interview" and an empty "Prep sent"
cell, builds a prep pack with the LLM from the full job details (saved by the
Search agent) and your resume, emails it to you, saves a copy in output/prep/,
and asks the Sheet agent to fill in "Prep sent" so it isn't sent twice.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from .. import ai, resume_docx
from ..models import Job
from .base import Context, PilotState, add_notes, add_ops

log = logging.getLogger("jobpilot.prep")


def due_rows(rows: list[dict]) -> list[dict]:
    return [
        r for r in rows
        if str(r.get("Status", "")).strip().lower().startswith("interview")
        and not str(r.get("Prep sent", "")).strip()
        and r.get("Job ID")
    ]


def job_from_row(row: dict) -> Job:
    """Fallback when the full job isn't in the store (e.g. a row you added by hand)."""
    return Job(
        source=row.get("Source", "sheet"), source_id=row["Job ID"], title=row.get("Job title", ""),
        company=row.get("Company", ""), url=row.get("Apply link", ""),
        posted_at=datetime.now(timezone.utc), description=row.get("What they want", ""),
        what_they_want=row.get("What they want", ""),
        matched_skills=[s.strip() for s in row.get("Your matching skills", "").split(",") if s.strip()],
        missing_skills=[s.strip() for s in row.get("Gaps", "").split(",") if s.strip()],
    )


def render(job: Job, p: ai.PrepPack) -> str:
    out = [f"Interview prep: {job.title} at {job.company}", "=" * 60, "", p.role_summary, ""]

    def section(title, items):
        out.extend([title.upper(), "-" * len(title)])
        out.extend(f"• {i}" for i in items)
        out.append("")

    section("What they will test", p.what_they_will_test)
    out.extend(["LIKELY QUESTIONS", "----------------"])
    for n, q in enumerate(p.likely_questions, 1):
        out.extend([f"{n}. {q.question}", f"   How to answer: {q.how_to_answer}", ""])
    out.extend(["YOUR STORIES (STAR)", "-------------------"])
    for s in p.your_stories:
        out.extend([f"■ {s.title}", f"  Situation/Task: {s.situation_task}", f"  Action: {s.action}",
                    f"  Result: {s.result}", f"  Use for: {s.use_for}", ""])
    section("Technical topics to revise", p.technical_topics)
    section("Gaps and how to handle them", p.gaps_and_how_to_handle)
    section("Questions to ask them", p.questions_to_ask)
    section("Day-before checklist", p.day_before_checklist)
    out.append(f"Job post: {job.url}")
    return "\n".join(out)


def run(state: PilotState, ctx: Context) -> PilotState:
    rows = due_rows(ctx.sheet.rows())
    if not rows:
        return {}
    if ctx.llm is None:
        log.warning("prep: %d interview(s) waiting but no OpenAI key", len(rows))
        return {}

    ops, notes = [], []
    prep_dir = ctx.settings.output_dir / "prep"
    for row in rows:
        job = ctx.store.get_job(row["Job ID"]) or job_from_row(row)
        pack = ai.prep_pack(ctx.llm, ctx.model, job, ctx.resume)
        if not pack:
            continue
        text = render(job, pack)
        prep_dir.mkdir(parents=True, exist_ok=True)
        (prep_dir / (resume_docx.safe_filename(f"{job.company}_{job.title}") + ".txt")).write_text(text)
        result = ctx.emailer.send(ctx.notify_email or ctx.emailer.address or "me",
                                  f"Interview prep: {job.title} at {job.company}", text)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        ops.append({"op": "update", "key": row["Job ID"], "fields": {"Prep sent": f"{today} ({result})"}})
        notes.append(f"Interview prep {result}: {job.title} at {job.company}")
        log.info("prep: %s for %s at %s", result, job.title, job.company)

    return {"sheet_ops": add_ops(state, *ops), "notes": add_notes(state, *notes)}
