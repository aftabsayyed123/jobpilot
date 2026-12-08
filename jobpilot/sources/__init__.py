"""Job sources. Each module exposes `fetch(session, profile) -> list[Job]`.

Only public, documented APIs and RSS feeds are used. LinkedIn, Indeed and
Glassdoor are deliberately NOT scraped: their terms forbid it and accounts get
banned. Use their own job alerts for those and paste interesting links into the
sheet by hand.
"""
from . import arbeitnow, ats_boards, hn_hiring, himalayas, jobicy, remoteok, remotive, weworkremotely

ALL_SOURCES = {
    "himalayas": himalayas.fetch,
    "remoteok": remoteok.fetch,
    "remotive": remotive.fetch,
    "jobicy": jobicy.fetch,
    "arbeitnow": arbeitnow.fetch,
    "weworkremotely": weworkremotely.fetch,
    "hn_hiring": hn_hiring.fetch,
    "ats_boards": ats_boards.fetch,
}
