"""Loads settings from profile.toml (what to search) and environment variables (secrets)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Profile:
    search_terms: list[str]
    jobicy_tags: list[str]
    must_match_any: list[str]
    exclude_title_words: list[str]
    exclude_location_words: list[str]
    min_core_terms_in_description: int = 3
    work_type: str = "both"                      # "both", "fulltime" or "freelance"
    junior_title_words: list[str] = field(default_factory=list)
    freelance_words: list[str] = field(default_factory=list)
    drop_region_locked: bool = False
    max_age_days: float = 3
    min_fit_score: int = 60
    max_tailored_per_run: int = 15
    himalayas_seniority: list[str] = field(default_factory=lambda: ["Entry-level", "Mid-level"])
    ats_companies: dict[str, list[str]] = field(default_factory=dict)


def resume_path() -> Path:
    """Your real resume (private, git-ignored) if present, else the public example."""
    real = ROOT / "master_resume.json"
    return real if real.exists() else ROOT / "master_resume.example.json"


def load_profile(path: Path | None = None) -> Profile:
    path = path or ROOT / "profile.toml"
    with open(path, "rb") as f:
        return Profile(**tomllib.load(f))


@dataclass
class Settings:
    openai_api_key: str | None
    openai_model: str
    google_sheet_id: str | None
    google_credentials_file: str | None
    output_dir: Path
    db_path: Path
    gmail_address: str | None = None
    gmail_app_password: str | None = None
    notify_email: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv(ROOT / ".env")
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            google_sheet_id=os.getenv("GOOGLE_SHEET_ID"),
            google_credentials_file=os.getenv("GOOGLE_CREDENTIALS_FILE", str(ROOT / "google-credentials.json")),
            output_dir=Path(os.getenv("OUTPUT_DIR", ROOT / "output")),
            db_path=Path(os.getenv("DB_PATH", ROOT / "data" / "jobpilot.db")),
            gmail_address=os.getenv("GMAIL_ADDRESS") or None,
            gmail_app_password=(os.getenv("GMAIL_APP_PASSWORD") or "").replace(" ", "") or None,
            notify_email=os.getenv("NOTIFY_EMAIL") or os.getenv("GMAIL_ADDRESS") or None,
        )


def _load_dotenv(path: Path) -> None:
    """Tiny .env reader so we don't need python-dotenv. Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
