"""The five JobPilot agents (plus the approval step and the daily digest).

    search       finds jobs and freelance clients, scores fit with the LLM
    resume       writes a tailored resume and cover note per match
    apply        prepares applications; queues email drafts for your approval
    sheet_agent  the only writer to the Google Sheet
    prep         emails you an interview prep pack when Status = Interview
    approve      human-in-the-loop step that sends the drafts you approve
    notify       daily digest email
"""
from . import apply, approve, notify, prep, resume, search, sheet_agent  # noqa: F401
