"""In-app reminders and deadline checks (run by the background scheduler, also callable directly).

Each reminder has a dedupe key, so running the checks often never repeats a notification.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models import (
    CalendarEvent,
    JobMatch,
    JobMatchStatus,
    Notification,
    Registration,
    RegistrationStatus,
    Resource,
    ResourceStatus,
    User,
)
from app.models.base import utcnow
from app.services.scheduling import _aware, local_text


async def _add(
    db: AsyncSession, user_id: str, kind: str, key: str, title: str, body: str, link: str
) -> bool:
    exists = await db.execute(
        select(Notification.id).where(
            Notification.user_id == user_id, Notification.dedupe_key == key
        )
    )
    if exists.first():
        return False
    db.add(
        Notification(user_id=user_id, kind=kind, dedupe_key=key, title=title, body=body, link=link)
    )
    try:
        await db.flush()
    except IntegrityError:  # another process wrote it first
        await db.rollback()
        return False
    return True


async def run_checks(db: AsyncSession) -> int:
    """Create due reminders for every user. Returns how many were created."""
    now = utcnow()
    created = 0

    # 1. Calendar sessions starting within the next 24 hours.
    soon = await db.execute(
        select(CalendarEvent).where(
            CalendarEvent.status == "created",
            CalendarEvent.start_at > now,
            CalendarEvent.start_at <= now + timedelta(hours=24),
        )
    )
    for ev in soon.scalars():
        created += await _add(
            db,
            ev.user_id,
            "session_soon",
            f"event:{ev.id}:24h",
            f"Coming up: {ev.title}",
            f"{local_text(_aware(ev.start_at), ev.timezone)} ({ev.timezone})",
            "/schedule",
        )

    # 2. Chosen workshops: registration closing soon, or happening soon but not in the calendar.
    chosen = await db.execute(
        select(Resource).where(
            Resource.kind.in_(["workshop", "event"]),
            Resource.status.in_([ResourceStatus.SELECTED, ResourceStatus.SCHEDULED]),
        )
    )
    for r in chosen.scalars():
        reg = await db.execute(
            select(Registration.id).where(
                Registration.resource_id == r.id,
                Registration.status == RegistrationStatus.SUBMITTED,
            )
        )
        registered = reg.first() is not None
        deadline = _aware(r.registration_deadline) if r.registration_deadline else None
        if deadline and not registered and now < deadline <= now + timedelta(hours=72):
            created += await _add(
                db,
                r.user_id,
                "deadline",
                f"deadline:{r.id}",
                f"Registration closes soon: {r.title}",
                f"Closes {deadline.astimezone(ZoneInfo('UTC')):%d %b %Y} (UTC). "
                "Register or decide to skip it.",
                f"/schedule/workshops/{r.id}",
            )
        start = _aware(r.event_start) if r.event_start else None
        if start and r.status == ResourceStatus.SELECTED and now < start <= now + timedelta(days=7):
            created += await _add(
                db,
                r.user_id,
                "unscheduled",
                f"unscheduled:{r.id}",
                f"Not in your calendar yet: {r.title}",
                f"It's on {start:%d %b %Y}. Confirm the time and add it, "
                "or remove it from your plan.",
                f"/schedule/workshops/{r.id}",
            )

    career = get_settings().career_parts_open
    if "outreach" in career:
        created += await message_follow_ups(db)
    if "applications" in career:
        created += await _application_follow_ups(db, now)
    await db.commit()
    return created


async def message_follow_ups(db: AsyncSession, only_for: User | None = None) -> int:
    """3. Follow-up *drafts* for messages without a reply (never sent automatically). A host
    without the background checks asks for one user's when they open Outreach."""
    from app.services import outreach  # local import: outreach imports this package's peers

    created = 0
    for draft in await outreach.create_due_follow_ups(db, only_for):
        created += await _add(
            db,
            draft.user_id,
            "follow_up",
            f"followup:{draft.id}",
            "Follow-up draft ready" + (f" for {draft.to_email}" if draft.to_email else ""),
            "No reply yet. Review the follow-up, then approve it or discard it.",
            f"/outreach/{draft.id}",
        )
    return created


async def _application_follow_ups(db: AsyncSession, now: datetime) -> int:
    """4. Application tracker: follow-up dates the user set on a job."""
    created = 0
    today = now.date()
    due = await db.execute(
        select(JobMatch)
        .options(selectinload(JobMatch.job))
        .where(
            JobMatch.follow_up_at.is_not(None),
            JobMatch.follow_up_at <= today,
            JobMatch.status.in_(
                [
                    JobMatchStatus.SAVED,
                    JobMatchStatus.CONTACTED,
                    JobMatchStatus.APPLIED,
                    JobMatchStatus.INTERVIEW,
                ]
            ),
        )
    )
    for m in due.scalars():
        created += await _add(
            db,
            m.user_id,
            "follow_up",
            f"match:{m.id}:followup:{m.follow_up_at}",
            f"Follow up: {m.job.title}" + (f" at {m.job.company}" if m.job.company else ""),
            "You planned to follow up on this application today.",
            f"/applications/{m.id}",
        )
    return created


async def unread(db: AsyncSession, user: User, limit: int = 10) -> list[Notification]:
    query = select(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    )
    for part in {"outreach", "applications"} - get_settings().career_parts_open:
        # A reminder that opens a closed Career page waits until that part is open.
        query = query.where(func.coalesce(Notification.link, "").not_like(f"/{part}/%"))
    result = await db.execute(query.order_by(Notification.created_at.desc()).limit(limit))
    return list(result.scalars())


async def mark_read(db: AsyncSession, user: User, notification_id: str | None = None) -> None:
    stmt = select(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)
    )
    if notification_id:
        stmt = stmt.where(Notification.id == notification_id)
    for n in (await db.execute(stmt)).scalars():
        n.read_at = utcnow()
    await db.commit()
