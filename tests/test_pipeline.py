"""Offline tests: sample API responses, no network, no OpenAI, no Google."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobpilot import ai, filters, resume_docx
from jobpilot.config import ROOT, load_profile, resume_path
from jobpilot.models import Job
from jobpilot.sheet import HEADERS, SheetWriter
from jobpilot.sources import arbeitnow, ats_boards, hn_hiring, himalayas, jobicy, remoteok, remotive, weworkremotely
from jobpilot.store import Store

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
TS = lambda days: int((NOW - timedelta(days=days)).timestamp())
ISO = lambda days: (NOW - timedelta(days=days)).isoformat()
RESUME = json.loads((ROOT / "master_resume.example.json").read_text())


@pytest.fixture
def profile():
    return load_profile()


def make_job(title="AI Automation Engineer", days=1, location="Worldwide", desc="Build n8n and OpenAI agents", **kw):
    return Job("test", title, title, kw.pop("company", "Acme"), "https://x", NOW - timedelta(days=days), desc, location, **kw)


# ---------- source parsers ----------

def test_himalayas_parse():
    data = {"jobs": [{"title": "AI Automation Engineer", "companyName": "Acme", "applicationLink": "https://h/1",
                      "guid": "g1", "pubDate": TS(1), "description": "<p>Build <b>n8n</b> flows</p>",
                      "locationRestrictions": [], "seniority": ["Mid-level"], "employmentType": "Full Time",
                      "minSalary": 40000, "maxSalary": 60000, "currency": "USD", "salaryPeriod": "annual"}]}
    j = himalayas.parse(data)[0]
    assert j.url == "https://h/1" and j.location == "Worldwide" and j.seniority == "Mid-level"
    assert "n8n" in j.description and "<" not in j.description and "40000" in j.salary


def test_remoteok_skips_legal_notice():
    data = [{"legal": "notice"}, {"id": 5, "position": "Automation Dev", "company": "B", "url": "https://r/5",
                                   "epoch": TS(2), "description": "python", "tags": ["python"]}]
    jobs = remoteok.parse(data)
    assert len(jobs) == 1 and jobs[0].title == "Automation Dev"


def test_remotive_jobicy_arbeitnow_parse():
    r = remotive.parse({"jobs": [{"id": 1, "title": "T", "company_name": "C", "url": "u", "publication_date": "2026-12-07T10:00:00"}]})
    assert r[0].posted_at.tzinfo is not None
    j = jobicy.parse({"jobs": [{"id": 2, "jobTitle": "T2", "companyName": "C2", "url": "u2", "pubDate": ISO(1), "jobLevel": "Any"}]})
    assert j[0].seniority == ""
    a = arbeitnow.parse({"data": [{"slug": "s", "title": "T3", "url": "u3", "created_at": TS(1), "remote": True},
                                   {"slug": "s2", "title": "Onsite", "url": "u4", "created_at": TS(1), "remote": False}]})
    assert [x.title for x in a] == ["T3"]


def test_wwr_rss_parse():
    xml = """<rss><channel><item><title>Zapier: Automation Engineer</title><link>https://wwr/1</link>
    <pubDate>Mon, 07 Dec 2026 10:00:00 +0000</pubDate><description>&lt;p&gt;n8n&lt;/p&gt;</description>
    <region>Anywhere in the World</region></item></channel></rss>"""
    j = weworkremotely.parse(xml)[0]
    assert (j.company, j.title, j.description) == ("Zapier", "Automation Engineer", "n8n")


def test_hn_only_top_level_remote_posts():
    data = {"hits": [
        {"objectID": "1", "parent_id": 99, "created_at_i": TS(1), "comment_text": "Acme | AI Engineer | REMOTE | n8n"},
        {"objectID": "2", "parent_id": 99, "created_at_i": TS(1), "comment_text": "Beta | Dev | Onsite NYC"},
        {"objectID": "3", "parent_id": 1, "created_at_i": TS(1), "comment_text": "reply, remote?"},
    ]}
    jobs = hn_hiring.parse_comments(data, "99")
    assert [(j.company, j.title) for j in jobs] == [("Acme", "AI Engineer")]


def test_ats_parsers():
    g = ats_boards.parse_greenhouse({"jobs": [{"id": 1, "title": "T", "absolute_url": "u", "updated_at": ISO(1), "location": {"name": "Remote"}}]}, "co")
    l = ats_boards.parse_lever([{"id": "x", "text": "T", "hostedUrl": "u", "createdAt": TS(1) * 1000, "categories": {"location": "Remote"}}], "co")
    a = ats_boards.parse_ashby({"jobs": [{"id": "y", "title": "T", "jobUrl": "u", "publishedAt": ISO(1), "isRemote": True},
                                          {"id": "z", "title": "Office", "jobUrl": "u", "publishedAt": ISO(1), "location": "Berlin"}]}, "co")
    assert len(g) == len(l) == len(a) == 1


# ---------- filters ----------

def _mixed_jobs():
    return [
        make_job("AI Automation Engineer", days=1),
        make_job("AI Automation Engineer", days=1),                 # duplicate (other board)
        make_job("Automation Specialist", days=5),                  # too old
        make_job("Senior AI Automation Engineer", days=1),          # too senior
        make_job("n8n Developer", days=1, location="USA only"),     # region-locked
        make_job("Graphic Designer", days=1, desc="Figma posters"), # irrelevant
    ]


def test_filters_global_by_default_keeps_and_labels_region_locked(profile):
    assert profile.drop_region_locked is False
    kept, stats = filters.apply_filters(_mixed_jobs(), profile, now=NOW)
    assert {j.title: j.region_locked for j in kept} == {"AI Automation Engineer": False, "n8n Developer": True}
    assert {k: stats[k] for k in ("fetched", "old", "level", "location", "irrelevant", "duplicate", "kept")} == \
        {"fetched": 6, "old": 1, "level": 1, "location": 0, "irrelevant": 1, "duplicate": 1, "kept": 2}


def test_filters_can_drop_region_locked(profile):
    profile.drop_region_locked = True
    kept, stats = filters.apply_filters(_mixed_jobs(), profile, now=NOW)
    assert [j.title for j in kept] == ["AI Automation Engineer"] and stats["location"] == 1


def test_keyword_score_ranks_better_match_higher():
    good = make_job(desc="n8n, OpenAI API, RAG, Qdrant, Python, FastAPI, Webhooks, Zoho CRM, Docker")
    weak = make_job(desc="Excel")
    assert filters.keyword_score(good, RESUME["skills"]) > filters.keyword_score(weak, RESUME["skills"])


# ---------- AI guard rails ----------

def test_validate_tailored_removes_invented_content():
    t = ai.TailoredResume(
        headline="h", summary="s",
        skills=["n8n", "Kubernetes", "Python", "RAG", "Docker", "FastAPI", "Qdrant", "SQL", "Webhooks", "Rust"],
        experience_bullets={"Google": ["made up"], "Tech Mahindra": ["ok"]},
        project_order=["Fake Project", "LeadFlow AI 2.0 – Lead Qualification & CRM"],
        cover_note="c",
    )
    v = ai.validate_tailored(t, RESUME)
    assert "Kubernetes" not in v.skills and "Rust" not in v.skills
    assert "Google" not in v.experience_bullets
    assert set(v.experience_bullets) == {e["company"] for e in RESUME["experience"]}
    assert v.project_order[0].startswith("LeadFlow") and "Fake Project" not in v.project_order


def test_score_fit_with_fake_client():
    payload = {"fit_score": 82, "level": "mid", "is_freelance": False, "what_they_want": "n8n builder",
               "matched_skills": ["n8n"], "missing_skills": [], "reason": "good"}
    msg = SimpleNamespace(content=json.dumps(payload))
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=msg)]))))
    assert ai.score_fit(client, "m", make_job(), RESUME).fit_score == 82


def test_score_fit_bad_json_returns_none():
    msg = SimpleNamespace(content="not json")
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=msg)]))))
    assert ai.score_fit(client, "m", make_job(), RESUME) is None


# ---------- outputs ----------

def test_resume_docx_builds(tmp_path):
    from docx import Document
    p = resume_docx.build(RESUME, None, tmp_path / "r.docx")
    text = "\n".join(par.text for par in Document(p).paragraphs)
    assert "Aftab Sayyed" in text and "VOIS" in text and "SupportPilot" in text


def test_csv_fallback_and_store(tmp_path):
    w = SheetWriter(None, None, tmp_path / "jobs.csv")
    w.append([make_job()])
    w.append([make_job("Second")])
    lines = (tmp_path / "jobs.csv").read_text().splitlines()
    assert lines[0].split(",")[0] == HEADERS[0] and len(lines) == 3
    s = Store(tmp_path / "db.sqlite")
    assert s.is_new("k")
    s.mark("k", "t", "c", 70)
    assert not s.is_new("k")


# Titles taken from the first real run (8 Dec 2026). Generic descriptions, so only the title decides.
REAL_TITLES_KEEP = [
    "AI Engineer", "AI Systems Engineer", "AI Builder", "AI Software Engineer II (Credit)",
    "AI Operations Monitor – Digital Operations & Incident Response", "Automation Specialist",
    "n8n Workflow Developer", "AI Enabled Operating Model - Forward Deployed Eng",
]
REAL_TITLES_DROP = [
    "QuickBooks Accountant, AI & Automation", "Data Scientist, Databricks and Mosaic AI", "Data Analyst - Treasury",
    "Legal Operations Specialist", "Global Privacy & Data Protection Specialist", "Developer Evangelist",
    "QA Automation Engineer", "Engenheiro de Software Pleno", "Desenvolvedor Back-end",
    "Administrateur Outils no-code - Freelance H/F", "Data Engineer (3-month part-time contract)",
    "Risk & Monitoring Analyst III", "Marketing Engineer",
]


def test_real_titles(profile):
    generic = "We use Python and modern tools. Great team."
    jobs = [make_job(t, desc=generic, company=t) for t in REAL_TITLES_KEEP + REAL_TITLES_DROP]
    kept, _ = filters.apply_filters(jobs, profile, now=NOW)
    assert sorted(j.title for j in kept) == sorted(REAL_TITLES_KEEP)


def test_non_ai_title_kept_only_with_several_core_terms(profile):
    weak = make_job("Software Engineer", desc="Python services. Some workflow tooling.")
    strong = make_job("Software Engineer", company="B", desc="Build LLM agents with LangGraph, RAG pipelines and n8n workflow automation.")
    kept, _ = filters.apply_filters([weak, strong], profile, now=NOW)
    assert [j.company for j in kept] == ["B"]


# Shapes the model actually returned on the first live run (8 Dec 2026)

def _fake_client(payload):
    msg = SimpleNamespace(content=json.dumps(payload))
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=msg)]))))


def test_fit_accepts_list_for_text_fields():
    payload = {"fit_score": 70, "level": "mid", "is_freelance": False,
               "what_they_want": ["Experience with prompt design", "diagnosis to delivery"],
               "matched_skills": "n8n, RAG", "missing_skills": [], "reason": "ok"}
    fit = ai.score_fit(_fake_client(payload), "m", make_job(), RESUME)
    assert fit.what_they_want == "Experience with prompt design diagnosis to delivery"
    assert fit.matched_skills == ["n8n", "RAG"]


def _tailor_payload(bullets):
    return {"headline": "h", "summary": "s", "skills": RESUME["skills"][:12],
            "experience_bullets": bullets, "project_order": [], "cover_note": "c"}


def test_tailor_flat_bullet_list_falls_back_to_original_bullets():
    t = ai.tailor(_fake_client(_tailor_payload(["Diagnosed and resolved issues", "Handled escalations"])), "m", make_job(), RESUME)
    assert t is not None
    for e in RESUME["experience"]:
        assert t.experience_bullets[e["company"]] == e["bullets"][:4]


def test_tailor_list_of_company_objects_is_used():
    company = RESUME["experience"][0]["company"]
    t = ai.tailor(_fake_client(_tailor_payload([{"company": company, "bullets": ["Rephrased bullet"]}])), "m", make_job(), RESUME)
    assert t.experience_bullets[company] == ["Rephrased bullet"]


def test_prompts_format_without_errors():
    j = make_job()
    ai.FIT_PROMPT.format(resume="{}", title=j.title, company=j.company, location=j.location, description=j.description)
    ai.TAILOR_PROMPT.format(resume="{}", title=j.title, company=j.company, what_they_want="x", description=j.description)


def test_portuguese_titles_dropped(profile):
    jobs = [make_job(t, company=t) for t in ["22768-Cientista de Dados", "Analista de Automações Júnior", "Junior BI Analyst (Finance Data)"]]
    kept, _ = filters.apply_filters(jobs, profile, now=NOW)
    assert kept == []


# ---------- junior / freelance ----------

def test_junior_and_freelance_detection(profile):
    jobs = [
        make_job("Junior AI Automation Engineer", company="A"),
        make_job("AI Engineer I", company="B"),
        make_job("AI Automation Specialist", company="C", job_type="Contractor"),
        make_job("n8n Developer (Freelance)", company="D"),
        make_job("AI Automation Engineer", company="E"),
    ]
    kept, stats = filters.apply_filters(jobs, profile, now=NOW)
    by = {j.company: (j.is_junior, j.is_freelance) for j in kept}
    assert by == {"A": (True, False), "B": (True, False), "C": (False, True), "D": (False, True), "E": (False, False)}
    assert stats["junior"] == 2 and stats["freelance"] == 2


def test_work_type_setting(profile):
    jobs = [make_job("AI Automation Engineer", company="Full"), make_job("AI Automation Engineer", company="Gig", job_type="Contract")]
    profile.work_type = "freelance"
    assert [j.company for j in filters.apply_filters(jobs, profile, now=NOW)[0]] == ["Gig"]
    profile.work_type = "fulltime"
    assert [j.company for j in filters.apply_filters(jobs, profile, now=NOW)[0]] == ["Full"]


def test_junior_ranks_above_equal_match(profile):
    jr = make_job("Junior AI Automation Engineer", company="A")
    mid = make_job("AI Automation Engineer", company="B")
    filters.apply_filters([jr, mid], profile, now=NOW)
    assert filters.keyword_score(jr, RESUME["skills"], profile) > filters.keyword_score(mid, RESUME["skills"], profile)


def test_sheet_row_has_new_columns():
    from jobpilot.sheet import row_for
    j = make_job("Junior AI Engineer")
    j.is_junior, j.is_freelance, j.job_type = True, True, "Contract"
    row = dict(zip(HEADERS, row_for(j)))
    assert len(row_for(j)) == len(HEADERS)
    assert (row["Level"], row["Freelance / Contract"], row["Job type"]) == ("Junior / Fresher", "Yes", "Contract")
