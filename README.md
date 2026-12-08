# JobPilot

A multi-agent system that runs my remote job search. Built with **LangGraph** and the **OpenAI API**, five agents search worldwide for junior and mid-level AI automation jobs and freelance work, tailor my resume for each match, prepare every application, keep a Google Sheet up to date, and email me an interview prep pack when a company invites me to interview. Email applications are only sent after I approve each one.

```mermaid
flowchart LR
    S{{Supervisor<br/>routes by mode}} -->|daily| A[Search agent<br/>8 sources · filters · AI fit score]
    A --> B[Resume agent<br/>tailored .docx + cover note]
    B --> C[Apply agent<br/>email draft / form answers / outreach]
    C --> D[Interview prep agent<br/>Status = Interview → prep email]
    D --> E[Sheet agent<br/>only writer to Google Sheets]
    E --> F[Daily digest email]
    S -->|approve| H[Approval step<br/>you approve each email] --> E
    S -->|prep| D
```

## The agents
| Agent | What it does |
| --- | --- |
| **Search** | Pulls from Himalayas, Remote OK, Remotive, Jobicy, Arbeitnow, We Work Remotely, Hacker News "Who is hiring?" and startup career pages (Greenhouse, Lever, Ashby). Rule filters (posted ≤ 3 days, junior/mid, relevance, duplicates), then the LLM scores fit 0–100, summarises what the company wants and labels level and freelance. |
| **Resume** | Writes a tailored, ATS-friendly `.docx` and a cover note for each match, using only facts from my resume. Code removes any skill, company or project the model invents. |
| **Apply** | Detects how to apply (email address in the post, or a form). Drafts the application email, a short LinkedIn note and ready answers for common form questions. Email drafts wait for approval; it never sends anything itself. |
| **Sheet** | The only agent that writes to Google Sheets. Other agents queue `append` / `update` requests in the graph state. |
| **Interview prep** | When I set a row's Status to `Interview`, it builds a prep pack (likely questions with answers from my real experience, STAR stories, technical topics, gaps, questions to ask) and emails it to me once. |

**Approval step (human in the loop):** `python -m jobpilot.main approve` shows each email draft. Nothing is sent unless I press `s`; I can also edit, skip or stop.

## Sources
Only public APIs and RSS feeds. LinkedIn, Indeed, Glassdoor, Upwork and Fiverr are not scraped: their terms forbid it. I use their own job alerts for those.

## Truthful by design
`master_resume.json` (git-ignored, personal) is the single source of facts; `master_resume.example.json` shows the format. Every prompt forbids invented experience, and `ai.validate_tailored` enforces it in code. I read every email before it goes out.

## Setup
```bash
bash scripts/first_run.sh                        # venv, packages, tests, free test search
cp master_resume.example.json master_resume.json # then add your details
cp .env.example .env                             # OpenAI key, Sheet id, Gmail app password
```
- **Google Sheet:** create a service account, enable the Sheets API, download its key as `google-credentials.json`, and share the sheet (Editor) with the service account email.
- **Gmail:** turn on 2-Step Verification, create an app password at myaccount.google.com/apppasswords, and put it in `.env`. Without it, emails are saved to `output/outbox/` instead of sent.

## Daily use
```bash
python -m jobpilot.main              # full run (search → resume → apply → prep → sheet → digest)
python -m jobpilot.main approve      # review and send email applications
python -m jobpilot.main prep         # only check for new interviews
python -m jobpilot.main --dry-run    # search + filter only, writes nothing
bash scripts/install_schedule.sh     # run automatically at 07:37 and 19:07 on this Mac
```
The agents run on my Mac, so tailored resumes, drafts and approvals stay together. GitHub Actions runs the 41 tests (with the real LangGraph) on every push.

## Junior roles and freelance work
- Junior, entry-level, graduate and fresher roles are searched for, detected and ranked first.
- Freelance, contract and part-time work is detected and shown in its own column. `work_type` in `profile.toml`: `"both"`, `"fulltime"` or `"freelance"`.

## Tuning
`profile.toml`: search terms, excluded title words, junior and freelance keywords, work type, location rules, max age, minimum fit score, startup career pages to watch.

## Cost
gpt-4o-mini, about 3 calls per new match (fit, resume, application pack) plus one per interview: typically a few US cents a day.
