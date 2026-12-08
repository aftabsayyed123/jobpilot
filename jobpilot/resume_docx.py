"""Builds a clean, ATS-friendly .docx resume: one column, standard headings,
no tables or text boxes (those confuse applicant-tracking systems)."""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from .ai import TailoredResume


def safe_filename(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _.-]+", "", text).strip().replace(" ", "_")[:80]


def build(resume: dict, t: TailoredResume | None, out_path: Path) -> Path:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    for s in doc.sections:
        s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Pt(42)

    def heading(text: str):
        p = doc.add_paragraph()
        r = p.add_run(text.upper())
        r.bold = True
        r.font.size = Pt(11.5)
        r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(2)

    def bullet(text: str):
        p = doc.add_paragraph(text, style="List Bullet")
        p.paragraph_format.space_after = Pt(1)

    name = doc.add_paragraph()
    name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = name.add_run(resume["name"])
    r.bold = True
    r.font.size = Pt(18)
    hl = doc.add_paragraph(t.headline if t else resume["headline"])
    hl.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hl.runs[0].bold = True
    c = doc.add_paragraph(resume["contact"])
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER

    heading("Professional Summary")
    doc.add_paragraph(t.summary if t else resume["summary"])

    heading("Core Skills")
    doc.add_paragraph(" · ".join(t.skills if t else resume["skills"]))

    heading("Professional Experience")
    for e in resume["experience"]:
        p = doc.add_paragraph()
        p.add_run(e["title"]).bold = True
        p.add_run(f" — {e['company']}, {e['location']} | {e['dates']}")
        p.paragraph_format.space_after = Pt(1)
        for b in (t.experience_bullets.get(e["company"]) if t else None) or e["bullets"]:
            bullet(b)

    heading("AI Automation Projects")
    projects = {p["name"]: p for p in resume["projects"]}
    for n in (t.project_order if t else list(projects)):
        pr = projects[n]
        p = doc.add_paragraph()
        p.add_run(pr["name"]).bold = True
        p.add_run(f" ({pr['tech']})")
        if pr.get("link"):
            p.add_run(f" — {pr['link']}")
        p.paragraph_format.space_after = Pt(1)
        for b in pr["bullets"]:
            bullet(b)

    heading("Education & Training")
    for ed in resume["education"]:
        bullet(ed)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path
