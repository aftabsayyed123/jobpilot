"""Approval step for the Apply agent (human in the loop).

    python -m jobpilot.main approve

Shows each email draft one at a time. Nothing is sent unless you press "s".
  s = send now (via your Gmail, with the tailored resume attached)
  e = edit the email body in your text editor, then decide
  k = skip this one (it stays in the sheet as "Ready to apply" for the form route)
  q = stop for now (remaining drafts wait for next time)
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from pathlib import Path

from .base import Context, PilotState, add_notes, add_ops

log = logging.getLogger("jobpilot.approve")


def edit_text(text: str) -> str:
    editor = os.environ.get("EDITOR", "nano")
    with tempfile.NamedTemporaryFile("w+", suffix=".txt", delete=False) as f:
        f.write(text)
        path = f.name
    try:
        subprocess.call([editor, path])
        return Path(path).read_text().strip()
    finally:
        os.unlink(path)


def run(state: PilotState, ctx: Context, editor=edit_text) -> PilotState:
    drafts = ctx.store.drafts()
    if not drafts:
        print("No email applications waiting for approval.")
        return {}
    if not ctx.emailer.configured:
        print("Note: Gmail isn't set up (GMAIL_ADDRESS / GMAIL_APP_PASSWORD in .env).")
        print("Approved emails will be SAVED to output/outbox/ instead of sent.\n")

    ops, notes = [], []
    for n, d in enumerate(drafts, 1):
        body = d["body"]
        while True:
            print("=" * 70)
            print(f"Draft {n} of {len(drafts)}")
            print(f"To:      {d['to_email']}")
            print(f"Subject: {d['subject']}")
            print(f"Attach:  {Path(d['attachment']).name}")
            print("-" * 70)
            print(body)
            print("-" * 70)
            choice = ctx.input_fn("[s]end  [e]dit  [k]skip  [q]uit > ").strip().lower()
            if choice == "e":
                body = editor(body)
                continue
            if choice in ("s", "k", "q"):
                break
            print("Please type s, e, k or q.")

        if choice == "s":
            result = ctx.emailer.send(d["to_email"], d["subject"], body, [d["attachment"]])
            ctx.store.set_application(d["key"], "sent" if result == "sent" else "saved", body)
            status = "Applied (email sent)" if result == "sent" else "Email saved (not sent)"
            ops.append({"op": "update", "key": d["key"], "fields": {"Status": status}})
            notes.append(f"{status}: {d['subject']}")
            print(f"→ {status}\n")
        elif choice == "k":
            ctx.store.set_application(d["key"], "skipped")
            ops.append({"op": "update", "key": d["key"], "fields": {"Status": "Ready to apply"}})
            print("→ Skipped\n")
        else:
            print("Stopped. Remaining drafts will wait for next time.")
            break

    return {"sheet_ops": add_ops(state, *ops), "notes": add_notes(state, *notes)}
