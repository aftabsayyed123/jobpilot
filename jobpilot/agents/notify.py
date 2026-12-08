"""Daily digest: one email to you after the daily run.

Only sent when Gmail is set up and there is something to report.
"""
from __future__ import annotations

import logging

from .base import Context, PilotState

log = logging.getLogger("jobpilot.notify")


def compose(state: PilotState, pending_drafts: int) -> tuple[str, str]:
    stats = state.get("stats", {})
    matches = sorted(state.get("matches", []), key=lambda j: (j.is_junior, j.fit_score), reverse=True)
    lines = [
        f"New matches: {len(matches)}  (junior: {sum(j.is_junior for j in matches)}, "
        f"freelance: {sum(j.is_freelance for j in matches)})",
        f"Tailored resumes: {stats.get('tailored', 0)}",
        f"Email applications waiting for your approval: {pending_drafts}",
        "",
    ]
    if pending_drafts:
        lines += ["Review them with:  python -m jobpilot.main approve", ""]
    for j in matches[:10]:
        tags = ", ".join(t for t, on in (("junior", j.is_junior), ("freelance", j.is_freelance),
                                          ("region-locked", j.region_locked)) if on)
        lines.append(f"• [{j.fit_score}] {j.title} — {j.company}" + (f" ({tags})" if tags else ""))
        lines.append(f"  {j.url}")
    for note in state.get("notes", []):
        lines.append(f"• {note}")
    subject = f"JobPilot: {len(matches)} new matches, {pending_drafts} emails to approve"
    return subject, "\n".join(lines)


def run(state: PilotState, ctx: Context) -> PilotState:
    pending = len(ctx.store.drafts())
    if not ctx.emailer.configured or not (state.get("matches") or state.get("notes") or pending):
        return {}
    subject, body = compose(state, pending)
    ctx.emailer.send(ctx.notify_email or ctx.emailer.address, subject, body)
    log.info("notify: digest sent")
    return {}
