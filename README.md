# JobPilot

Daily remote job search for AI automation roles. JobPilot searches public job boards twice a day, keeps junior and mid-level remote jobs from anywhere in the world posted in the last 3 days (jobs limited to one country are kept and labelled), scores how well each one fits my resume with AI, writes a tailored resume and cover note for the best matches, and logs everything to a Google Sheet.

```mermaid
flowchart LR
    A[Schedule<br/>07:37 + 19:07 IST] --> B[8 job sources]
    B --> C[Rule filters<br/>≤3 days · junior/mid · remote · worldwide]
    C --> D[Skip jobs already seen<br/>SQLite]
    D --> E[AI fit score 0–100<br/>+ what they want]
    E -->|score ≥ 60| F[Tailored resume .docx<br/>+ cover note]
    F --> G[Google Sheet<br/>Status: New match]
    G --> H[I review and apply<br/>update Status]
```

## Sources
| Source | What it covers |
| --- | --- |
| Himalayas, Remote OK, Remotive, Jobicy, We Work Remotely | Large remote-only job boards (official APIs / RSS) |
| Arbeitnow | European tech jobs, remote ones only |
| Hacker News "Who is hiring?" | Monthly thread where startups post |
| Greenhouse / Lever / Ashby | Career pages of startups you list in `profile.toml` |

LinkedIn, Indeed, Glassdoor and Upwork are not scraped: their terms forbid it and accounts get banned. Use their own job alerts for those.

## Why it doesn't click "Apply" for you
Each company's application form is different (custom questions, logins, CAPTCHAs), and auto-submitted applications are often filtered out or get accounts flagged. JobPilot does the slow part (finding, filtering, matching and tailoring) and leaves the final click to you, which takes about 2 minutes per job.

## Truthful tailoring
Your resume lives in `master_resume.json`, which is git-ignored so personal details stay private; `master_resume.example.json` shows the format. The AI may only choose, reorder and rephrase facts from that file. Code in `ai.validate_tailored` removes any skill, company or project the model invents. Always skim a tailored resume before sending it.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add your OpenAI key and Google Sheet id
cp master_resume.example.json master_resume.json   # then add your details
pytest -q                   # 25 offline tests
python -m jobpilot.main --dry-run   # search + filter only, prints the top matches
python -m jobpilot.main             # full run
```

### Google Sheet
1. In Google Cloud Console, create a project, enable the **Google Sheets API**, create a **service account** and download its JSON key as `google-credentials.json`.
2. Create a Google Sheet and share it (Editor) with the service account's email.
3. Put the sheet id in `.env` as `GOOGLE_SHEET_ID`. Without it, results go to `output/jobs.csv`.

### Run it every day
GitHub Actions (`.github/workflows/daily.yml`) runs at 07:37 and 19:07 IST. Add four repository secrets: `OPENAI_API_KEY`, `GOOGLE_SHEET_ID`, `GOOGLE_CREDENTIALS_JSON` (the whole key file) and `MASTER_RESUME_JSON` (your full resume file). Tailored resumes are attached to each run as a downloadable artifact.

On a server instead: `crontab -e` and add
```
7 2,14 * * * cd /home/ubuntu/jobpilot && .venv/bin/python -m jobpilot.main >> logs.txt 2>&1
```

## Junior roles and freelance work
- Junior, entry-level, graduate and fresher roles are detected from the title (and the AI's reading of the posting), searched for explicitly, and ranked first.
- Freelance, contract and part-time work is detected from the job type, title and description, plus an extra contractor search on Himalayas. The sheet shows **Level** and **Freelance / Contract** columns.
- `work_type` in `profile.toml`: `"both"` (default), `"fulltime"` or `"freelance"`.
- Freelance marketplaces (Upwork, Fiverr) are not searched: their terms forbid automated access. Use their own saved-search alerts.

## Tuning
Edit `profile.toml`: search terms, words that exclude a title (e.g. "senior"), junior and freelance keywords, work type, location limits, max age, minimum fit score, startup career pages to watch.

## Cost
About 2 AI calls per new matching job with gpt-4o-mini, typically a few US cents per day.
