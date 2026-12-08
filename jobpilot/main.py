"""JobPilot command line.

    python -m jobpilot.main              # daily run: search -> resume -> apply -> prep -> sheet -> digest
    python -m jobpilot.main --dry-run    # search + filter only, prints top matches, writes nothing
    python -m jobpilot.main approve      # review email applications and send the ones you approve
    python -m jobpilot.main prep         # only check the sheet for new interviews and send prep packs
    python -m jobpilot.main --sources himalayas,remotive
"""
from __future__ import annotations

import argparse
import json
import logging

from .agents.base import Context
from .config import ROOT, Settings, load_profile, resume_path
from .emailer import Emailer
from .sheet import SheetWriter
from .store import Store

log = logging.getLogger("jobpilot")


def build_context(settings: Settings | None = None) -> Context:
    settings = settings or Settings.from_env()
    llm = None
    if settings.openai_api_key:
        from openai import OpenAI

        llm = OpenAI(api_key=settings.openai_api_key)
    else:
        log.warning("No OPENAI_API_KEY: keyword scores only, no tailoring, packs or prep")
    return Context(
        settings=settings,
        profile=load_profile(),
        resume=json.loads(resume_path().read_text()),
        store=Store(settings.db_path),
        sheet=SheetWriter(settings.google_sheet_id, settings.google_credentials_file, ROOT / "output" / "jobs.csv"),
        emailer=Emailer(settings.gmail_address, settings.gmail_app_password, settings.output_dir / "outbox"),
        llm=llm,
        model=settings.openai_model,
        notify_email=settings.notify_email or "",
    )


def run(mode: str = "daily", dry_run: bool = False, only: list[str] | None = None) -> dict:
    from .graph import build_graph  # imported here so --help works without langgraph

    ctx = build_context()
    graph = build_graph(ctx)
    final = graph.invoke({"mode": mode, "dry_run": dry_run, "only_sources": only, "sheet_ops": [], "notes": []})
    stats = final.get("stats", {})
    if stats:
        log.info("stats: %s", stats)
    return final


def cli() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # hide one line per OpenAI call
    ap = argparse.ArgumentParser(description="JobPilot: multi-agent remote job search")
    ap.add_argument("mode", nargs="?", default="daily", choices=["daily", "approve", "prep"])
    ap.add_argument("--dry-run", action="store_true", help="search and filter only")
    ap.add_argument("--sources", help="comma-separated subset, e.g. himalayas,remotive")
    a = ap.parse_args()
    run(a.mode, dry_run=a.dry_run, only=a.sources.split(",") if a.sources else None)


if __name__ == "__main__":
    cli()
