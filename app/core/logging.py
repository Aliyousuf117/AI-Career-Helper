"""Logging configuration: one place to set format and level."""

from __future__ import annotations

import logging
import sys

from app.core.config import get_settings


def setup_logging() -> None:
    settings = get_settings()
    level = logging.DEBUG if settings.debug else logging.INFO
    # Windows consoles (cp1252) can't print e.g. Arabic paths; escape instead of crashing.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        stream=sys.stdout,
        force=True,
    )
    # Quieten noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # httpcore logs every response header (incl. other sites' cookies) at DEBUG.
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    # aiosqlite logs every statement with its parameters (personal data) at DEBUG.
    logging.getLogger("aiosqlite").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    # APScheduler logs every wake-up at DEBUG.
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
