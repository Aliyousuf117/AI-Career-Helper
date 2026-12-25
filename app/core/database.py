"""Async SQLAlchemy engine + session factory.

Supports SQLite (dev / tests) and PostgreSQL (production) through the
`DATABASE_URL` setting. The `get_db` dependency yields one session per request.
Set `DB_POOL=false` on serverless hosts (see `build_engine`).
"""

from __future__ import annotations

import ssl
import uuid
from collections.abc import AsyncIterator
from typing import Any

import certifi
from sqlalchemy import event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool, StaticPool

from app.core.config import PROJECT_ROOT, get_settings


def _postgres(url: str, pool: bool) -> tuple[URL, dict[str, Any]]:
    """Address and engine options for asyncpg, which doesn't know libpq's URL parameters."""
    address = make_url(url)
    connect_args: dict[str, Any] = {}
    sslmode = address.query.get("sslmode")
    if sslmode in ("require", "verify-ca", "verify-full"):
        # Encrypted and with the server's certificate checked. That check also stands in for
        # `channel_binding`, which asyncpg can't do.
        connect_args["ssl"] = ssl.create_default_context(cafile=certifi.where())
    elif sslmode:
        connect_args["ssl"] = sslmode
    address = address.difference_update_query(["sslmode", "channel_binding"])
    if pool:
        return address, {"connect_args": connect_args, "pool_pre_ping": True}
    # Behind a transaction-mode pooler the next statement may reach another server session,
    # so nothing prepared is reused and names never collide.
    connect_args |= {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4().hex}__",
    }
    return address, {"connect_args": connect_args, "poolclass": NullPool}


def build_engine(url: str, *, pool: bool = True) -> AsyncEngine:
    """Create an async engine, normalising sqlite paths, PostgreSQL options and pooling."""
    if url.startswith("postgresql"):
        address, options = _postgres(url, pool)
        return create_async_engine(address, **options)
    kwargs: dict[str, Any] = {"echo": False}
    if url.startswith("sqlite"):
        # Make relative sqlite paths resolve from the project root regardless of CWD.
        if ":///./" in url:
            rel = url.split(":///./", 1)[1]
            abs_path = (PROJECT_ROOT / rel).resolve()
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            url = f"sqlite+aiosqlite:///{abs_path.as_posix()}"
        if url.endswith(":memory:") or url.rstrip("/").endswith("sqlite+aiosqlite:"):
            # In-memory DB must share a single connection across sessions.
            kwargs["poolclass"] = StaticPool
        kwargs["connect_args"] = {"check_same_thread": False}
    eng = create_async_engine(url, **kwargs)
    if url.startswith("sqlite"):
        # SQLite ignores ON DELETE CASCADE unless foreign keys are switched on per connection.
        @event.listens_for(eng.sync_engine, "connect")
        def _enable_fk(dbapi_conn: Any, _record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


engine: AsyncEngine = build_engine(get_settings().database_url, pool=get_settings().db_pool)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one DB session per request, rolled back on error."""
    async with SessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def create_all_tables() -> None:
    """Create all tables (dev convenience; production uses Alembic)."""
    from app.models import Base  # imported here to avoid import cycles

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
