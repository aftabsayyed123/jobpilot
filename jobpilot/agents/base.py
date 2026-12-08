"""What every agent shares.

`PilotState` is the LangGraph state: the data that flows from agent to agent
during one run. `Context` holds the long-lived tools (settings, resume, the
SQLite store, the sheet, the emailer, the OpenAI client) so agents don't each
open their own connections.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TypedDict

from ..config import Profile, Settings
from ..emailer import Emailer
from ..models import Job
from ..sheet import SheetWriter
from ..store import Store


class PilotState(TypedDict, total=False):
    mode: str                     # "daily", "approve" or "prep" (the supervisor routes on this)
    dry_run: bool                 # search + filter only, no AI, no writes
    only_sources: list[str] | None
    matches: list[Job]            # jobs the Search agent kept, enriched by later agents
    sheet_ops: list[dict]         # work for the Sheet agent: {"op": "append", "job": Job} / {"op": "update", ...}
    stats: dict                   # counters for the log and the daily digest
    notes: list[str]              # human-readable events for the digest


@dataclass
class Context:
    settings: Settings
    profile: Profile
    resume: dict
    store: Store
    sheet: SheetWriter
    emailer: Emailer
    llm: Any = None               # OpenAI client, or None (keyword-only mode)
    model: str = "gpt-4o-mini"
    notify_email: str = ""        # where digests and prep packs go (you)
    input_fn: Any = input         # replaced in tests for the approval step
    extra: dict = field(default_factory=dict)


def add_ops(state: PilotState, *ops: dict) -> list[dict]:
    return list(state.get("sheet_ops", [])) + list(ops)


def add_notes(state: PilotState, *notes: str) -> list[str]:
    return list(state.get("notes", [])) + list(notes)
