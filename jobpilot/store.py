"""SQLite memory shared by all agents.

Tables
- seen:          every job key ever scored, so a job is processed only once
- jobs:          full details of matched jobs (the sheet only holds a summary),
                 used later by the Apply approval step and the Interview prep agent
- applications:  email applications drafted by the Apply agent and their status
                 (draft -> sent / skipped)
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import Job, utc_from_iso


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, title TEXT, company TEXT, first_seen TEXT, fit INTEGER);
            CREATE TABLE IF NOT EXISTS jobs (key TEXT PRIMARY KEY, data TEXT, saved_at TEXT);
            CREATE TABLE IF NOT EXISTS applications (
                key TEXT PRIMARY KEY, to_email TEXT, subject TEXT, body TEXT, attachment TEXT,
                status TEXT, created_at TEXT, updated_at TEXT
            );
            """
        )

    # ---- seen -------------------------------------------------------------
    def is_new(self, key: str) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE key=?", (key,)).fetchone() is None

    def mark(self, key: str, title: str, company: str, fit: int) -> None:
        self.db.execute("INSERT OR IGNORE INTO seen VALUES (?,?,?,?,?)", (key, title, company, _now(), fit))
        self.db.commit()

    # ---- jobs -------------------------------------------------------------
    def save_job(self, job: Job) -> None:
        data = asdict(job)
        data["posted_at"] = job.posted_at.isoformat()
        self.db.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?)", (job.key, json.dumps(data), _now()))
        self.db.commit()

    def get_job(self, key: str) -> Job | None:
        row = self.db.execute("SELECT data FROM jobs WHERE key=?", (key,)).fetchone()
        if not row:
            return None
        data = json.loads(row["data"])
        data["posted_at"] = utc_from_iso(data["posted_at"])
        return Job(**data)

    # ---- applications ---------------------------------------------------
    def save_draft(self, key: str, to_email: str, subject: str, body: str, attachment: str) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO applications VALUES (?,?,?,?,?,?,?,?)",
            (key, to_email, subject, body, attachment, "draft", _now(), _now()),
        )
        self.db.commit()

    def drafts(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM applications WHERE status='draft' ORDER BY created_at").fetchall()

    def set_application(self, key: str, status: str, body: str | None = None) -> None:
        if body is None:
            self.db.execute("UPDATE applications SET status=?, updated_at=? WHERE key=?", (status, _now(), key))
        else:
            self.db.execute("UPDATE applications SET status=?, body=?, updated_at=? WHERE key=?", (status, body, _now(), key))
        self.db.commit()
