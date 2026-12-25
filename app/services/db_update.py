"""Bring a permanent database up to date when a new release starts (`AUTO_MIGRATE=true`).

A hosted database outlives each release, so its tables (Alembic) and the built-in lists
(skills, roles, open library) have to follow the code. Hosts such as Vercel have no release
step and may start several servers at once, so each server compares one stored fingerprint and
only the first one does the work: on PostgreSQL everything happens in one transaction behind
a lock, and either all of it is saved or nothing is.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from alembic import command
from app.core.config import PROJECT_ROOT
from app.models import AppState
from app.services import oer, taxonomy_service

logger = logging.getLogger(__name__)

RELEASE_KEY = "release"
LOCK_ID = 20_261_225  # any fixed number; only this module takes it


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic").replace("%", "%%"))
    return config


def _release(scripts: ScriptDirectory) -> str:
    """Changes whenever the tables or a built-in list change."""
    digest = hashlib.sha256((scripts.get_current_head() or "").encode())
    for path in (taxonomy_service.TAXONOMY_PATH, oer.CATALOG_PATH):
        digest.update(path.read_bytes())
    return digest.hexdigest()


async def _stored_release(conn: AsyncConnection) -> str | None:
    if not await conn.run_sync(lambda c: inspect(c).has_table(AppState.__tablename__)):
        return None
    stored: str | None = await conn.scalar(
        select(AppState.value).where(AppState.key == RELEASE_KEY)
    )
    return stored


def _is_newer(conn: Connection, scripts: ScriptDirectory) -> bool:
    """True when a later release already updated this database (this one was rolled back)."""
    known = {script.revision for script in scripts.walk_revisions()}
    current = MigrationContext.configure(conn).get_current_revision()
    return current is not None and current not in known


def _upgrade(conn: Connection, config: Config) -> None:
    config.attributes["connection"] = conn
    command.upgrade(config, "head")


async def update_database(engine: AsyncEngine) -> bool:
    """Update tables and built-in lists if this release needs it. Returns True when it did."""
    config = _alembic_config()
    scripts = ScriptDirectory.from_config(config)
    release = await asyncio.to_thread(_release, scripts)
    async with engine.connect() as conn:
        if await _stored_release(conn) == release:
            return False
    async with engine.begin() as conn:
        if conn.dialect.name == "postgresql":  # released by itself when the transaction ends
            await conn.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": LOCK_ID})
        if await _stored_release(conn) == release:  # another server did it while we waited
            return False
        if await conn.run_sync(_is_newer, scripts):
            logger.warning("The database belongs to a newer release; leaving it as it is")
            return False
        await conn.run_sync(_upgrade, config)
        # The loaders commit; savepoints keep those commits inside this one transaction.
        async with AsyncSession(conn, join_transaction_mode="create_savepoint") as db:
            await taxonomy_service.sync_taxonomy(db)
            await oer.sync_catalog(db)
            await db.merge(AppState(key=RELEASE_KEY, value=release))
            await db.commit()
    logger.info("Database updated for this release")
    return True
