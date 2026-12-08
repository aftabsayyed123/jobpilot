"""SQLite memory of jobs already processed, so each job is scored and
logged only once even though it stays on the boards for weeks."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, title TEXT, company TEXT, first_seen TEXT, fit INTEGER)"
        )

    def is_new(self, key: str) -> bool:
        return self.db.execute("SELECT 1 FROM seen WHERE key=?", (key,)).fetchone() is None

    def mark(self, key: str, title: str, company: str, fit: int) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO seen VALUES (?,?,?,?,?)",
            (key, title, company, datetime.now(timezone.utc).isoformat(), fit),
        )
        self.db.commit()
