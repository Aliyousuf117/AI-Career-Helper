"""Background jobs (APScheduler): reminders and deadline checks every SCHEDULER_INTERVAL_MINUTES.

Runs inside the web process. With several workers, each would run the checks; that's safe
(notifications are de-duplicated) but wasteful, so set SCHEDULER_ENABLED=false on all but one.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services import notifications

logger = logging.getLogger(__name__)
_scheduler: "AsyncIOScheduler | None" = None


async def reminder_job() -> None:
    try:
        async with SessionLocal() as db:
            created = await notifications.run_checks(db)
        if created:
            logger.info("scheduler: %d reminder(s) created", created)
    except Exception:  # a failed run must not stop future runs
        logger.exception("scheduler: reminder job failed")


def start() -> None:
    global _scheduler
    settings = get_settings()
    if not settings.scheduler_enabled or _scheduler is not None:
        return
    from apscheduler.schedulers.asyncio import AsyncIOScheduler  # noqa: PLC0415
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(
        reminder_job,
        "interval",
        minutes=settings.scheduler_interval_minutes,
        id="reminders",
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(UTC) + timedelta(seconds=30),  # first check soon after start
    )
    _scheduler.start()
    logger.info("scheduler started (every %d min)", settings.scheduler_interval_minutes)


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
