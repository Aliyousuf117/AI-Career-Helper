"""Phase 5: session planning, Google Calendar client, .ics, approval gating, reminders."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.api.auth import _safe_next
from app.core import crypto
from app.integrations import google_calendar as gc
from app.integrations.google_calendar import CalendarError, CreatedEvent, EventSpec, GoogleCalendar
from app.integrations.ics import build_ics
from app.models import (
    ApprovalRequest,
    ApprovalStatus,
    CalendarEvent,
    Notification,
    OAuthAccount,
    Resource,
    ResourceStatus,
    Stage,
    User,
)
from app.services import notifications, scheduling
from app.services.scheduling import SchedulingError, plan_sessions, validate_availability

AVAIL = {"days": [0, 2], "start": "18:00", "end": "20:00", "session_minutes": 60}
MONDAY = date(2026, 11, 9)
NOW = datetime(2026, 11, 1, tzinfo=UTC)


def week(n, items):
    return {
        "week": n,
        "hours": sum(h for _, h in items),
        "items": [
            {"kind": "learn", "skill_key": f"s{i}", "label": label, "hours": h}
            for i, (label, h) in enumerate(items)
        ],
    }


# ---------------------------------------------------------------- pure planning
def test_sessions_fill_free_windows_in_the_users_time_zone():
    sessions, notes = plan_sessions(
        weeks=[week(1, [("Python basics", 3), ("Git", 1)])],
        availability=AVAIL,
        tz="Asia/Muscat",
        first_day=MONDAY,
        busy=[],
        now=NOW,
    )
    assert notes == []
    # Mon and Wed, 18:00-20:00 Muscat (UTC+4) = 14:00-16:00 UTC, 60-minute sessions.
    assert [(s.start.isoformat(), s.end.isoformat()) for s in sessions] == [
        ("2026-11-09T14:00:00+00:00", "2026-11-09T15:00:00+00:00"),
        ("2026-11-09T15:00:00+00:00", "2026-11-09T16:00:00+00:00"),
        ("2026-11-11T14:00:00+00:00", "2026-11-11T15:00:00+00:00"),
        ("2026-11-11T15:00:00+00:00", "2026-11-11T16:00:00+00:00"),
    ]
    assert sessions[0].labels == ["Python basics"] and sessions[-1].labels == ["Git"]
    assert {s.plan_week for s in sessions} == {1}


def test_sessions_avoid_busy_time_and_report_shortfall():
    busy = [(datetime(2026, 11, 9, 14, 30, tzinfo=UTC), datetime(2026, 11, 9, 15, 0, tzinfo=UTC))]
    sessions, notes = plan_sessions(
        weeks=[week(3, [("SQL", 5)])],
        availability=AVAIL,
        tz="Asia/Muscat",
        first_day=MONDAY,
        busy=busy,
        now=NOW,
    )
    for s in sessions:
        assert not (s.start < busy[0][1] and s.end > busy[0][0]), "overlaps a busy slot"
    assert sum((s.end - s.start).seconds for s in sessions) / 3600 == 3.5
    assert notes and "3.5 of 5.0 hours" in notes[0]


def test_sessions_follow_daylight_saving_changes():
    # London leaves BST on Sunday 25 Oct 2026: 18:00 local is 17:00 UTC before, 18:00 UTC after.
    avail = {"days": [3], "start": "18:00", "end": "19:00", "session_minutes": 60}
    sessions, _ = plan_sessions(
        weeks=[week(1, [("A", 1)]), week(2, [("B", 1)])],
        availability=avail,
        tz="Europe/London",
        first_day=date(2026, 10, 19),
        busy=[],
        now=datetime(2026, 10, 1, tzinfo=UTC),
    )
    assert [s.start.hour for s in sessions] == [17, 18]


def test_sessions_never_start_in_the_past():
    now = datetime(2026, 11, 9, 14, 30, tzinfo=UTC)  # 18:30 Muscat on the first Monday
    sessions, _ = plan_sessions(
        weeks=[week(1, [("A", 1)])],
        availability=AVAIL,
        tz="Asia/Muscat",
        first_day=MONDAY,
        busy=[],
        now=now,
    )
    assert all(s.start >= now for s in sessions)


@pytest.mark.parametrize(
    ("days", "start", "end", "minutes", "message"),
    [
        ([], "18:00", "20:00", 60, "at least one day"),
        ([1], "20:00", "18:00", 60, "end after it starts"),
        ([1], "7pm", "20:00", 60, "24-hour"),
        ([1], "18:00", "20:00", 10, "between 30 and 240"),
    ],
)
def test_availability_validation(days, start, end, minutes, message):
    with pytest.raises(SchedulingError, match=message):
        validate_availability(days, start, end, minutes)


def test_time_zone_must_be_real():
    assert scheduling.valid_timezone(" Asia/Muscat ") == "Asia/Muscat"
    with pytest.raises(SchedulingError):
        scheduling.valid_timezone("Mars/Olympus")


# ---------------------------------------------------------------- .ics
def test_ics_export_is_valid_and_escaped():
    ev = EventSpec(
        id="abc123",
        summary="Study: SQL, joins; views",
        description="Line one\nLine two " + "x" * 120,
        start=datetime(2026, 11, 9, 14, tzinfo=UTC),
        end=datetime(2026, 11, 9, 15, tzinfo=UTC),
        timezone="Asia/Muscat",
        reminders=[("popup", 15)],
    )
    text = build_ics([ev], now=datetime(2026, 11, 1, tzinfo=UTC))
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "DTSTART:20261109T140000Z" in text and "TRIGGER:-PT15M" in text
    assert "SUMMARY:Study: SQL\\, joins\\; views" in text and "Line one\\nLine two" in text
    assert all(len(line.encode()) <= 75 for line in text.split("\r\n"))


# ---------------------------------------------------------------- Google client
def spec(**kw):
    base = dict(
        id="0123abcd",
        summary="Study",
        description="d",
        start=datetime(2026, 11, 9, 14, tzinfo=UTC),
        end=datetime(2026, 11, 9, 15, tzinfo=UTC),
        timezone="Asia/Muscat",
        reminders=[("popup", 15)],
    )
    return EventSpec(**{**base, **kw})


def client_with(handler, **kw):
    params = dict(
        access_token="old-token",
        refresh_token="refresh-1",
        expires_at=None,
        client_id="cid",
        client_secret="secret",
    )
    return GoogleCalendar(**{**params, **kw}, transport=httpx.MockTransport(handler))


async def test_google_create_sends_local_times_reminders_and_our_id():
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers["authorization"]
        seen["body"] = json.loads(req.content)
        return httpx.Response(
            200, json={"id": "0123abcd", "htmlLink": "https://calendar.google.com/e/1"}
        )

    created = await client_with(handler).create(spec())
    assert created == CreatedEvent("0123abcd", "https://calendar.google.com/e/1")
    body = seen["body"]
    assert seen["auth"] == "Bearer old-token" and body["id"] == "0123abcd"
    assert body["start"] == {"dateTime": "2026-11-09T18:00:00+04:00", "timeZone": "Asia/Muscat"}
    assert body["reminders"] == {
        "useDefault": False,
        "overrides": [{"method": "popup", "minutes": 15}],
    }


async def test_google_create_is_idempotent_on_conflict():
    def handler(req):
        if req.method == "POST":
            return httpx.Response(409, json={"error": "duplicate"})
        assert req.url.path.endswith("/0123abcd")
        return httpx.Response(200, json={"id": "0123abcd", "htmlLink": "L"})

    assert (await client_with(handler).create(spec())).html_link == "L"


async def test_google_refreshes_expired_token_and_saves_it():
    saved = []
    calls = []

    def handler(req):
        calls.append(req.url.host)
        if req.url.host == "oauth2.googleapis.com":
            assert b"refresh_token=refresh-1" in req.content
            return httpx.Response(200, json={"access_token": "new-token", "expires_in": 3600})
        if req.headers["authorization"] == "Bearer old-token":
            return httpx.Response(401)
        return httpx.Response(200, json={"items": []})

    async def on_refresh(token, expires):
        saved.append(token)

    cal = client_with(handler, on_refresh=on_refresh)
    assert await cal.busy(NOW, NOW + timedelta(days=1)) == []
    assert saved == ["new-token"] and calls.count("oauth2.googleapis.com") == 1


async def test_google_errors_ask_to_reconnect_and_never_leak_tokens(monkeypatch):
    def handler(req):
        if req.url.host == "oauth2.googleapis.com":
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(401)

    with pytest.raises(CalendarError) as err:
        await client_with(handler).create(spec())
    assert (
        err.value.reconnect
        and "old-token" not in str(err.value)
        and "refresh-1" not in str(err.value)
    )

    async def no_sleep(_):
        return None

    monkeypatch.setattr(gc.asyncio, "sleep", no_sleep)
    attempts = []

    def flaky(req):
        attempts.append(1)
        return httpx.Response(503) if len(attempts) < 3 else httpx.Response(200, json={"id": "x"})

    assert (await client_with(flaky).create(spec())).id == "x" and len(attempts) == 3


async def test_google_busy_ignores_all_day_cancelled_and_free_events():
    items = [
        {"start": {"date": "2026-11-09"}, "end": {"date": "2026-11-10"}},
        {
            "status": "cancelled",
            "start": {"dateTime": "2026-11-09T10:00:00Z"},
            "end": {"dateTime": "2026-11-09T11:00:00Z"},
        },
        {
            "transparency": "transparent",
            "start": {"dateTime": "2026-11-09T12:00:00Z"},
            "end": {"dateTime": "2026-11-09T13:00:00Z"},
        },
        {
            "start": {"dateTime": "2026-11-09T18:00:00+04:00"},
            "end": {"dateTime": "2026-11-09T19:00:00+04:00"},
        },
    ]
    busy = await client_with(lambda r: httpx.Response(200, json={"items": items})).busy(NOW, NOW)
    assert busy == [(datetime(2026, 11, 9, 14, tzinfo=UTC), datetime(2026, 11, 9, 15, tzinfo=UTC))]


# ---------------------------------------------------------------- flows
class FakeCalendar:
    def __init__(self, fail_on: set[int] | None = None, reconnect: bool = False):
        self.created: dict[str, EventSpec] = {}
        self.calls = 0
        self.fail_on = fail_on or set()
        self.reconnect = reconnect
        self.busy_calls = 0

    async def busy(self, start, end):
        self.busy_calls += 1
        return []

    async def create(self, ev):
        self.calls += 1
        if self.calls in self.fail_on:
            raise CalendarError(
                "Google Calendar didn't respond (HTTP 503).", reconnect=self.reconnect
            )
        self.created[ev.id] = ev
        return CreatedEvent(ev.id, f"https://calendar.google.com/{ev.id}")


@pytest.fixture
def fake_google(monkeypatch):
    cal = FakeCalendar()
    monkeypatch.setattr(scheduling, "provider_enabled", lambda name: True)
    monkeypatch.setattr(scheduling, "provider_factory", lambda db, account: cal)
    return cal


async def connect_google(db, scope=True):
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    db.add(
        OAuthAccount(
            user_id=user.id,
            provider="google",
            provider_user_id="g-1",
            email="sara@gmail.com",
            access_token_enc=crypto.encrypt("tok"),
            refresh_token_enc=crypto.encrypt("ref"),
            scopes="openid email profile"
            + (" https://www.googleapis.com/auth/calendar.events" if scope else ""),
        )
    )
    await db.commit()


async def ready_user(client):
    resp = await client.post(
        "/api/v1/roadmap", json={"role_key": "python_developer", "weekly_hours": 4}
    )
    assert resp.status_code == 201, resp.text
    resp = await client.post(
        "/schedule/preferences",
        data={
            "timezone": "Asia/Muscat",
            "days": ["0", "2", "4"],
            "start": "18:00",
            "end": "20:00",
            "session_minutes": "60",
        },
    )
    assert resp.status_code == 303


async def plan(client, weeks=1):
    resp = await client.post("/schedule/study", data={"weeks": str(weeks)})
    assert resp.status_code == 303, resp.text
    return resp.headers["location"].rsplit("/", 1)[1]


async def test_study_preview_needs_approval_and_ics_works_without_google(auth_client, seeded, db):
    await ready_user(auth_client)
    approval_id = await plan(auth_client, weeks=2)
    page = await auth_client.get(f"/approvals/{approval_id}")
    assert "Nothing has been added to any calendar yet" in page.text and "Waiting" in page.text
    assert "Download .ics file" in page.text and "Approve and add" not in page.text

    events = (
        (await db.execute(select(CalendarEvent).where(CalendarEvent.approval_id == approval_id)))
        .scalars()
        .all()
    )
    assert (
        events
        and {e.status for e in events} == {"planned"}
        and {e.plan_week for e in events} == {1, 2}
    )
    assert sum((e.end_at - e.start_at).seconds for e in events) == 8 * 3600  # 2 weeks x 4 h

    # Approving without Google never pretends to succeed.
    resp = await auth_client.post(f"/approvals/{approval_id}/approve")
    page = await auth_client.get(resp.headers["location"])
    assert "Connect Google Calendar first" in page.text
    assert (await db.get(ApprovalRequest, approval_id)).status == ApprovalStatus.PENDING

    ics = await auth_client.get(f"/approvals/{approval_id}/calendar.ics")
    assert ics.headers["content-type"].startswith("text/calendar")
    assert ics.text.count("BEGIN:VEVENT") == len(events)


async def test_approve_creates_events_once_and_next_plan_continues(
    auth_client, seeded, db, fake_google
):
    await connect_google(db)
    await ready_user(auth_client)
    approval_id = await plan(auth_client)
    assert fake_google.busy_calls == 1  # Google busy times were checked for the preview
    await auth_client.post(f"/approvals/{approval_id}/approve")
    db.expire_all()
    approval = await db.get(ApprovalRequest, approval_id)
    assert approval.status == ApprovalStatus.EXECUTED
    events = (
        (await db.execute(select(CalendarEvent).where(CalendarEvent.approval_id == approval_id)))
        .scalars()
        .all()
    )
    assert {e.status for e in events} == {"created"} and len(fake_google.created) == len(events)
    assert all(e.html_link for e in events)

    # A second click can't run it again.
    resp = await auth_client.post(f"/approvals/{approval_id}/approve")
    assert "already handled" in (await auth_client.get(resp.headers["location"])).text
    assert fake_google.calls == len(events)

    # The next plan starts after the weeks already in the calendar.
    second = await plan(auth_client)
    weeks = {
        e.plan_week
        for e in (
            await db.execute(select(CalendarEvent).where(CalendarEvent.approval_id == second))
        ).scalars()
    }
    assert weeks == {2}


async def test_partial_failure_is_reported_and_retry_adds_only_missing(
    auth_client, seeded, db, fake_google
):
    await connect_google(db)
    await ready_user(auth_client)
    fake_google.fail_on = {2}
    approval_id = await plan(auth_client)
    await auth_client.post(f"/approvals/{approval_id}/approve")
    page = await auth_client.get(f"/approvals/{approval_id}")
    assert "Not added" in page.text and "Try again for the missing events" in page.text
    db.expire_all()
    assert (await db.get(ApprovalRequest, approval_id)).status == ApprovalStatus.FAILED
    total = len(
        (await db.execute(select(CalendarEvent).where(CalendarEvent.approval_id == approval_id)))
        .scalars()
        .all()
    )

    await auth_client.post(f"/approvals/{approval_id}/approve")
    db.expire_all()
    assert (await db.get(ApprovalRequest, approval_id)).status == ApprovalStatus.EXECUTED
    assert len(fake_google.created) == total and fake_google.calls == total + 1


async def test_decline_cancels_and_new_plan_replaces_old_preview(auth_client, seeded, db):
    await ready_user(auth_client)
    first = await plan(auth_client)
    second = await plan(auth_client)  # replaces the first, still unapproved, preview
    assert (await db.get(ApprovalRequest, first)).status == ApprovalStatus.REJECTED
    await auth_client.post(f"/approvals/{second}/decline")
    db.expire_all()
    statuses = {e.status for e in (await db.execute(select(CalendarEvent))).scalars()}
    assert statuses == {"cancelled"}


async def test_requests_do_not_mention_an_unread_google_calendar(
    auth_client, seeded, db, fake_google
):
    """Removed on request, also from requests saved with the message; other notes still show."""

    async def busy(start, end):
        raise CalendarError("Google Calendar isn't switched on for this site yet.")

    fake_google.busy = busy
    await ready_user(auth_client)
    await connect_google(db)
    approval_id = await plan(auth_client)
    page = await auth_client.get(f"/approvals/{approval_id}")
    assert page.status_code == 200 and "switched on for this site yet" not in page.text

    approval = await db.get(ApprovalRequest, approval_id)
    approval.payload = {
        **approval.payload,
        "notes": [
            "Couldn't read your Google Calendar (X) so only this app's events were avoided.",
            "Couldn't check your Google Calendar for clashes (X).",
            "This overlaps 1 other event(s) in your calendar.",
        ],
    }
    await db.commit()
    page = (await auth_client.get(f"/approvals/{approval_id}")).text
    assert "Couldn't" not in page and "This overlaps 1 other event" in page


async def test_expired_requests_cannot_be_approved(auth_client, seeded, db, fake_google):
    await connect_google(db)
    await ready_user(auth_client)
    approval_id = await plan(auth_client)
    approval = await db.get(ApprovalRequest, approval_id)
    approval.created_at = datetime.now(UTC) - timedelta(days=4)
    await db.commit()
    resp = await auth_client.post(f"/approvals/{approval_id}/approve")
    assert "expired" in (await auth_client.get(resp.headers["location"])).text
    assert fake_google.calls == 0


async def test_preferences_are_validated(auth_client):
    resp = await auth_client.post(
        "/schedule/preferences",
        data={
            "timezone": "Nowhere/City",
            "days": ["1"],
            "start": "18:00",
            "end": "20:00",
            "session_minutes": "60",
        },
    )
    assert resp.status_code == 422 and "known time zone" in resp.text


async def test_other_users_cannot_see_or_approve(auth_client, client, seeded, db):
    await ready_user(auth_client)
    approval_id = await plan(auth_client)
    other = httpx.AsyncClient(transport=client._transport, base_url="http://test")
    async with other:
        await other.post(
            "/api/v1/auth/register",
            json={
                "email": "x@example.com",
                "password": "s3cret-pass",
                "full_name": "X",
                "accept_terms": True,
            },
        )
        for method, url in [
            ("GET", f"/approvals/{approval_id}"),
            ("POST", f"/approvals/{approval_id}/approve"),
            ("GET", f"/approvals/{approval_id}/calendar.ics"),
            ("POST", f"/approvals/{approval_id}/decline"),
        ]:
            resp = await other.request(method, url, headers={"accept": "text/html"})
            assert resp.status_code == 404, (method, url)


async def workshop(db, start_in_days=5, status=ResourceStatus.SELECTED, **kw):
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    stage = (await db.execute(select(Stage).order_by(Stage.order))).scalars().first()
    r = Resource(
        user_id=user.id,
        stage_id=stage.id if stage else None,
        skill_key="python.syntax",
        kind="workshop",
        title="Intro to Python workshop",
        platform="Example",
        url="https://events.example.org/python",
        event_start=(datetime.now(UTC) + timedelta(days=start_in_days)).replace(
            hour=0, minute=0, second=0, microsecond=0
        ),
        status=status,
        raw={"source": "search"},
        **kw,
    )
    db.add(r)
    await db.commit()
    return r.id


async def test_workshop_time_is_confirmed_then_added(auth_client, seeded, db, fake_google):
    await connect_google(db)
    await ready_user(auth_client)
    rid = await workshop(db)
    page = await auth_client.get(f"/schedule/workshops/{rid}")
    assert "confirm the start time" in page.text
    day = (datetime.now(UTC) + timedelta(days=5)).date().isoformat()
    past = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    bad = await auth_client.post(
        f"/schedule/workshops/{rid}/calendar",
        data={"day": past, "start": "10:00", "minutes": "90", "timezone": "Europe/London"},
    )
    assert bad.status_code == 400
    resp = await auth_client.post(
        f"/schedule/workshops/{rid}/calendar",
        data={"day": day, "start": "10:00", "minutes": "90", "timezone": "Europe/London"},
    )
    approval_id = resp.headers["location"].rsplit("/", 1)[1]
    await auth_client.post(f"/approvals/{approval_id}/approve")
    db.expire_all()
    ev = (
        await db.execute(select(CalendarEvent).where(CalendarEvent.approval_id == approval_id))
    ).scalar_one()
    assert ev.kind == "workshop" and ev.status == "created" and ev.reminders_minutes == [60, 1440]
    assert (await db.get(Resource, rid)).status == ResourceStatus.SCHEDULED
    spec_ = next(iter(fake_google.created.values()))
    assert spec_.timezone == "Europe/London" and spec_.reminders == [("popup", 60), ("email", 1440)]


async def test_reminders_are_created_once(auth_client, seeded, db):
    await ready_user(auth_client)
    rid = await workshop(
        db, start_in_days=3, registration_deadline=datetime.now(UTC) + timedelta(hours=30)
    )
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    db.add(
        CalendarEvent(
            user_id=user.id,
            kind="study",
            title="Study: SQL",
            timezone="Asia/Muscat",
            start_at=datetime.now(UTC) + timedelta(hours=3),
            end_at=datetime.now(UTC) + timedelta(hours=4),
            status="created",
        )
    )
    await db.commit()
    assert (
        await notifications.run_checks(db) == 3
    )  # session soon, deadline, workshop not in calendar
    assert await notifications.run_checks(db) == 0
    kinds = {n.kind for n in (await db.execute(select(Notification))).scalars()}
    assert kinds == {"session_soon", "deadline", "unscheduled"}
    page = await auth_client.get("/schedule")
    assert "Coming up: Study: SQL" in page.text and f"/schedule/workshops/{rid}" in page.text
    await auth_client.post("/notifications/read", data={"next": "/schedule"})
    assert "Coming up" not in (await auth_client.get("/schedule")).text


def test_safe_next_blocks_offsite_redirects():
    assert _safe_next("/schedule") == "/schedule"
    for bad in (
        "//evil.example",
        "/\\evil.example",
        "https://evil.example",
        "/x\r\nSet-Cookie: a=b",
    ):
        assert _safe_next(bad) == "/dashboard"


async def test_schedule_page_states(auth_client, seeded, db, monkeypatch):
    page = await auth_client.get("/schedule")
    assert page.status_code == 200 and "Save your free times first" in page.text
    assert "isn't set up on this server" in page.text  # no GOOGLE_CLIENT_ID in tests
    monkeypatch.setattr(scheduling, "provider_enabled", lambda name: True)
    await connect_google(db, scope=False)
    assert "Allow calendar access" in (await auth_client.get("/schedule")).text


def test_sessions_per_week_caps_each_plan_week():
    sessions, notes = plan_sessions(
        weeks=[week(1, [("Python basics", 3), ("Git", 1)]), week(2, [("SQL", 2)])],
        availability={**AVAIL, "sessions_per_week": 2},
        tz="Asia/Muscat",
        first_day=MONDAY,
        busy=[],
        now=NOW,
    )
    per_week = {w: sum(1 for s in sessions if s.plan_week == w) for w in (1, 2)}
    assert per_week == {1: 2, 2: 2}
    assert len(notes) == 1 and "in your 2 sessions" in notes[0]  # week 1 needed 4
