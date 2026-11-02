"""iCalendar (.ics, RFC 5545) export: the no-Google way to put planned sessions in any calendar.

The user downloads the file and imports it themselves, so nothing external happens here.
Times are written in UTC (…Z), which every calendar app converts to the viewer's zone.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from app.integrations.google_calendar import EventSpec


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> str:
    """Lines longer than 75 octets continue on the next line after a space."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts: list[str] = []
    chunk = b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(chunk) + len(b) > (75 if not parts else 74):
            parts.append(chunk.decode("utf-8"))
            chunk = b""
        chunk += b
    parts.append(chunk.decode("utf-8"))
    return "\r\n ".join(parts)


def _utc(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def build_ics(events: Iterable[EventSpec], now: datetime | None = None) -> str:
    stamp = _utc(now or datetime.now(UTC))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//AI Career Helper//Study plan//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for ev in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{ev.id}@ai-career-helper",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_utc(ev.start)}",
            f"DTEND:{_utc(ev.end)}",
            f"SUMMARY:{_escape(ev.summary)}",
            f"DESCRIPTION:{_escape(ev.description)}",
        ]
        if ev.source_url:
            lines.append(f"URL:{ev.source_url}")
        for _method, minutes in ev.reminders:
            lines += [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{_escape(ev.summary)}",
                f"TRIGGER:-PT{int(minutes)}M",
                "END:VALARM",
            ]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
