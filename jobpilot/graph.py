"""The LangGraph that connects the agents.

A supervisor node reads state["mode"] and routes to one of three flows:

    daily:   search -> resume -> apply -> prep -> sheet -> notify
    approve: approve -> sheet
    prep:    prep -> sheet

`search` ends the run early in --dry-run mode. Every flow finishes in the
Sheet agent, so all sheet writes happen in one place.
"""
from __future__ import annotations

from functools import partial

from langgraph.graph import END, START, StateGraph

from .agents import apply, approve, notify, prep, resume, search, sheet_agent
from .agents.base import Context, PilotState

MODES = ("daily", "approve", "prep")


def supervisor(state: PilotState) -> PilotState:
    if state.get("mode", "daily") not in MODES:
        raise ValueError(f"unknown mode {state.get('mode')!r}, expected one of {MODES}")
    return {}


def route_from_supervisor(state: PilotState) -> str:
    return {"daily": "search", "approve": "approve", "prep": "prep"}[state.get("mode", "daily")]


def route_after_search(state: PilotState) -> str:
    return END if state.get("dry_run") else "resume"


def route_after_sheet(state: PilotState) -> str:
    return "notify" if state.get("mode", "daily") == "daily" else END


def build_graph(ctx: Context):
    g = StateGraph(PilotState)
    g.add_node("supervisor", supervisor)
    g.add_node("search", partial(search.run, ctx=ctx))
    g.add_node("resume", partial(resume.run, ctx=ctx))
    g.add_node("apply", partial(apply.run, ctx=ctx))
    g.add_node("prep", partial(prep.run, ctx=ctx))
    g.add_node("approve", partial(approve.run, ctx=ctx))
    g.add_node("sheet", partial(sheet_agent.run, ctx=ctx))
    g.add_node("notify", partial(notify.run, ctx=ctx))

    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", route_from_supervisor, ["search", "approve", "prep"])
    g.add_conditional_edges("search", route_after_search, ["resume", END])
    g.add_edge("resume", "apply")
    g.add_edge("apply", "prep")
    g.add_edge("prep", "sheet")
    g.add_edge("approve", "sheet")
    g.add_conditional_edges("sheet", route_after_sheet, ["notify", END])
    g.add_edge("notify", END)
    return g.compile()
