"""Apply agent: prepares every application. It never sends anything itself.

For each match it:
1. Works out HOW to apply: "Email" when the posting gives an address
   (common for startups and Hacker News posts), otherwise "Form".
2. Asks the LLM for an application pack: email, LinkedIn note and ready
   answers for typical form questions, all grounded in your resume.
3. For email jobs with a tailored resume, saves an email DRAFT. Drafts are sent
   only by the approval step (`python -m jobpilot.main approve`), one by one,
   after you read and approve each.
"""
from __future__ import annotations

import logging

from .. import ai
from ..emailer import find_application_email
from .base import Context, PilotState, add_ops

log = logging.getLogger("jobpilot.apply")


def run(state: PilotState, ctx: Context) -> PilotState:
    matches = state.get("matches", [])
    stats = dict(state.get("stats", {}))
    drafts = 0
    for j in matches:
        j.apply_email = find_application_email(j.description)
        j.apply_method = "Email" if j.apply_email else "Form"

        pack = ai.application_pack(ctx.llm, ctx.model, j, ctx.resume) if ctx.llm is not None else None
        if pack:
            j.outreach_message = pack.outreach_message
            j.form_answers = (
                f"Why us: {pack.why_this_company}\n\n"
                f"Why you: {pack.why_you}\n\n"
                f"Best project: {pack.best_project}"
            )
            if j.apply_method == "Email" and j.resume_path:
                ctx.store.save_draft(j.key, j.apply_email, pack.email_subject, pack.email_body, j.resume_path)
                j.apply_method = "Email (draft ready)"
                drafts += 1
            elif j.apply_method == "Email":
                j.apply_method = "Email (no tailored resume yet)"
        ctx.store.save_job(j)

    stats["email_drafts"] = drafts
    log.info("apply: %d packs, %d email drafts waiting for approval", len(matches), drafts)
    ops = [{"op": "append", "job": j} for j in matches]
    return {"matches": matches, "stats": stats, "sheet_ops": add_ops(state, *ops)}
