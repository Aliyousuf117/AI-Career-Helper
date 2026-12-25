"""The permanent database: hosted addresses, updating it on release, files kept inside it.

Runs on SQLite by default and on PostgreSQL with TEST_DATABASE_URL (see conftest.py).
"""

from __future__ import annotations

import asyncio
import json
import os
import ssl
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import _postgres, build_engine
from app.core.database import engine as app_engine
from app.models import AppState, Document, DocumentFile, OERResource, Role, Skill, User
from app.services import db_update, oer
from tests.conftest import register

CV = b"Sara Ali\nPython developer in Muscat\nSkills: Python, SQL, Git\n"
HOSTED = (
    "postgres://ann:p%40ss@ep-a-pooler.example.tech/main?sslmode=require&channel_binding=require"
)


on_postgres = pytest.mark.skipif(
    app_engine.dialect.name != "postgresql",
    reason="needs PostgreSQL's locks and table changes that can be undone",
)


# ---------------------------------------------------------------- the address
def test_a_provider_address_works_as_it_is():
    url = Settings(_env_file=None, database_url=HOSTED).database_url
    assert url.startswith("postgresql+asyncpg://")
    address, options = _postgres(url, pool=False)
    assert address.password == "p@ss" and not address.query  # asyncpg knows neither parameter
    tls = options["connect_args"]["ssl"]
    assert tls.verify_mode == ssl.CERT_REQUIRED and tls.check_hostname
    names = {options["connect_args"]["prepared_statement_name_func"]() for _ in range(3)}
    assert len(names) == 3  # nothing prepared is shared through the provider's pooler


def test_a_database_without_tls_options_keeps_the_normal_pool():
    _, options = _postgres("postgresql+asyncpg://career:career@db:5432/career", pool=True)
    assert options == {"connect_args": {}, "pool_pre_ping": True}


