"""Open educational resources: catalog rules, library loading and filters, page, API, ranking."""

from __future__ import annotations

import json
from collections import Counter
from urllib.parse import urlsplit

import pytest
from sqlalchemy import func, select

from app.integrations import link_check
from app.integrations.link_check import LinkResult, LinkStatus
from app.models import OERFormat, OERResource, Resource, SkillLevel, Stage
from app.services import oer
from app.services import resources as rs

CATALOG = oer.load_catalog()
ENTRIES = CATALOG["resources"]
SKILLS = {s["key"] for s in oer.skill_catalog()}


# ---------------------------------------------------------------- catalog rules
def test_catalog_entries_are_complete_and_use_known_values():
    keys = [e["key"] for e in ENTRIES]
    assert len(keys) == len(set(keys)) >= 100
    for e in ENTRIES:
        assert e["title"] and e["provider"] and e["description"], e["key"]
        assert urlsplit(e["url"]).scheme == "https" and urlsplit(e["license_url"]).scheme == "https"
        assert e["skills"] and set(e["skills"]) <= SKILLS, e["key"]
        assert SkillLevel(e["level"]) in oer.LEVELS
        assert OERFormat(e["format"]) and e["media"]
        assert e["license"] in oer.LICENSE_LABELS, e["key"]
        assert e["cost"] == "Free" and e["language"] == "en"


def test_only_open_licences_that_allow_adaptation_are_accepted():
    # UNESCO's OER definition requires the right to adapt: no-derivatives licences don't qualify.
    assert not [e["key"] for e in ENTRIES if "-ND" in e["license"]]


def test_every_entry_passed_the_link_and_licence_checks():
    for e in ENTRIES:
        check = e["verification"]
        assert check["http_status"] == 200, e["key"]
        assert check["link_method"] in ("direct", "remote"), e["key"]
        assert check["checked_at"].startswith("20")


def test_every_taxonomy_skill_has_open_resources():
    per_skill = Counter(k for e in ENTRIES for k in e["skills"])
    assert set(per_skill) == SKILLS
    assert min(per_skill.values()) >= 2


# ---------------------------------------------------------------- loading and queries
async def test_library_loads_itself_into_an_empty_database(db):
    assert await db.scalar(select(func.count()).select_from(OERResource)) == 0
    rows = await oer.list_resources(db)
    assert len(rows) == len(ENTRIES)
    assert sum(len(r.skill_keys) for r in rows) == sum(len(e["skills"]) for e in ENTRIES)


async def test_sync_updates_in_place_and_deactivates_removed_entries(db):
    await oer.sync_catalog(db)
    first = await db.scalar(select(func.count()).select_from(OERResource))

    data = json.loads(json.dumps(CATALOG))
    gone = data["resources"].pop()
    data["resources"][0]["title"] = "Renamed"
    data["resources"][0]["skills"] = ["tools.git"]
    await oer.sync_catalog(db, data)

    assert await db.scalar(select(func.count()).select_from(OERResource)) == first
    rows = {r.key: r for r in await oer.list_resources(db)}
    assert gone["key"] not in rows
    changed = rows[data["resources"][0]["key"]]
    assert changed.title == "Renamed" and changed.skill_keys == ["tools.git"]


async def test_filters_by_skill_format_and_level_combine(db):
    expected = [
        e
        for e in ENTRIES
        if "db.sql" in e["skills"] and e["format"] == "interactive" and e["level"] == "beginner"
    ]
    rows = await oer.list_resources(
        db, skill="db.sql", fmt=OERFormat.INTERACTIVE, level=SkillLevel.BEGINNER
    )
    assert expected and {r.key for r in rows} == {e["key"] for e in expected}


async def test_crosstab_counts_add_up(db):
    rows = await oer.list_resources(db)
    stats = oer.crosstab(rows)
    assert sum(n for _, n in stats["formats"]) == sum(n for _, n in stats["levels"]) == len(rows)
    assert sum(sum(counts) for _, counts in stats["grid"]) == len(rows)


def test_licence_helpers():
    assert oer.license_label("CC-BY-NC-SA-4.0") == "CC BY-NC-SA 4.0"
    assert not oer.allows_commercial_use("CC-BY-NC-4.0") and oer.allows_commercial_use("MIT")
    assert oer.license_family("public-domain") == "Public domain"


# ---------------------------------------------------------------- page and API
async def test_library_page_lists_and_filters(auth_client):
    page = (await auth_client.get("/library")).text
    assert "Open educational resources" in page and f">{len(ENTRIES)}<" in page
    assert 'href="/library"' in page  # in the Learn menu

    page = (await auth_client.get("/library?skill=tools.git&format=video")).text
    gits = [e for e in ENTRIES if "tools.git" in e["skills"] and e["format"] == "video"]
    assert f">{len(gits)}<" in page and all(e["title"] in page for e in gits)
    assert "CC BY-NC-SA 4.0" in page


async def test_unknown_filters_are_ignored(auth_client):
    page = (await auth_client.get("/library?skill=<script>&format=hologram&level=wizard")).text
    assert f">{len(ENTRIES)}<" in page and "<script>&" not in page


async def test_library_needs_login(client):
    resp = await client.get("/library")
    assert resp.status_code in (302, 303, 307) and "/login" in resp.headers["location"]
    assert (await client.get("/api/v1/oer")).status_code == 401


async def test_api_returns_filtered_metadata(auth_client):
    data = (await auth_client.get("/api/v1/oer", params={"skill": "data.statistics"})).json()
    assert data and all("data.statistics" in r["skills"] for r in data)
    first = data[0]
    assert {"license", "license_url", "format", "level", "media", "verified_at"} <= set(first)


# ---------------------------------------------------------------- ranking integration
@pytest.fixture
def links(monkeypatch):
    async def fake(urls, **_):
        return {u: LinkResult(LinkStatus.OK, u) for u in urls}

    monkeypatch.setattr(link_check, "check_many", fake)


async def test_open_resources_fill_a_stage_without_web_search(
    auth_client, seeded, db, monkeypatch, links
):
    monkeypatch.setattr(rs, "get_search_provider", lambda: None)
    resp = await auth_client.post("/api/v1/roadmap", json={"role_key": "python_developer"})
    assert resp.status_code == 201
    stage_id = (await db.execute(select(Stage.id).order_by(Stage.order))).scalars().first()

    data = (await auth_client.post(f"/api/v1/roadmap/stages/{stage_id}/resources")).json()
    assert data["open_resources"] == data["found"] > 0 and data["used_starter_list"] is False
    first = data["resources"][0]
    assert first["source"] == "oer" and first["license"] in oer.LICENSE_LABELS
    assert first["license_url"].startswith("https://")

    urls = [r["url"] for r in data["resources"]]
    assert len(urls) == len(set(urls))  # a course teaching two skills is listed once

    saved = (await db.execute(select(Resource))).scalars().first()
    assert saved.is_free is True and "openly licensed" in saved.why_chosen

    page = (await auth_client.get("/resources?stage=1")).text
    assert "Open licence:" in page and "From the open educational resources library." in page
