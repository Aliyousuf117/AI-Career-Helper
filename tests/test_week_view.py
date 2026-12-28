"""The week calendar on /schedule: free windows, planned sessions and Google busy times."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from app.integrations import google_calendar
from app.integrations.google_calendar import CalendarError
from app.models import CalendarEvent, OAuthAccount, User
from app.services import scheduling
from tests.test_scheduling import FakeCalendar, connect_google

MUSCAT = ZoneInfo("Asia/Muscat")
PREFS = {
    "timezone": "Asia/Muscat",
    "days": ["0", "2", "4"],
    "start": "18:00",
    "end": "20:00",
    "session_minutes": "60",
}


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _at(day: date, hh: int) -> datetime:
    return datetime.combine(day, time(hh), MUSCAT).astimezone(UTC)


async def _events(db, *rows):
    user = (await db.execute(select(User))).scalar_one()
    for title, day, hh, status, kind in rows:
        db.add(
            CalendarEvent(
                user_id=user.id,
                title=title,
                start_at=_at(day, hh),
                end_at=_at(day, hh + 1),
                status=status,
                kind=kind,
                timezone="Asia/Muscat",
                html_link="https://calendar.google.com/e1" if status == "created" else None,
            )
        )
    await db.commit()


async def test_week_shows_free_time_and_planned_sessions(auth_client, db):
    assert (await auth_client.post("/schedule/preferences", data=PREFS)).status_code == 303
    mon = _monday(date.today())
    await _events(
        db,
        ("Study: Python basics", mon, 18, "created", "study"),
        ("Study: SQL", mon + timedelta(days=2), 18, "planned", "study"),
        ("Data workshop", mon + timedelta(days=4), 19, "created", "workshop"),
        ("Cancelled one", mon, 19, "cancelled", "study"),
    )
    page = (await auth_client.get("/schedule")).text
    assert "Your week" in page and "times in Asia/Muscat" in page
    assert page.count("Free 18:00–20:00") == 3  # Mon, Wed, Fri
    assert "18:00–19:00" in page and "Study: Python basics" in page
    assert "Study: SQL" in page and "waiting for approval" in page
    assert "Data workshop" in page and "Cancelled one" not in page
    assert 'aria-current="date"' in page
    assert "Google Calendar isn't set up on this server" in page


async def test_week_navigation(auth_client):
    page = (await auth_client.get("/schedule?week=2027-01-06")).text  # a Wednesday
    assert "04 Jan – 10 Jan 2027" in page
    assert 'href="/schedule?week=2026-12-28#week"' in page  # previous week
    assert 'href="/schedule?week=2027-01-11#week"' in page
    bad = await auth_client.get("/schedule?week=not-a-date")
    assert bad.status_code == 200 and _monday(date.today()).strftime("%d %b") in bad.text


@pytest.fixture
def google(monkeypatch):
    cal = FakeCalendar()
    monkeypatch.setattr(scheduling, "provider_enabled", lambda name: True)
    monkeypatch.setattr(scheduling, "provider_factory", lambda db, account: cal)
    return cal


async def test_google_busy_times_appear_once(auth_client, db, google):
    await auth_client.post("/schedule/preferences", data=PREFS)
    await connect_google(db)
    mon = _monday(date.today())
    await _events(db, ("Study: Python basics", mon, 18, "created", "study"))
    ours = (_at(mon, 18), _at(mon, 19))
    meeting = (_at(mon + timedelta(days=1), 10), _at(mon + timedelta(days=1), 11))

    async def busy(start, end):
        return [ours, meeting]  # Google also returns our own event

    google.busy = busy
    page = (await auth_client.get("/schedule")).text
    assert "Synced with Google Calendar" in page
    assert page.count("Busy in Google Calendar</span>") == 1 and "10:00–11:00" in page


def _no_calendar_message(page: str) -> None:
    """Removed on request: "Couldn't read your Google Calendar". Nor may it claim to be synced."""
    assert "Couldn't read" not in page and "Couldn't check" not in page
    assert "Synced with Google Calendar" not in page


async def test_google_errors_do_not_break_the_page(auth_client, db, google):
    await connect_google(db)

    async def busy(start, end):
        raise CalendarError("Reconnect Google to continue.", reconnect=True)

    google.busy = busy
    page = await auth_client.get("/schedule")
    assert page.status_code == 200 and "Reconnect Google to continue" not in page.text
    _no_calendar_message(page.text)
    # The saved permission no longer works, so the page offers the usual connect button.
    assert "Connect Google Calendar" in page.text and "Connected. Events" not in page.text


@pytest.fixture
def google_api(monkeypatch):
    """The real calendar client, with Google's servers replaced by `answer`."""
    calls: list[str] = []
    state = {"answer": lambda request: httpx.Response(200, json={"items": []}), "calls": calls}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        return state["answer"](request)

    real = httpx.AsyncClient
    monkeypatch.setattr(
        google_calendar.httpx,
        "AsyncClient",
        lambda **kw: real(**{**kw, "transport": httpx.MockTransport(handler)}),
    )
    monkeypatch.setattr(scheduling, "provider_enabled", lambda name: True)
    return state


