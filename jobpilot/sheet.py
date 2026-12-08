"""Google Sheets tracker (with a CSV fallback when no Google key is set).

Columns you can edit yourself: Status and Notes. JobPilot only ever ADDS rows;
it never overwrites a row, so your manual updates are safe.
Status flow: New match -> Applied -> Interview -> Offer / Rejected / Skipped
"""
from __future__ import annotations

import csv
import logging
from datetime import datetime, timezone
from pathlib import Path

from .models import Job

log = logging.getLogger(__name__)

HEADERS = [
    "Found (UTC)", "Status", "Fit", "Job title", "Company", "Level", "Freelance / Contract", "Job type", "Location", "Who can apply", "Salary",
    "Posted (UTC)", "Source", "Apply link", "What they want", "Your matching skills", "Gaps",
    "Why it fits", "Tailored resume file", "Cover note", "Notes",
]


def row_for(job: Job) -> list[str]:
    return [
        datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "New match",
        str(job.fit_score),
        job.title,
        job.company,
        "Junior / Fresher" if job.is_junior else (job.level.capitalize() or job.seniority or "Not stated"),
        "Yes" if job.is_freelance else "No",
        job.job_type,
        job.location,
        "Region-locked (check)" if job.region_locked else "Worldwide",
        job.salary,
        job.posted_at.strftime("%Y-%m-%d %H:%M"),
        job.source,
        job.url,
        job.what_they_want,
        ", ".join(job.matched_skills),
        ", ".join(job.missing_skills),
        job.fit_reason,
        job.resume_path,
        job.cover_note,
        "",
    ]


class SheetWriter:
    def __init__(self, sheet_id: str | None, creds_file: str | None, csv_fallback: Path):
        self.ws = None
        self.csv_path = csv_fallback
        if sheet_id and creds_file and Path(creds_file).exists():
            import gspread  # imported here so tests don't need it

            gc = gspread.service_account(filename=creds_file)
            sh = gc.open_by_key(sheet_id)
            try:
                self.ws = sh.worksheet("Jobs")
            except gspread.WorksheetNotFound:
                self.ws = sh.add_worksheet("Jobs", rows=1000, cols=len(HEADERS))
            if self.ws.row_values(1) != HEADERS:
                self.ws.update([HEADERS], "A1")
                self.ws.freeze(rows=1)
        else:
            log.info("No Google Sheet configured: writing to %s", csv_fallback)

    def append(self, jobs: list[Job]) -> None:
        if not jobs:
            return
        rows = [row_for(j) for j in jobs]
        if self.ws is not None:
            self.ws.append_rows(rows, value_input_option="USER_ENTERED")
            return
        new = not self.csv_path.exists()
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.csv_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(HEADERS)
            w.writerows(rows)
