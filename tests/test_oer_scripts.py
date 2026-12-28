"""The library's scripts: the link and licence checker, and the exports of the database."""

from __future__ import annotations

import csv
import sqlite3
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.services import oer
from scripts import oer_report, verify_oer

ENTRY = {
    "key": "course",
    "url": "https://course.test/start",
    "license": "CC-BY-4.0",
    "license_url": "https://course.test/licence",
}
NOTICE = "<title>Course</title> Licensed under CC BY 4.0"


@pytest.fixture
def web(monkeypatch):
    """Serve `pages` (address -> status, text) and the Archive's `copies` (address -> age, text)."""
    pages: dict[str, tuple[int, str]] = {}
    copies: dict[str, tuple[int, str]] = {}

    def answer(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith(verify_oer.ARCHIVE_INDEX):
            wanted = request.url.params["url"]
            rows = [["urlkey", "timestamp", "original"]]
            if wanted in copies:
                day = datetime.now(UTC) - timedelta(days=copies[wanted][0])
                rows.append(["key", day.strftime("%Y%m%d%H%M%S"), wanted])
            return httpx.Response(200, json=rows)
        if url.startswith("https://web.archive.org/web/"):
            return httpx.Response(200, text=copies[url.split("id_/")[1]][1])
        status, text = pages[url]
        return httpx.Response(status, text=text)

    async def no_wait(_seconds: float) -> None:
        return None

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(answer), **kw)
    )
    monkeypatch.setattr(verify_oer.asyncio, "sleep", no_wait)
    return pages, copies


async def _check() -> dict:
    return (await verify_oer.check([dict(ENTRY)]))[0]


async def test_a_page_that_states_its_licence_passes_directly(web):
    pages, _ = web
    pages.update({ENTRY["url"]: (200, NOTICE), ENTRY["license_url"]: (200, "")})
    result = await _check()
    assert result["link_ok"] and result["licence_ok"] and result["method"] == "direct"
    assert verify_oer.record(result)["page_title"] == "Course"


async def test_another_version_of_the_licence_fails(web):
    pages, _ = web
    pages.update({ENTRY["url"]: (200, "CC BY 3.0"), ENTRY["license_url"]: (200, "CC BY-NC 4.0")})
    result = await _check()
    assert result["link_ok"] and not result["licence_ok"] and not result["unreadable"]


@pytest.mark.parametrize(
    "notice",
    [
        "Licensed under the Apache License, Version 2.0",
        "made available to you under the Apache 2.0 license",
        '<a href="https://www.apache.org/licenses/LICENSE-2.0">licence</a>',
    ],
)
def test_the_usual_ways_to_name_the_apache_licence_are_known(notice):
    assert verify_oer.licence_stated(notice, "Apache-2.0")
    assert not verify_oer.licence_stated("Apache Spark 2.0", "Apache-2.0")


async def test_a_site_that_refuses_scripts_is_read_in_the_archive(web):
    pages, copies = web
    pages.update({ENTRY["url"]: (403, ""), ENTRY["license_url"]: (403, "")})
    copies.update({ENTRY["url"]: (10, "<title>Course</title>"), ENTRY["license_url"]: (90, NOTICE)})
    result = await _check()
    assert result["link_ok"] and result["licence_ok"] and result["method"] == "archive"
    saved = verify_oer.record(result)
    # The entry carries the date of the older copy, not today's.
    age = datetime.now(UTC) - datetime.fromisoformat(saved["checked_at"])
    assert age.days == 90
    assert saved["archive_url"].endswith(ENTRY["url"])
    assert saved["archive_license_url"].endswith(ENTRY["license_url"])


async def test_an_old_archived_copy_does_not_count(web):
    pages, copies = web
    pages.update({ENTRY["url"]: (403, ""), ENTRY["license_url"]: (403, "")})
    copies.update({ENTRY["url"]: (10, "Course"), ENTRY["license_url"]: (400, NOTICE)})
    result = await _check()
    assert not result["licence_ok"] and result["unreadable"]


def test_exports_hold_every_resource_with_its_fields(tmp_path):
    data = oer_report.load()
    entries = data["resources"]
    oer_report.write_sqlite(data, tmp_path / "oer.sqlite")
    oer_report.write_csv(data, tmp_path / "oer.csv")

    con = sqlite3.connect(tmp_path / "oer.sqlite")
    try:
        one = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
        assert one("SELECT COUNT(*) FROM oer_resources") == len(entries)
        assert one("SELECT COUNT(*) FROM skills WHERE in_roadmaps") == len(data["taught"])
        assert one("SELECT COUNT(*) FROM v_field_summary") == len(oer.career_fields())
        assert one("SELECT COUNT(*) FROM oer_resource_fields") == sum(
            len(oer.entry_fields(e)) for e in entries
        )
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        con.close()

    with (tmp_path / "oer.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["title"] for r in rows] == [e["title"] for e in entries]