async def _connected(db, expires_in: timedelta) -> None:
    await connect_google(db)
    account = (await db.execute(select(OAuthAccount))).scalar_one()
    account.token_expires_at = datetime.now(UTC) + expires_in
    await db.commit()


async def test_schedule_opens_after_connecting_google(auth_client, db, google_api):
    # SQLite returns the saved expiry time without a time zone; comparing it crashed the page.
    await _connected(db, timedelta(hours=1))
    page = await auth_client.get("/schedule")
    assert page.status_code == 200 and "Synced with Google Calendar" in page.text
    assert google_api["calls"] == ["www.googleapis.com"]  # still valid: no refresh


async def test_expired_google_access_is_renewed(auth_client, db, google_api):
    def answer(request):
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "new", "expires_in": 3600})
        assert request.headers["authorization"] == "Bearer new"
        return httpx.Response(200, json={"items": []})

    google_api["answer"] = answer
    await _connected(db, timedelta(hours=-1))
    page = await auth_client.get("/schedule")
    assert page.status_code == 200 and "Synced with Google Calendar" in page.text
    assert google_api["calls"] == ["oauth2.googleapis.com", "www.googleapis.com"]


async def test_schedule_opens_when_google_cannot_be_reached(auth_client, db, google_api):
    def answer(request):
        raise httpx.ConnectError("no network")

    google_api["answer"] = answer
    await _connected(db, timedelta(hours=-1))  # the renewal itself fails
    page = await auth_client.get("/schedule")
    assert page.status_code == 200
    _no_calendar_message(page.text)


async def test_calendar_api_switched_off_is_logged_not_shown(auth_client, db, google_api, caplog):
    google_api["answer"] = lambda request: httpx.Response(
        403, json={"error": {"errors": [{"reason": "accessNotConfigured"}]}}
    )
    await _connected(db, timedelta(hours=1))
    page = await auth_client.get("/schedule")
    assert page.status_code == 200 and "switched on for this site yet" not in page.text
    _no_calendar_message(page.text)
    assert "switched on for this site yet" in caplog.text  # the reason is in the server log
    await auth_client.get("/lang/ar")
    assert "لم يُفعَّل تقويم Google" not in (await auth_client.get("/schedule")).text


async def test_dashboard_offers_to_connect_google_calendar(auth_client, db, monkeypatch):
    monkeypatch.setattr(scheduling, "provider_enabled", lambda name: True)
    await auth_client.post("/schedule/preferences", data=PREFS)
    page = (await auth_client.get("/dashboard")).text
    assert 'href="/auth/google/login?calendar=true&next=/schedule"' in page
