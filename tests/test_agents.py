"""Offline tests for the agents: fake LLM, fake Gmail, CSV instead of Google Sheets."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from jobpilot.agents import apply, approve, notify, prep, resume, search, sheet_agent
from jobpilot.agents.base import Context
from jobpilot.config import ROOT, Settings, load_profile
from jobpilot.emailer import Emailer, find_application_email
from jobpilot.models import Job
from jobpilot.sheet import HEADERS, SheetWriter
from jobpilot.store import Store

NOW = datetime.now(timezone.utc)
RESUME = json.loads((ROOT / "master_resume.example.json").read_text())


# ---------------------------------------------------------------- fakes

class FakeLLM:
    """Answers each prompt type with a canned JSON reply, like OpenAI would."""

    def __init__(self):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls += 1
        prompt = kw["messages"][0]["content"]
        if prompt.startswith("You screen remote jobs"):
            data = {"fit_score": 80, "level": "junior", "is_freelance": False, "what_they_want": "An n8n builder.",
                    "matched_skills": ["n8n"], "missing_skills": ["TypeScript"], "reason": "Strong n8n match"}
        elif prompt.startswith("Tailor this candidate"):
            data = {"headline": "AI Automation Engineer", "summary": "s", "skills": RESUME["skills"][:12],
                    "experience_bullets": {}, "project_order": [], "cover_note": "Hello, I build n8n agents."}
        elif prompt.startswith("Write application material"):
            data = {"email_subject": "Application: AI Automation Engineer", "email_body": "Hi team, ... Aftab",
                    "outreach_message": "Hi! I build AI agents.", "why_this_company": "w1", "why_you": "w2",
                    "best_project": "SupportPilot"}
        elif prompt.startswith("You are an interview coach"):
            data = {"role_summary": "Build automations.", "what_they_will_test": ["n8n"],
                    "likely_questions": [{"question": "Tell me about SupportPilot", "how_to_answer": "Explain RAG."}],
                    "your_stories": [{"title": "Escalations", "situation_task": "s", "action": "a", "result": "r",
                                      "use_for": "conflict"}],
                    "technical_topics": ["RAG"], "gaps_and_how_to_handle": ["TypeScript: learning it"],
                    "questions_to_ask": ["What does success look like?"], "day_before_checklist": ["Test mic"]}
        else:
            raise AssertionError("unexpected prompt")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(data)))])


class FakeSMTP:
    sent = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, pw):
        self.user = user

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


def make_job(title="AI Automation Engineer", company="Acme", desc="Build n8n and OpenAI agents. Email jobs@acme.io", **kw):
    return Job("test", title, title, company, "https://acme.io/job", NOW - timedelta(days=1), desc, "Worldwide", **kw)


@pytest.fixture
def ctx(tmp_path):
    settings = Settings(openai_api_key="x", openai_model="m", google_sheet_id=None, google_credentials_file=None,
                        output_dir=tmp_path / "output", db_path=tmp_path / "db.sqlite",
                        gmail_address="me@gmail.com", gmail_app_password="pw", notify_email="me@gmail.com")
    FakeSMTP.sent = []
    return Context(
        settings=settings, profile=load_profile(), resume=RESUME, store=Store(settings.db_path),
        sheet=SheetWriter(None, None, tmp_path / "jobs.csv"),
        emailer=Emailer("me@gmail.com", "pw", tmp_path / "outbox", smtp_factory=FakeSMTP),
        llm=FakeLLM(), model="m", notify_email="me@gmail.com",
    )


# ---------------------------------------------------------------- emailer

def test_find_application_email_skips_noreply():
    assert find_application_email("Apply: no-reply@x.com or careers@startup.ai.") == "careers@startup.ai"
    assert find_application_email("Apply on our website") == ""


def test_emailer_saves_when_not_configured(tmp_path):
    e = Emailer(None, None, tmp_path / "outbox")
    assert e.send("hr@x.com", "Hi", "body") == "saved"
    assert len(list((tmp_path / "outbox").glob("*.eml"))) == 1


def test_emailer_sends_with_attachment(tmp_path):
    att = tmp_path / "cv.docx"
    att.write_bytes(b"docx")
    FakeSMTP.sent = []
    e = Emailer("me@gmail.com", "pw", tmp_path / "outbox", smtp_factory=FakeSMTP)
    assert e.send("hr@x.com", "Hi", "body", [str(att)]) == "sent"
    msg = FakeSMTP.sent[0]
    assert msg["To"] == "hr@x.com" and [p.get_filename() for p in msg.iter_attachments()] == ["cv.docx"]


# ---------------------------------------------------------------- store

def test_store_roundtrips_job_and_drafts(tmp_path):
    s = Store(tmp_path / "db")
    j = make_job()
    j.matched_skills = ["n8n"]
    s.save_job(j)
    back = s.get_job(j.key)
    assert back.title == j.title and back.matched_skills == ["n8n"] and back.posted_at == j.posted_at
    s.save_draft(j.key, "a@b.com", "subj", "body", "/tmp/cv.docx")
    assert [d["key"] for d in s.drafts()] == [j.key]
    s.set_application(j.key, "sent")
    assert s.drafts() == []


# ---------------------------------------------------------------- agents

def test_search_agent_scores_and_saves(ctx):
    session = object()
    jobs = [make_job(), make_job("Senior AI Engineer", company="B")]
    from jobpilot.agents import search as s
    orig = s.fetch_all
    s.fetch_all = lambda sess, prof, only=None: (jobs, {})
    try:
        out = s.run({"mode": "daily"}, ctx, session=session)
    finally:
        s.fetch_all = orig
    assert [j.company for j in out["matches"]] == ["Acme"]
    assert out["matches"][0].fit_score == 80 and out["matches"][0].is_junior
    assert ctx.store.get_job(jobs[0].key) is not None and not ctx.store.is_new(jobs[0].key)


def test_resume_then_apply_creates_draft_and_sheet_op(ctx):
    j = make_job()
    j.what_they_want = "n8n"
    out = resume.run({"matches": [j], "stats": {}}, ctx)
    assert out["stats"]["tailored"] == 1 and Path(j.resume_path).exists() and j.cover_note
    out = apply.run({"matches": [j], "stats": out["stats"], "sheet_ops": []}, ctx)
    assert j.apply_method == "Email (draft ready)" and j.apply_email == "jobs@acme.io"
    assert "Why us: w1" in j.form_answers and j.outreach_message
    assert out["stats"]["email_drafts"] == 1 and out["sheet_ops"][0]["op"] == "append"
    assert ctx.store.drafts()[0]["to_email"] == "jobs@acme.io"


def test_apply_form_job_has_no_draft(ctx):
    j = make_job(desc="Apply on our careers page. n8n, OpenAI agents.")
    out = apply.run({"matches": [j], "stats": {}}, ctx)
    assert j.apply_method == "Form" and out["stats"]["email_drafts"] == 0 and ctx.store.drafts() == []


def test_sheet_agent_appends_and_updates(ctx):
    j = make_job()
    sheet_agent.run({"sheet_ops": [{"op": "append", "job": j}]}, ctx)
    out = sheet_agent.run({"sheet_ops": [{"op": "update", "key": j.key, "fields": {"Status": "Interview"}}]}, ctx)
    rows = ctx.sheet.rows()
    assert len(rows) == 1 and rows[0]["Status"] == "Interview" and out["stats"]["sheet_rows_updated"] == 1


def test_approve_sends_only_when_approved(ctx):
    a, b = make_job(company="A"), make_job(company="B")
    for j in (a, b):
        cv = ctx.settings.output_dir / f"{j.company}.docx"
        cv.parent.mkdir(parents=True, exist_ok=True)
        cv.write_bytes(b"x")
        ctx.store.save_draft(j.key, f"hr@{j.company}.com", f"Apply {j.company}", "body", str(cv))
    answers = iter(["e", "s", "k"])
    ctx.input_fn = lambda prompt: next(answers)
    out = approve.run({"sheet_ops": []}, ctx, editor=lambda text: text + " (edited)")
    assert len(FakeSMTP.sent) == 1 and FakeSMTP.sent[0]["To"] == "hr@A.com"
    assert FakeSMTP.sent[0].get_body().get_content().strip().endswith("(edited)")
    assert [op["fields"]["Status"] for op in out["sheet_ops"]] == ["Applied (email sent)", "Ready to apply"]
    assert ctx.store.drafts() == []


def test_approve_quit_sends_nothing(ctx):
    j = make_job()
    ctx.store.save_draft(j.key, "hr@x.com", "s", "b", "/nope.docx")
    ctx.input_fn = lambda prompt: "q"
    approve.run({}, ctx)
    assert FakeSMTP.sent == [] and len(ctx.store.drafts()) == 1


def test_prep_agent_emails_pack_once(ctx):
    j = make_job()
    ctx.store.save_job(j)
    ctx.sheet.append([j])
    ctx.sheet.update(j.key, {"Status": "Interview"})
    out = prep.run({"sheet_ops": []}, ctx)
    assert len(FakeSMTP.sent) == 1 and "Interview prep" in FakeSMTP.sent[0]["Subject"]
    body = FakeSMTP.sent[0].get_content()
    assert "LIKELY QUESTIONS" in body and "Tell me about SupportPilot" in body
    sheet_agent.run(out, ctx)
    assert ctx.sheet.rows()[0]["Prep sent"].endswith("(sent)")
    assert prep.run({"sheet_ops": []}, ctx) == {}  # not sent twice


def test_prep_skips_rows_without_interview(ctx):
    rows = [{"Status": "Applied", "Prep sent": "", "Job ID": "1"},
            {"Status": "Interview (round 2)", "Prep sent": "", "Job ID": "2"},
            {"Status": "Interview", "Prep sent": "2026-12-01", "Job ID": "3"}]
    assert [r["Job ID"] for r in prep.due_rows(rows)] == ["2"]


def test_notify_digest(ctx):
    j = make_job()
    j.fit_score, j.is_junior = 81, True
    notify.run({"matches": [j], "stats": {"tailored": 1}, "notes": []}, ctx)
    msg = FakeSMTP.sent[0]
    assert "1 new matches" in msg["Subject"] and "(junior)" in msg.get_content()


# ---------------------------------------------------------------- graph (needs real langgraph; runs in CI)

def test_graph_daily_flow_end_to_end(ctx):
    pytest.importorskip("langgraph")
    from jobpilot.agents import search as s
    from jobpilot.graph import build_graph

    orig = s.fetch_all
    s.fetch_all = lambda sess, prof, only=None: ([make_job()], {})
    try:
        final = build_graph(ctx).invoke({"mode": "daily", "sheet_ops": [], "notes": []})
    finally:
        s.fetch_all = orig
    assert final["stats"]["matches"] == 1 and final["stats"]["sheet_rows_added"] == 1
    assert ctx.sheet.rows()[0]["Status"] == "Email ready for approval"
    assert any("1 new matches" in m["Subject"] for m in FakeSMTP.sent)  # digest


def test_graph_dry_run_stops_after_search(ctx):
    pytest.importorskip("langgraph")
    from jobpilot.agents import search as s
    from jobpilot.graph import build_graph

    orig = s.fetch_all
    s.fetch_all = lambda sess, prof, only=None: ([make_job()], {})
    try:
        build_graph(ctx).invoke({"mode": "daily", "dry_run": True})
    finally:
        s.fetch_all = orig
    assert ctx.sheet.rows() == [] and ctx.llm.calls == 0


def test_graph_approve_and_prep_modes(ctx):
    pytest.importorskip("langgraph")
    from jobpilot.graph import build_graph

    g = build_graph(ctx)
    ctx.input_fn = lambda p: "q"
    g.invoke({"mode": "approve"})   # no drafts: nothing happens
    g.invoke({"mode": "prep"})      # no interviews: nothing happens
    assert FakeSMTP.sent == []
    with pytest.raises(Exception):
        g.invoke({"mode": "nope"})
