"""Google Sheets tracker (with a CSV fallback when no Google key is set).

The Sheet agent is the only part of JobPilot that writes here. It can:
- append new job rows
- update cells of one row, found by its hidden "Job ID" column
- read all rows (the Interview prep agent looks for Status = "Interview")

Columns you edit yourself: Status and Notes. Agents never overwrite Notes.
Status flow:
  New match / Ready to apply / Email ready for approval
  -> Applied / Applied (email sent) -> Interview -> Offer / Rejected / Skipped
"""
from __future__ import annotations

import csv
import logging
from datetime import datetime, timezone
from pathlib import Path

from .models import Job

log = logging.getLogger(__name__)

HEADERS = [
    "Found (UTC)", "Status", "Fit", "Job title", "Company", "Level", "Freelance / Contract", "Job type",
    "Location", "Who can apply", "Salary", "Posted (UTC)", "Source", "Apply link", "How to apply", "Apply email",
    "What they want", "Your matching skills", "Gaps", "Why it fits", "Tailored resume file", "Cover note",
    "Outreach message", "Form answers", "Prep sent", "Notes", "Job ID",
]


def initial_status(job: Job) -> str:
    if job.apply_method == "Email (draft ready)":
        return "Email ready for approval"
    if job.resume_path:
        return "Ready to apply"
    return "New match"


def row_for(job: Job) -> list[str]:
    values = {
        "Found (UTC)": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "Status": initial_status(job),
        "Fit": str(job.fit_score),
        "Job title": job.title,
        "Company": job.company,
        "Level": "Junior / Fresher" if job.is_junior else (job.level.capitalize() or job.seniority or "Not stated"),
        "Freelance / Contract": "Yes" if job.is_freelance else "No",
        "Job type": job.job_type,
        "Location": job.location,
        "Who can apply": "Region-locked (check)" if job.region_locked else "Worldwide",
        "Salary": job.salary,
        "Posted (UTC)": job.posted_at.strftime("%Y-%m-%d %H:%M"),
        "Source": job.source,
        "Apply link": job.url,
        "How to apply": job.apply_method,
        "Apply email": job.apply_email,
        "What they want": job.what_they_want,
        "Your matching skills": ", ".join(job.matched_skills),
        "Gaps": ", ".join(job.missing_skills),
        "Why it fits": job.fit_reason,
        "Tailored resume file": Path(job.resume_path).name if job.resume_path else "",
        "Cover note": job.cover_note,
        "Outreach message": job.outreach_message,
        "Form answers": job.form_answers,
        "Prep sent": "",
        "Notes": "",
        "Job ID": job.key,
    }
    return [values[h] for h in HEADERS]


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
            log.info("No Google Sheet configured: using %s", csv_fallback)

    # ---- write ------------------------------------------------------------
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

    def update(self, key: str, fields: dict[str, str]) -> bool:
        """Set some cells of the row whose Job ID is `key`. Returns False if not found."""
        bad = set(fields) - set(HEADERS)
        if bad:
            raise ValueError(f"unknown columns: {bad}")
        if self.ws is not None:
            id_col = HEADERS.index("Job ID") + 1
            cell = self.ws.find(key, in_column=id_col)
            if cell is None:
                return False
            for name, value in fields.items():
                self.ws.update_cell(cell.row, HEADERS.index(name) + 1, value)
            return True
        rows = self.rows()
        found = False
        for r in rows:
            if r.get("Job ID") == key:
                r.update(fields)
                found = True
        if found:
            with open(self.csv_path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=HEADERS)
                w.writeheader()
                w.writerows(rows)
        return found

    # ---- read -------------------------------------------------------------
    def rows(self) -> list[dict[str, str]]:
        if self.ws is not None:
            return [{k: str(v) for k, v in r.items()} for r in self.ws.get_all_records(expected_headers=HEADERS)]
        if not self.csv_path.exists():
            return []
        with open(self.csv_path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
