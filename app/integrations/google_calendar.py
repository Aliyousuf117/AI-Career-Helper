"""Google Calendar API client (REST via httpx): read busy times and create events.

Only the `calendar.events` scope is used (requested incrementally from Settings / Schedule).
Event ids are chosen by us (from our CalendarEvent id), so retrying an insert can never
create a duplicate: Google answers 409 and we read the existing event instead.
Tokens are refreshed with the stored refresh token; tokens never appear in errors or logs.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

API = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
TOKEN_URL = "https://oauth2.googleapis.com/token"
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
NO_ANSWER = "Google Calendar didn't respond. Please try again."

logger = logging.getLogger(__name__)


class CalendarError(Exception):
    """A calendar call failed. `reconnect` means the user must connect Google again."""

    def __init__(self, message: str, reconnect: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.reconnect = reconnect


@dataclass
class EventSpec:
    id: str  # base32hex-safe (we use a UUID's hex digits)
    summary: str
    description: str
    start: datetime  # aware
    end: datetime  # aware
    timezone: str
    reminders: list[tuple[str, int]] = field(default_factory=list)  # ("popup"|"email", minutes)
    source_url: str | None = None


@dataclass
class CreatedEvent:
    id: str
    html_link: str | None


def event_body(ev: EventSpec) -> dict[str, Any]:
    tz = ZoneInfo(ev.timezone)
    body: dict[str, Any] = {
        "id": ev.id,
        "summary": ev.summary[:300],
        "description": ev.description,
        "start": {"dateTime": ev.start.astimezone(tz).isoformat(), "timeZone": ev.timezone},
        "end": {"dateTime": ev.end.astimezone(tz).isoformat(), "timeZone": ev.timezone},
        "reminders": {
            "useDefault": False,
            "overrides": [{"method": m, "minutes": n} for m, n in ev.reminders][:5],
        },
    }
    if ev.source_url:
        body["source"] = {"title": "AI Career Helper", "url": ev.source_url}
    return body


def _parse_time(value: dict[str, Any]) -> datetime | None:
    """Timed events only; all-day events (holidays, birthdays) don't block study time."""
    raw = value.get("dateTime")
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(UTC)


class GoogleCalendar:
    def __init__(
        self,
        *,
        access_token: str | None,
        refresh_token: str | None,
        expires_at: datetime | None,
        client_id: str,
        client_secret: str,
        on_refresh: Callable[[str, datetime | None], Awaitable[None]] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access = access_token
        self._refresh = refresh_token
        self._expires = expires_at
        self._client_id = client_id
        self._client_secret = client_secret
        self._on_refresh = on_refresh
        self._transport = transport  # tests pass httpx.MockTransport

    # ---------- public ----------
    async def busy(self, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
        params = {
            "timeMin": start.astimezone(UTC).isoformat(),
            "timeMax": end.astimezone(UTC).isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": "250",
            "fields": "items(start,end,status,transparency)",
        }
        data = await self._request("GET", API, params=params)
        out = []
        for item in data.get("items", []):
            if item.get("status") == "cancelled" or item.get("transparency") == "transparent":
                continue
            s, e = _parse_time(item.get("start", {})), _parse_time(item.get("end", {}))
            if s and e:
                out.append((s, e))
        return out

    async def create(self, ev: EventSpec) -> CreatedEvent:
        try:
            data = await self._request("POST", API, json=event_body(ev))
        except _Conflict:
            data = await self._request("GET", f"{API}/{ev.id}")  # created by an earlier attempt
        return CreatedEvent(id=str(data.get("id") or ev.id), html_link=data.get("htmlLink"))

    # ---------- internals ----------
    async def _refresh_token(self, client: httpx.AsyncClient) -> None:
        if not self._refresh:
            raise CalendarError(
                "Google access has expired. Connect Google Calendar again.", reconnect=True
            )
        try:
            resp = await client.post(
                TOKEN_URL,
                data={
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "refresh_token": self._refresh,
                    "grant_type": "refresh_token",
                },
            )
        except httpx.HTTPError as exc:
            raise CalendarError(NO_ANSWER) from exc
        if resp.status_code != 200:
            raise CalendarError(
                "Google didn't accept the saved permission. Connect Google Calendar again.",
                reconnect=True,
            )
        data = resp.json()
        self._access = data.get("access_token")
        expires_in = data.get("expires_in")
        self._expires = (
            datetime.now(UTC) + timedelta(seconds=int(expires_in)) if expires_in else None
        )
        if self._on_refresh and self._access:
            await self._on_refresh(self._access, self._expires)

    async def _request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        timeout = httpx.Timeout(20.0, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            if not self._access or (
                self._expires and self._expires < datetime.now(UTC) + timedelta(seconds=60)
            ):
                await self._refresh_token(client)
            refreshed = False
            for attempt in range(MAX_ATTEMPTS):
                headers = {"Authorization": f"Bearer {self._access}"}
                try:
                    resp = await client.request(method, url, headers=headers, **kwargs)
                except httpx.HTTPError as exc:
                    logger.warning("Google Calendar request failed: %s", type(exc).__name__)
                else:
                    if resp.status_code in (200, 201):
                        return dict(resp.json())
                    if resp.status_code == 409:
                        raise _Conflict()
                    if resp.status_code == 401 and not refreshed:
                        refreshed = True
                        await self._refresh_token(client)
                        continue
                    if resp.status_code == 403 and "accessNotConfigured" in resp.text:
                        # The project owner has to enable the API; connecting again can't help.
                        logger.error("The Google Calendar API is not enabled in Google Cloud")
                        raise CalendarError(
                            "Google Calendar isn't switched on for this site yet. Use the calendar "
                            "file instead."
                        )
                    if resp.status_code in (401, 403):
                        raise CalendarError(
                            "Google Calendar permission is missing. Allow calendar access again.",
                            reconnect=True,
                        )
                    if resp.status_code not in RETRY_STATUS:
                        raise CalendarError(
                            f"Google Calendar rejected the request (HTTP {resp.status_code})."
                        )
                    logger.warning("Google Calendar answered HTTP %s", resp.status_code)
                if attempt < MAX_ATTEMPTS - 1:
                    await asyncio.sleep(0.5 * 3**attempt)
        raise CalendarError(NO_ANSWER)


class _Conflict(Exception):
    pass
