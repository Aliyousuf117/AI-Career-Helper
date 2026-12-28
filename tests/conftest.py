"""Shared pytest fixtures.

Environment variables are set *before* any `app` import so the cached settings
and the engine use an in-memory SQLite database. To run the same tests on PostgreSQL, as the
live site does, set TEST_DATABASE_URL to an empty scratch database (every table is dropped).
"""

from __future__ import annotations

import os

os.environ["APP_ENV"] = "test"
os.environ["DEBUG"] = "false"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ["DB_POOL"] = "false"  # each test has its own event loop, so no shared connections
os.environ["AUTO_MIGRATE"] = "false"
os.environ["UPLOAD_STORAGE"] = "disk"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["CAREER_OPEN"] = "jobs,applications,cv,outreach,agent"
os.environ["COACH_ENABLED"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["LINKEDIN_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["LLM_PROVIDER"] = "anthropic"
# Keys saved in .env for the real site must never be used (or paid for) by a test.
for _key in ("TAVILY_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY", "RAPIDAPI_KEY"):
    os.environ[_key] = ""

from collections.abc import AsyncIterator  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.rate_limit import reset_rate_limits  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

_tables_ready = False


@pytest.fixture(autouse=True)
async def _fresh_db() -> AsyncIterator[None]:
    """Empty tables for every test, and reset rate limits."""
    global _tables_ready
    async with engine.begin() as conn:
        if _tables_ready and conn.dialect.name == "postgresql":  # much faster than recreating
            deletes = (f'DELETE FROM "{t.name}";' for t in reversed(Base.metadata.sorted_tables))
            await conn.execute(text(f"DO $$ BEGIN {' '.join(deletes)} END $$"))
        else:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
            _tables_ready = True
    reset_rate_limits()
    yield


@pytest.fixture(autouse=True)
def _tmp_uploads(tmp_path, monkeypatch):
    """Uploaded files go to a per-test temp dir, never the real uploads/ folder."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path / "uploads")
    return tmp_path / "uploads"


@pytest.fixture
def career_on(monkeypatch):
    """Every part of the Career section open (CAREER_OPEN=all)."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "career_open", "all")


@pytest.fixture
def coach_on(monkeypatch):
    """The learning coach switched on (COACH_ENABLED=true)."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "coach_enabled", True)


@pytest.fixture
async def seeded(db):
    """The skill taxonomy (skills, roles, requirements) loaded into the test DB."""
    from scripts.seed import seed_taxonomy

    await seed_taxonomy(db)
    return db


@pytest.fixture
async def db():
    async with SessionLocal() as session:
        yield session


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def register(
    client: httpx.AsyncClient, email: str = "sara@example.com", password: str = "s3cret-pass"
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Sara Ali", "accept_terms": True},
    )


@pytest.fixture
async def auth_client(client: httpx.AsyncClient) -> httpx.AsyncClient:
    """A client that is registered, logged in (cookies set) and past setup, so /dashboard opens."""
    resp = await register(client)
    assert resp.status_code == 201, resp.text
    await client.post("/welcome/skip")
    return client
