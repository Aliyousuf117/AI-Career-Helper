"""Schedule study sessions and workshops (chatbot step 8), always through the Approval Queue.

Flow: the user saves their free times -> we plan exact sessions for the next weeks of the current
stage (around their busy times) -> preview -> the user approves -> events are created in Google
Calendar and shown as added only after Google confirms. Without Google, the same events can be
downloaded as an .ics file and imported by the user.

Times are stored in UTC and planned in the user's IANA time zone (DST handled by zoneinfo).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import crypto
from app.core.config import get_settings
from app.integrations.google_calendar import CalendarError, EventSpec, GoogleCalendar
from app.integrations.ics import build_ics
from app.integrations.oauth import GOOGLE_CALENDAR_SCOPE, provider_enabled
from app.models import (
    ApprovalRequest,
    ApprovalStatus,
    CalendarEvent,
    OAuthAccount,
    Profile,
    Resource,
    ResourceStatus,
    Stage,
    StageStatus,
    User,
)
from app.models.base import utcnow
from app.services import approvals, profile_service
from app.services import roadmap as roadmap_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MIN_SESSION = 30  # minutes
MAX_WEEKS = 4
STUDY_REMINDERS = [("popup", 15)]
WORKSHOP_REMINDERS = [("popup", 60), ("email", 24 * 60)]
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class SchedulingError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------- Preferences ----------
def valid_timezone(name: str | None) -> str:
    name = (name or "").strip()
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise SchedulingError(
            f"“{name or 'empty'}” isn't a known time zone (e.g. Asia/Muscat)."
        ) from exc
    return name


def _hhmm(value: str) -> time:
    m = _HHMM.match((value or "").strip())
    if not m:
        raise SchedulingError("Use 24-hour times like 18:00.")
    return time(int(m.group(1)), int(m.group(2)))


def validate_availability(days: list[int], start: str, end: str, session_minutes: int) -> dict:
    days = sorted({int(d) for d in days if 0 <= int(d) <= 6})
    if not days:
        raise SchedulingError("Choose at least one day you can study.")
    s, e = _hhmm(start), _hhmm(end)
    window = (e.hour * 60 + e.minute) - (s.hour * 60 + s.minute)
    if window < MIN_SESSION:
        raise SchedulingError(
            "Your free window must be at least 30 minutes, and end after it starts."
        )
    if not MIN_SESSION <= session_minutes <= 240:
        raise SchedulingError("Session length must be between 30 and 240 minutes.")
    return {"days": days, "start": start, "end": end, "session_minutes": int(session_minutes)}


async def save_preferences(db: AsyncSession, user: User, timezone: str, availability: dict) -> None:
    profile = await profile_service.get_or_create_profile(db, user)
    profile.timezone = valid_timezone(timezone)
    profile.availability = availability
    await log_action(db, "schedule.preferences_saved", user_id=user.id, entity_type="profile")
    await db.commit()


# ---------- Pure planning ----------
@dataclass
class PlannedSession:
    start: datetime  # UTC
    end: datetime  # UTC
    plan_week: int
    labels: list[str]
    skill_keys: list[str] = field(default_factory=list)


def _subtract(start: datetime, end: datetime, busy: list[tuple[datetime, datetime]]):
    """Free pieces of [start, end) after removing busy intervals."""
    pieces = [(start, end)]
    for bs, be in sorted(busy):
        nxt = []
        for ps, pe in pieces:
            if be <= ps or bs >= pe:
                nxt.append((ps, pe))
                continue
            if bs > ps:
                nxt.append((ps, bs))
            if be < pe:
                nxt.append((be, pe))
        pieces = nxt
    return [(s, e) for s, e in pieces if (e - s) >= timedelta(minutes=MIN_SESSION)]


def plan_sessions(
    *,
    weeks: list[dict[str, Any]],
    availability: dict,
    tz: str,
    first_day: date,
    busy: list[tuple[datetime, datetime]],
    now: datetime,
) -> tuple[list[PlannedSession], list[str]]:
    """Place each plan week's hours into the user's free windows, one calendar week per plan week.

    Returns the sessions and a note for every week whose hours didn't fully fit.
    """
    zone = ZoneInfo(tz)
    start_t, end_t = _hhmm(availability["start"]), _hhmm(availability["end"])
    length = int(availability["session_minutes"])
    cap = int(availability.get("sessions_per_week") or 0)  # 0 = no limit (older preferences)
    sessions: list[PlannedSession] = []
    notes: list[str] = []
    taken = list(busy)
    for i, week in enumerate(weeks):
        queue = [
            {"label": it["label"], "skill": it.get("skill_key"), "left": round(it["hours"] * 60)}
            for it in week.get("items", [])
            if it.get("hours")
        ]
        needed = sum(q["left"] for q in queue)
        placed = count = 0
        for d in range(7):
            day = first_day + timedelta(days=7 * i + d)
            if day.weekday() not in availability["days"] or not queue or (cap and count >= cap):
                continue
            w_start = datetime.combine(day, start_t, zone).astimezone(UTC)
            w_end = datetime.combine(day, end_t, zone).astimezone(UTC)
            for fs, fe in _subtract(max(w_start, now), w_end, taken):
                cursor = fs
                while (
                    queue
                    and (fe - cursor) >= timedelta(minutes=MIN_SESSION)
                    and not (cap and count >= cap)
                ):
                    remaining = sum(q["left"] for q in queue)
                    minutes = min(length, int((fe - cursor).total_seconds() // 60))
                    minutes = max(MIN_SESSION, min(minutes, remaining))
                    if cursor + timedelta(minutes=minutes) > fe:
                        break
                    labels, skills, todo = [], [], minutes
                    while todo > 0 and queue:
                        q = queue[0]
                        use = min(todo, q["left"])
                        if q["label"] not in labels:
                            labels.append(q["label"])
                        if q["skill"] and q["skill"] not in skills:
                            skills.append(q["skill"])
                        q["left"] -= use
                        todo -= use
                        if q["left"] <= 0:
                            queue.pop(0)
                    end = cursor + timedelta(minutes=minutes)
                    sessions.append(PlannedSession(cursor, end, week["week"], labels[:2], skills))
                    taken.append((cursor, end))
                    placed += minutes
                    count += 1
                    cursor = end
        if placed < needed:
            notes.append(
                f"Plan week {week['week']}: only {placed / 60:.1f} of {needed / 60:.1f} hours fit "
                + (
                    f"in your {cap} sessions. Add sessions or make them longer to keep pace."
                    if cap and count >= cap
                    else "in your free times. Add a day or widen your window to keep pace."
                )
            )
    return sessions, notes


def local_text(dt: datetime, tz: str) -> str:
    """'Mon 03 Nov 2026, 18:00' in the given zone (naive values from SQLite are UTC)."""
    local = _aware(dt).astimezone(ZoneInfo(tz))
    return local.strftime("%a %d %b %Y, %H:%M")


def local_hm(dt: datetime, tz: str) -> str:
    return _aware(dt).astimezone(ZoneInfo(tz)).strftime("%H:%M")


# ---------- Google account ----------
async def google_account(db: AsyncSession, user: User) -> OAuthAccount | None:
    result = await db.execute(
        select(OAuthAccount).where(
            OAuthAccount.user_id == user.id, OAuthAccount.provider == "google"
        )
    )
    return result.scalar_one_or_none()


def calendar_status(account: OAuthAccount | None) -> str:
    """not_configured | not_connected | no_scope | ready"""
    if not provider_enabled("google"):
        return "not_configured"
    if account is None:
        return "not_connected"
    if not account.has_scope(GOOGLE_CALENDAR_SCOPE):
        return "no_scope"
    return "ready"


def _calendar_unread(exc: CalendarError) -> None:
    """Google didn't give us the busy times: planning goes on with this app's own events. Users
    don't see a message about it (the owner's choice); the reason is in the server log."""
    logger.warning("Google Calendar busy times not read: %s", exc.message)


def shown_notes(approval: ApprovalRequest) -> list[str]:
    """The notes on a calendar request, without the "couldn't read your Google Calendar" ones that
    requests made before 28 December 2026 still carry."""
    hidden = ("Couldn't read your Google Calendar", "Couldn't check your Google Calendar")
    return [n for n in approval.payload.get("notes") or [] if not n.startswith(hidden)]


def make_provider(db: AsyncSession, account: OAuthAccount) -> GoogleCalendar:
    settings = get_settings()

    async def _save(token: str, expires: datetime | None) -> None:
        account.access_token_enc = crypto.encrypt(token)
        account.token_expires_at = expires
        await db.flush()

    return GoogleCalendar(
        access_token=crypto.decrypt(account.access_token_enc),
        refresh_token=crypto.decrypt(account.refresh_token_enc),
        expires_at=account.access_expires_at,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        on_refresh=_save,
    )


# Tests replace this to inject a fake provider.
provider_factory = make_provider


# ---------- Study sessions ----------
async def _active_stage(db: AsyncSession, user: User) -> Stage:
    roadmap = await roadmap_service.active_roadmap(db, user)
    if roadmap is None:
        raise SchedulingError("Build your roadmap first, then plan study sessions.", 409)
    stage = next((s for s in roadmap.stages if s.status == StageStatus.ACTIVE), None)
    if stage is None:
        raise SchedulingError("There is no open stage to schedule.", 409)
    return stage


async def _own_busy(db: AsyncSession, user: User, start: datetime, end: datetime):
    result = await db.execute(
        select(CalendarEvent.start_at, CalendarEvent.end_at).where(
            CalendarEvent.user_id == user.id,
            CalendarEvent.status.in_(["planned", "created"]),
            CalendarEvent.end_at > start,
            CalendarEvent.start_at < end,
        )
    )
    return [(_aware(s), _aware(e)) for s, e in result.all()]


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def _supersede(db: AsyncSession, user: User, kind: str, key: str | None) -> None:
    """A new preview replaces the previous unapproved one for the same stage/workshop."""
    result = await db.execute(
        select(ApprovalRequest).where(
            ApprovalRequest.user_id == user.id,
            ApprovalRequest.action_type == approvals.CALENDAR,
            ApprovalRequest.status == ApprovalStatus.PENDING,
        )
    )
    for old in result.scalars():
        if old.payload.get("kind") == kind and old.payload.get("key") == key:
            await approvals.reject(db, user, old.id, reason="replaced by a newer plan")
            await _set_events(db, old.id, "cancelled")


async def _set_events(db: AsyncSession, approval_id: str, status: str) -> None:
    result = await db.execute(
        select(CalendarEvent).where(
            CalendarEvent.approval_id == approval_id, CalendarEvent.status == "planned"
        )
    )
    for ev in result.scalars():
        ev.status = status


async def _resources_by_skill(db: AsyncSession, stage: Stage) -> dict[str, Resource]:
    """The resource the user picked per skill (verified links only), for session notes."""
    result = await db.execute(
        select(Resource)
        .where(
            Resource.stage_id == stage.id,
            Resource.status.in_([ResourceStatus.SELECTED, ResourceStatus.SCHEDULED]),
        )
        .order_by(Resource.score.desc())
    )
    picked: dict[str, Resource] = {}
    for r in result.scalars():
        if r.skill_key and r.skill_key not in picked:
            picked[r.skill_key] = r
    return picked


async def next_plan_weeks(db: AsyncSession, user: User, stage: Stage, count: int) -> list[dict]:
    """Plan weeks not scheduled yet (planned or created), in order."""
    result = await db.execute(
        select(CalendarEvent.plan_week).where(
            CalendarEvent.user_id == user.id,
            CalendarEvent.stage_id == stage.id,
            CalendarEvent.kind == "study",
            CalendarEvent.status.in_(["created"]),
        )
    )
    done = {w for (w,) in result.all() if w is not None}
    return [w for w in stage.weekly_plan if w["week"] not in done][:count]


async def preview_study(db: AsyncSession, user: User, weeks_count: int) -> ApprovalRequest:
    profile = await profile_service.get_or_create_profile(db, user)
    if not profile.timezone or not profile.availability:
        raise SchedulingError("Save your time zone and free times first.")
    if not 1 <= weeks_count <= MAX_WEEKS:
        raise SchedulingError(f"Plan between 1 and {MAX_WEEKS} weeks at a time.")
    stage = await _active_stage(db, user)
    await _supersede(db, user, "study", stage.id)
    weeks = await next_plan_weeks(db, user, stage, weeks_count)
    if not weeks:
        raise SchedulingError("Every week of this stage is already in your calendar.", 409)

    tz = profile.timezone
    now = utcnow()
    first_day = (now.astimezone(ZoneInfo(tz)) + timedelta(days=1)).date()
    window_start = datetime.combine(first_day, time(0), ZoneInfo(tz)).astimezone(UTC)
    window_end = window_start + timedelta(days=7 * len(weeks) + 1)
    busy = await _own_busy(db, user, window_start, window_end)
    notes: list[str] = []
    account = await google_account(db, user)
    if calendar_status(account) == "ready" and account is not None:
        try:
            busy += await provider_factory(db, account).busy(window_start, window_end)
        except CalendarError as exc:
            _calendar_unread(exc)
    sessions, shortfalls = plan_sessions(
        weeks=weeks,
        availability=profile.availability,
        tz=tz,
        first_day=first_day,
        busy=busy,
        now=now,
    )
    notes += shortfalls
    if not sessions:
        raise SchedulingError("No free time fits in the next weeks. Add days or widen your window.")

    picked = await _resources_by_skill(db, stage)
    approval = await approvals.create(
        db,
        user,
        approvals.CALENDAR,
        title=f"Add {len(sessions)} study sessions for “{stage.name}” to your calendar",
        preview="",
        payload={"kind": "study", "key": stage.id, "timezone": tz, "notes": notes},
    )
    lines = []
    for s in sessions:
        res = [picked[k] for k in s.skill_keys if k in picked]
        desc = [f"Stage {stage.order}: {stage.name}", "Focus: " + "; ".join(s.labels)]
        desc += [f"Resource: {r.title} - {r.url}" for r in res]
        desc.append("Planned with AI Career Helper. Move or delete it any time.")
        db.add(
            CalendarEvent(
                user_id=user.id,
                stage_id=stage.id,
                approval_id=approval.id,
                kind="study",
                plan_week=s.plan_week,
                timezone=tz,
                title=f"Study: {s.labels[0]}"[:300],
                description="\n".join(desc),
                start_at=s.start,
                end_at=s.end,
                reminders_minutes=[m for _, m in STUDY_REMINDERS],
                resource_id=res[0].id if res else None,
            )
        )
        lines.append(f"{local_text(s.start, tz)}–{local_hm(s.end, tz)}  Study: {s.labels[0]}")
    approval.preview = "\n".join(lines)
    await db.commit()
    return approval


# ---------- Workshops ----------
def workshop_times(day: date, start: str, minutes: int, tz: str) -> tuple[datetime, datetime]:
    tz = valid_timezone(tz)
    if not 15 <= minutes <= 12 * 60:
        raise SchedulingError("Duration must be between 15 minutes and 12 hours.")
    begin = datetime.combine(day, _hhmm(start), ZoneInfo(tz)).astimezone(UTC)
    if begin <= utcnow():
        raise SchedulingError("That time has already passed.")
    return begin, begin + timedelta(minutes=minutes)


async def preview_workshop(
    db: AsyncSession, user: User, resource: Resource, day: date, start: str, minutes: int, tz: str
) -> ApprovalRequest:
    if resource.kind not in ("workshop", "event"):
        raise SchedulingError("Only workshops and events have a fixed time to schedule.")
    begin, end = workshop_times(day, start, minutes, tz)
    await _supersede(db, user, "workshop", resource.id)
    conflicts = await _own_busy(db, user, begin, end)
    notes = []
    account = await google_account(db, user)
    if calendar_status(account) == "ready" and account is not None:
        try:
            conflicts += await provider_factory(db, account).busy(begin, end)
        except CalendarError as exc:
            _calendar_unread(exc)
    if conflicts:
        notes.append(f"This overlaps {len(conflicts)} other event(s) in your calendar.")
    approval = await approvals.create(
        db,
        user,
        approvals.CALENDAR,
        title=f"Add the workshop “{resource.title[:120]}” to your calendar",
        preview=f"{local_text(begin, tz)}–{local_hm(end, tz)} ({tz})\n{resource.url}",
        payload={"kind": "workshop", "key": resource.id, "timezone": tz, "notes": notes},
    )
    db.add(
        CalendarEvent(
            user_id=user.id,
            resource_id=resource.id,
            stage_id=resource.stage_id,
            approval_id=approval.id,
            kind="workshop",
            timezone=tz,
            title=f"Workshop: {resource.title}"[:300],
            description=(
                f"{resource.title}\n{resource.url}\n"
                f"Time confirmed by you ({tz}). Check the event page for the joining link."
            ),
            start_at=begin,
            end_at=end,
            reminders_minutes=[m for _, m in WORKSHOP_REMINDERS],
        )
    )
    await db.commit()
    return approval


# ---------- Approve / decline / export ----------
async def events_for(db: AsyncSession, approval_id: str) -> list[CalendarEvent]:
    result = await db.execute(
        select(CalendarEvent)
        .where(CalendarEvent.approval_id == approval_id)
        .order_by(CalendarEvent.start_at)
    )
    return list(result.scalars())


def to_spec(ev: CalendarEvent) -> EventSpec:
    reminders = STUDY_REMINDERS if ev.kind == "study" else WORKSHOP_REMINDERS
    return EventSpec(
        id=ev.id.replace("-", ""),
        summary=ev.title,
        description=ev.description or "",
        start=_aware(ev.start_at),
        end=_aware(ev.end_at),
        timezone=ev.timezone,
        reminders=list(reminders),
        source_url=f"{get_settings().base_url}/schedule",
    )


async def approve(db: AsyncSession, user: User, approval_id: str) -> ApprovalRequest:
    """Create the approved events in Google Calendar; success only for events Google confirmed."""
    approval = await approvals.get(db, user, approval_id)
    if approval is None or approval.action_type != approvals.CALENDAR:
        raise SchedulingError("Approval request not found.", 404)
    account = await google_account(db, user)
    if calendar_status(account) != "ready" or account is None:
        raise SchedulingError(
            "Connect Google Calendar first, or download the calendar file instead.", 409
        )
    approval = await approvals.claim(db, user, approval_id, allow_retry=True)
    provider = provider_factory(db, account)
    events = [e for e in await events_for(db, approval.id) if e.status in ("planned", "failed")]
    created = failed = 0
    stop_error: str | None = None
    for ev in events:
        if stop_error:
            break
        try:
            done = await provider.create(to_spec(ev))
        except CalendarError as exc:
            ev.status, ev.error = "failed", exc.message
            failed += 1
            if exc.reconnect:
                stop_error = exc.message
            continue
        ev.status, ev.error = "created", None
        ev.provider_event_id, ev.html_link = done.id, done.html_link
        created += 1
        if ev.kind == "workshop" and ev.resource_id:
            res = await db.get(Resource, ev.resource_id)
            if res is not None and res.status in (
                ResourceStatus.SUGGESTED,
                ResourceStatus.SELECTED,
            ):
                res.status = ResourceStatus.SCHEDULED
    all_events = await events_for(db, approval.id)
    total_created = sum(1 for e in all_events if e.status == "created")
    ok = total_created == len(all_events)
    await log_action(
        db,
        "calendar.events_created" if ok else "calendar.events_failed",
        user_id=user.id,
        entity_type="approval",
        entity_id=approval.id,
        details={"created": created, "failed": failed},
    )
    await approvals.finish(
        db,
        approval,
        ok=ok,
        result={"created": total_created, "total": len(all_events)},
        error=None
        if ok
        else (stop_error or f"{len(all_events) - total_created} event(s) weren't created."),
    )
    return approval


async def decline(db: AsyncSession, user: User, approval_id: str) -> None:
    approval = await approvals.reject(db, user, approval_id)
    await _set_events(db, approval.id, "cancelled")
    await db.commit()


async def ics_for(db: AsyncSession, user: User, approval_id: str) -> str:
    approval = await approvals.get(db, user, approval_id)
    if approval is None or approval.action_type != approvals.CALENDAR:
        raise SchedulingError("Approval request not found.", 404)
    events = [e for e in await events_for(db, approval.id) if e.status != "cancelled"]
    await log_action(
        db,
        "calendar.ics_downloaded",
        user_id=user.id,
        entity_type="approval",
        entity_id=approval.id,
    )
    await db.commit()
    return build_ics(to_spec(e) for e in events)


async def upcoming(db: AsyncSession, user: User, days: int = 21) -> list[CalendarEvent]:
    now = utcnow()
    result = await db.execute(
        select(CalendarEvent)
        .where(
            CalendarEvent.user_id == user.id,
            CalendarEvent.status == "created",
            CalendarEvent.end_at > now,
            CalendarEvent.start_at < now + timedelta(days=days),
        )
        .order_by(CalendarEvent.start_at)
        .limit(40)
    )
    return list(result.scalars())


@dataclass
class WeekItem:
    kind: str  # "study" | "workshop" | "busy"
    start: str  # local "HH:MM"
    end: str
    title: str
    status: str = ""  # "created" (in the calendar) | "planned" (waiting for approval)
    link: str | None = None


async def week_view(
    db: AsyncSession, user: User, profile: Profile, week_of: date | None, today: date
) -> dict[str, Any]:
    """One week (Mon-Sun, in the user's time zone) for the website's calendar view.

    Shows the free-time windows, the study sessions and workshops the app planned (approved
    or waiting for approval) and, when Google Calendar is connected, the person's busy times
    there. Busy times that are our own events are not shown twice.
    """
    tz = profile.timezone or "UTC"
    zone = ZoneInfo(tz)
    anchor = week_of or today
    monday = anchor - timedelta(days=anchor.weekday())
    start = datetime.combine(monday, time(0), zone)
    end = start + timedelta(days=7)
    events = list(
        (
            await db.execute(
                select(CalendarEvent)
                .where(
                    CalendarEvent.user_id == user.id,
                    CalendarEvent.status.in_(["planned", "created"]),
                    CalendarEvent.end_at > start.astimezone(UTC),
                    CalendarEvent.start_at < end.astimezone(UTC),
                )
                .order_by(CalendarEvent.start_at)
            )
        ).scalars()
    )
    account = await google_account(db, user)
    status = calendar_status(account)
    busy: list[tuple[datetime, datetime]] = []
    synced = False
    if status == "ready" and account is not None:
        try:
            busy = await provider_factory(db, account).busy(start, end)
            synced = True
        except CalendarError as exc:
            _calendar_unread(exc)
            if exc.reconnect:  # the saved permission no longer works: offer to connect as usual
                status = "not_connected"
    ours = {(_aware(e.start_at), _aware(e.end_at)) for e in events}
    availability = profile.availability or {}

    def hm(dt: datetime) -> str:
        return _aware(dt).astimezone(zone).strftime("%H:%M")

    days: list[dict[str, Any]] = []
    total = 0
    for i in range(7):
        day = monday + timedelta(days=i)
        items = [
            WeekItem(
                kind="workshop" if e.kind == "workshop" else "study",
                start=hm(e.start_at),
                end=hm(e.end_at),
                title=e.title,
                status=e.status,
                link=e.html_link if e.status == "created" else f"/approvals/{e.approval_id}",
            )
            for e in events
            if _aware(e.start_at).astimezone(zone).date() == day
        ]
        items += [
            WeekItem(kind="busy", start=hm(s), end=hm(e), title="Busy in Google Calendar")
            for s, e in busy
            if (s, e) not in ours and s.astimezone(zone).date() == day
        ]
        items.sort(key=lambda it: it.start)
        total += len(items)
        free = (
            f"{availability['start']}–{availability['end']}"
            if availability and day.weekday() in availability.get("days", [])
            else None
        )
        days.append(
            {"date": day, "name": DAY_NAMES[i], "items": items, "free": free, "today": day == today}
        )
    return {
        "monday": monday,
        "sunday": monday + timedelta(days=6),
        "prev": monday - timedelta(days=7),
        "next": monday + timedelta(days=7),
        "days": days,
        "tz": tz,
        "calendar_status": status,
        "synced": synced,
        "planned": total,
    }


async def selected_workshops(db: AsyncSession, user: User) -> list[Resource]:
    result = await db.execute(
        select(Resource)
        .where(
            Resource.user_id == user.id,
            Resource.kind.in_(["workshop", "event"]),
            Resource.status.in_([ResourceStatus.SELECTED, ResourceStatus.SCHEDULED]),
        )
        .order_by(Resource.event_start.is_(None), Resource.event_start)
    )
    return list(result.scalars())
