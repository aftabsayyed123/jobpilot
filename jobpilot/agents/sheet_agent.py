"""Sheet agent: the only agent that writes to your Google Sheet.

Other agents never touch the sheet directly. They put requests in
state["sheet_ops"] and this agent carries them out in one place:
  {"op": "append", "job": Job}                       -> new row
  {"op": "update", "key": "<Job ID>", "fields": {...}} -> change cells of one row
That keeps all sheet logic (and Google API errors) in one agent, and the
others stay testable without Google.
"""
from __future__ import annotations

import logging

from .base import Context, PilotState

log = logging.getLogger("jobpilot.sheet")


def run(state: PilotState, ctx: Context) -> PilotState:
    ops = state.get("sheet_ops", [])
    stats = dict(state.get("stats", {}))
    appends = [op["job"] for op in ops if op["op"] == "append"]
    updates = [op for op in ops if op["op"] == "update"]

    ctx.sheet.append(appends)
    missing = 0
    for op in updates:
        if not ctx.sheet.update(op["key"], op["fields"]):
            missing += 1
            log.warning("sheet: row %s not found for update %s", op["key"], op["fields"])

    stats["sheet_rows_added"] = len(appends)
    stats["sheet_rows_updated"] = len(updates) - missing
    log.info("sheet: %d added, %d updated", len(appends), len(updates) - missing)
    return {"sheet_ops": [], "stats": stats}
