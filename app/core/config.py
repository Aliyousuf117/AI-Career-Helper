"""Application settings, loaded from environment variables / `.env`.

All secrets come from the environment. Nothing is hard-coded. Use
`get_settings()` everywhere (cached) rather than instantiating `Settings`.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEV_SECRET_KEY = "dev-only-insecure-secret-change-me"
PLACEHOLDER_SECRETS = {DEV_SECRET_KEY, "change-me-to-a-long-random-string"}  # .env.example

# The parts of the Career section, in menu order: name in CAREER_OPEN -> (page, label).
CAREER_PARTS = {
    "jobs": ("/jobs", "Jobs"),
    "applications": ("/applications", "Applications"),
    "cv": ("/cv", "CV"),
    "outreach": ("/outreach", "Outreach"),
    "linkedin": ("/profile/optimize", "LinkedIn profile"),
    "agent": ("/agent", "Career agent"),
}
# Closed parts are listed with a flag, except these: until opened, the site doesn't mention them.
CAREER_HIDDEN = frozenset({"linkedin", "agent"})
# Open parts that say "Under Development". Only a label: everything in them works.
CAREER_IN_PROGRESS = frozenset({"cv", "outreach", "agent"})


def _names(value: str) -> set[str]:
    return {n.strip().lower() for n in value.split(",") if n.strip()}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,  # a startup error must never print keys or passwords
    )

    # --- App ---
    app_name: str = "AI Career Helper"
    app_env: Literal["development", "production", "test"] = "development"
    debug: bool = True
    base_url: str = "http://localhost:8000"
    secret_key: str = Field(default=DEV_SECRET_KEY, min_length=16)
    token_encryption_key: str = ""  # Fernet key; derived from SECRET_KEY in dev if empty
    auto_create_tables: bool = True

    # --- Sections open for now ---
    # Career parts open to users, separated by commas ("all" for every one); the others stay in
    # the menu, flagged "In future development", or hidden (CAREER_HIDDEN). Names: CAREER_PARTS.
    career_open: str = "jobs,applications,cv,outreach"
    coach_enabled: bool = False  # the chat with the learning coach

    # --- Database ---
    # SQLite for one computer, PostgreSQL for a hosted site. A provider's own
    # `postgres://...?sslmode=require` address works as it is.
    database_url: str = "sqlite+aiosqlite:///./data/dev.db"
    # False on serverless hosts: a connection per request instead of a pool kept in the app,
    # which is also what a transaction-mode pooler (Neon, PgBouncer) needs.
    db_pool: bool = True
    # Update the tables and the built-in lists (skills, roles, library) when a new release
    # starts, for hosts with no release step of their own.
    auto_migrate: bool = False

    # --- Auth ---
    access_token_minutes: int = 60
    refresh_token_days: int = 30  # sliding: renewed whenever the access token is refreshed
    cookie_secure: bool | None = None  # None => secure only when app_env == production

    # --- Claude ---
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"

    # --- Local model via Ollama (no key; data stays on this machine) ---
    llm_provider: Literal["anthropic", "ollama"] = "anthropic"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    ollama_num_ctx: int = 8192  # context window; Ollama's default is too short for the coach
    ollama_timeout_seconds: float = 300.0  # local models are slow on small GPUs

    # --- OAuth providers ---
    google_client_id: str = ""
    google_client_secret: str = ""

    # --- Search / jobs ---
    search_provider: str = "tavily"
    tavily_api_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "gb"  # Adzuna country site (gb, us, de, ca, au, in, ...)
    rapidapi_key: str = ""  # JSearch on RapidAPI
    # Job sources, in order. Key-based ones are skipped without their key. Remotive is opt-in
    # because its terms forbid showing its jobs to collect sign-ups (see integrations/jobs.py).
    job_providers: str = "arbeitnow,adzuna,jsearch"

    # --- Scheduling and registration (Phase 5) ---
    scheduler_enabled: bool = True  # APScheduler reminders/deadline checks (one app process only)
    scheduler_interval_minutes: int = 30
    registration_enabled: bool = True  # Playwright form filling, always after user confirmation
    # Browser for Playwright: "" = bundled Chromium (`playwright install chromium`),
    # or an installed one such as "msedge" / "chrome".
    playwright_channel: str = ""

    # --- Stage checks (Phase 6) ---
    # Unix socket of the isolated code-check container (Docker: no network, no secrets).
    # Empty = run learner code in a local restricted subprocess.
    sandbox_socket: str = ""

    # --- CV export (Phase 8) ---

    # --- Recruiter outreach (Phase 9) ---
    outreach_daily_cap: int = 10  # Gmail sends per rolling 24 hours (attempts count too)
    outreach_follow_up_days: int = 7  # a follow-up *draft* appears after this many days

    # --- Uploads ---
    upload_dir: Path = PROJECT_ROOT / "uploads"
    max_upload_mb: int = 10
    # "database" keeps the files next to the accounts, for hosts without a permanent disk.
    upload_storage: Literal["disk", "database"] = "disk"

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        for scheme in ("postgres://", "postgresql://"):
            if v.startswith(scheme):
                return "postgresql+asyncpg://" + v.removeprefix(scheme)
        return v

    @field_validator("career_open")
    @classmethod
    def _known_career_parts(cls, value: str) -> str:
        if unknown := _names(value) - CAREER_PARTS.keys() - {"all"}:
            raise ValueError(
                f"CAREER_OPEN has unknown parts: {', '.join(sorted(unknown))}. "
                f"Use all, or any of: {', '.join(CAREER_PARTS)}."
            )
        return value

    @field_validator("upload_dir", mode="before")
    @classmethod
    def _abs_upload_dir(cls, v: str | Path) -> Path:
        p = Path(v)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @model_validator(mode="after")
    def _no_dev_secret_in_production(self) -> Settings:
        if self.app_env == "production" and self.secret_key in PLACEHOLDER_SECRETS:
            raise ValueError("Set SECRET_KEY to a long random value before running in production.")
        return self

    @model_validator(mode="after")
    def _no_temporary_database_on_vercel(self) -> Settings:
        # A SQLite file there disappears with the server: better no start than lost accounts.
        if os.environ.get("VERCEL") and self.database_url.startswith("sqlite"):
            raise ValueError("Set DATABASE_URL to a PostgreSQL database before running on Vercel.")
        return self

    # --- Derived helpers ---
    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cookies_secure(self) -> bool:
        return self.is_production if self.cookie_secure is None else self.cookie_secure

    @property
    def career_parts_open(self) -> frozenset[str]:
        names = _names(self.career_open)
        return frozenset(CAREER_PARTS if "all" in names else names & CAREER_PARTS.keys())

    @property
    def career_parts_listed(self) -> frozenset[str]:
        """The parts the site names: the open ones and the ones flagged as in development."""
        return frozenset(CAREER_PARTS) - (CAREER_HIDDEN - self.career_parts_open)

    @property
    def career_parts_in_progress(self) -> frozenset[str]:
        """The open parts that carry the "Under Development" label."""
        return CAREER_IN_PROGRESS & self.career_parts_open

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
