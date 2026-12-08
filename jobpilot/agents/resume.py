"""Resume agent: writes a tailored resume and cover note for each match.

Uses only facts from master_resume.json; `ai.validate_tailored` removes any
skill, company or project the model invents. Best matches go first, up to
`max_tailored_per_run` per run to keep AI costs predictable.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from .. import ai, resume_docx
from .base import Context, PilotState

log = logging.getLogger("jobpilot.resume")


def run(state: PilotState, ctx: Context) -> PilotState:
    matches = state.get("matches", [])
    stats = dict(state.get("stats", {}))
    if ctx.llm is None:
        log.warning("resume: no OpenAI key, skipping tailoring")
        stats["tailored"] = 0
        return {"stats": stats}

    run_dir = ctx.settings.output_dir / datetime.now(timezone.utc).strftime("%Y-%m-%d")
    done = 0
    for j in sorted(matches, key=lambda j: (j.is_junior, j.fit_score), reverse=True):
        if done >= ctx.profile.max_tailored_per_run:
            break
        t = ai.tailor(ctx.llm, ctx.model, j, ctx.resume)
        if not t:
            continue
        name = resume_docx.safe_filename(f"{ctx.resume['name']}_{j.company}_{j.title}") + ".docx"
        path = resume_docx.build(ctx.resume, t, run_dir / name)
        j.resume_path, j.cover_note = str(path.resolve()), t.cover_note
        ctx.store.save_job(j)
        done += 1

    stats["tailored"] = done
    log.info("resume: tailored %d", done)
    return {"matches": matches, "stats": stats}