def test_vercel_refuses_a_database_that_would_disappear(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    with pytest.raises(ValueError, match="PostgreSQL") as error:
        Settings(_env_file=None, database_url="sqlite+aiosqlite:////tmp/a.db", secret_key="z" * 20)
    assert "z" * 20 not in str(error.value)  # start-up errors go to the logs
    assert Settings(_env_file=None, database_url=HOSTED).database_url


def test_the_live_settings_come_with_the_code():
    """Vercel's "Redeploy" drops vercel.json's `env`, so every start must bring its own."""
    root = Path(__file__).resolve().parents[1]
    assert "env" not in json.loads((root / "vercel.json").read_text(encoding="utf-8"))
    code = (
        "import runpy; runpy.run_path('api/index.py');"
        "from app.core.config import get_settings; s = get_settings();"
        "print(s.app_env, s.auto_migrate, s.db_pool, s.upload_storage, s.max_upload_mb,"
        " s.auto_create_tables, s.scheduler_enabled)"
    )
    names = ("SYSTEMROOT", "PATH", "TEMP", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")
    env = {k: v for k, v in os.environ.items() if k.upper() in names}
    env |= {"VERCEL": "1", "DATABASE_URL": HOSTED, "SECRET_KEY": "z" * 20}
    run = subprocess.run(
        [sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, timeout=60
    )
    assert run.stdout.split() == "production True False database 4 False False".split(), run.stderr


# ---------------------------------------------------------------- updating it
@pytest.fixture
async def empty_engine(tmp_path):
    """An engine on its own database without any tables."""
    if app_engine.dialect.name != "postgresql":
        engine = build_engine(f"sqlite+aiosqlite:///{(tmp_path / 'live.db').as_posix()}")
        yield engine
        await engine.dispose()
        return
    name = f"{app_engine.url.database}_update"
    async with app_engine.connect() as conn:
        admin = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await admin.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await admin.execute(text(f'CREATE DATABASE "{name}"'))
    url = app_engine.url.set(database=name).render_as_string(hide_password=False)
    yield build_engine(url, pool=False)
    async with app_engine.connect() as conn:
        admin = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await admin.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


async def _count(engine, model) -> int:
    async with AsyncSession(engine) as db:
        return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_an_empty_database_gets_tables_and_lists_once(empty_engine):
    assert await db_update.update_database(empty_engine) is True
    assert await _count(empty_engine, Skill) >= 30 and await _count(empty_engine, Role) >= 10
    assert await _count(empty_engine, OERResource) >= 100
    assert await db_update.update_database(empty_engine) is False  # the next server only looks


async def test_a_new_release_refreshes_the_lists_and_keeps_accounts(empty_engine):
    await db_update.update_database(empty_engine)
    async with AsyncSession(empty_engine) as db:
        db.add(User(email="kept@example.com", password_hash="x"))
        await db.execute(delete(Role).where(Role.key == "data_analyst"))
        await db.merge(AppState(key=db_update.RELEASE_KEY, value="an earlier release"))
        await db.commit()
    roles = await _count(empty_engine, Role)
    assert await db_update.update_database(empty_engine) is True
    assert await _count(empty_engine, Role) == roles + 1
    assert await _count(empty_engine, User) == 1


@on_postgres
async def test_a_failed_update_is_not_recorded_and_can_be_repeated(empty_engine, monkeypatch):
    async def _broken(_db):
        raise RuntimeError("stopped half-way")

    with monkeypatch.context() as patch:
        patch.setattr(oer, "sync_catalog", _broken)
        with pytest.raises(RuntimeError):
            await db_update.update_database(empty_engine)
    assert await db_update.update_database(empty_engine) is True
    assert await _count(empty_engine, OERResource) >= 100


async def test_a_rolled_back_release_leaves_a_newer_database_alone(empty_engine):
    await db_update.update_database(empty_engine)
    async with empty_engine.begin() as conn:
        await conn.execute(text("UPDATE alembic_version SET version_num = 'from_the_future'"))
        await conn.execute(text("UPDATE app_state SET value = 'a later release'"))
    assert await db_update.update_database(empty_engine) is False
    async with empty_engine.connect() as conn:
        assert await conn.scalar(text("SELECT value FROM app_state")) == "a later release"


@on_postgres
async def test_servers_starting_together_update_it_once(empty_engine):
    done = await asyncio.gather(*(db_update.update_database(empty_engine) for _ in range(5)))
    assert sorted(done) == [False] * 4 + [True]


# ---------------------------------------------------------------- files inside it
@pytest.fixture
def in_database(monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_storage", "database")


async def _upload(client, name: str = "سيرة ذاتية.txt") -> str:
    resp = await client.post(
        "/documents", files={"file": (name, CV, "text/plain")}, data={"kind": "cv"}
    )
    assert resp.status_code == 303, resp.text
    return resp.headers["location"]


async def test_an_uploaded_file_lives_in_the_database(
    auth_client, seeded, in_database, _tmp_uploads
):
    page = await _upload(auth_client)
    assert not list(_tmp_uploads.rglob("*.txt"))  # nothing depends on this server's disk
    assert "Python" in (await auth_client.get(page)).text  # and it was read
    file = await auth_client.get(f"{page}/file")
    assert file.content == CV
    assert file.headers["content-disposition"].startswith("attachment; filename*=utf-8''%D8%B3")
    assert (await auth_client.post(f"{page}/extract")).status_code == 303  # read again later
    assert await _upload(auth_client) == page  # the same file is kept once
    assert await seeded.scalar(select(func.count()).select_from(DocumentFile)) == 1


async def test_files_leave_with_their_document_and_account(auth_client, client, db, in_database):
    page = await _upload(auth_client)
    assert (await auth_client.delete(page)).status_code == 303
    assert await db.scalar(select(func.count()).select_from(DocumentFile)) == 0
    await _upload(auth_client)
    assert (await auth_client.delete("/settings/account")).status_code < 400
    assert await db.scalar(select(func.count()).select_from(User)) == 0
    assert await db.scalar(select(func.count()).select_from(DocumentFile)) == 0


async def test_nobody_else_can_open_the_file(auth_client, client, in_database):
    page = await _upload(auth_client)
    await client.post("/api/v1/auth/logout")
    client.cookies.clear()
    await register(client, "other@example.com")
    assert (await client.get(f"{page}/file")).status_code == 404


async def test_a_missing_or_outside_file_is_explained(auth_client, db, _tmp_uploads, tmp_path):
    page = await _upload(auth_client)
    doc = (await db.execute(select(Document))).scalar_one()
    secret = tmp_path / "secret.txt"
    secret.write_text("not an upload", encoding="utf-8")
    doc.storage_path = str(secret)  # outside the upload folder: never served
    await db.commit()
    assert (await auth_client.get(f"{page}/file")).status_code == 404
    await auth_client.post(f"{page}/extract")
    assert "no longer stored here" in (await auth_client.get(page)).text


async def test_file_rows_need_their_document(db):
    db.add(DocumentFile(document_id="missing", content=b"x"))
    with pytest.raises(IntegrityError):
        await db.commit()


async def test_health_names_the_database(client):
    data = (await client.get("/api/v1/health")).json()
    assert data["database"] == app_engine.dialect.name
