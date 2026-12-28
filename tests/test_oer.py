"""Open educational resources: catalog rules, library loading and filters, page, API, ranking."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date
from urllib.parse import urlsplit

import pytest
from sqlalchemy import func, select

from app.api.oer import PER_PAGE
from app.core.i18n import AR, AR_APP
from app.core.templating import templates
from app.integrations import link_check
from app.integrations.link_check import LinkResult, LinkStatus
from app.models import Budget, OERFormat, OERResource, Resource, SkillLevel, Stage
from app.services import oer
from app.services import resources as rs

CATALOG = oer.load_catalog()
ENTRIES = CATALOG["resources"]
SKILLS = {s["key"] for s in oer.skill_catalog()}
TAXONOMY = {s["key"] for s in json.loads(oer.TAXONOMY_PATH.read_text(encoding="utf-8"))["skills"]}
OWN_SKILLS = {s["key"] for s in CATALOG["skills"]}  # only the library knows these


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
        assert e["cost"] == "Free" and e["language"] in oer.LANGUAGE_LABELS
        assert e.get("field") in {None, *oer.career_fields().values()}, e["key"]


def test_only_open_licences_that_allow_adaptation_are_accepted():
    # UNESCO's OER definition requires the right to adapt: no-derivatives licences don't qualify.
    assert not [e["key"] for e in ENTRIES if "-ND" in e["license"]]


def test_every_entry_passed_the_link_and_licence_checks():
    for e in ENTRIES:
        check = e["verification"]
        assert check["http_status"] == 200, e["key"]
        assert check["link_method"] in ("direct", "archive", "remote"), e["key"]
        assert check["checked_at"].startswith("20")
        if check["link_method"] == "archive":  # the copies that were read can be opened
            for name in ("archive_url", "archive_license_url"):
                assert check[name].startswith("https://web.archive.org/web/"), e["key"]


def test_books_whose_publisher_refuses_ai_use_are_marked_link_only():
    books = [e for e in ENTRIES if "openstax.org" in urlsplit(e["url"]).netloc]
    assert len(books) > 40
    for e in books:
        assert e["ai_ingestion"] is False and e["license_note"].startswith("Link only"), e["key"]


def test_every_skill_has_open_resources():
    per_skill = Counter(k for e in ENTRIES for k in e["skills"])
    assert set(per_skill) == SKILLS
    assert min(per_skill[k] for k in TAXONOMY) >= 2


def test_career_fields_group_every_skill_once():
    grouped = [k for f in CATALOG["fields"] for k in f["skills"]]
    assert len(grouped) == len(set(grouped)) and set(grouped) == TAXONOMY | OWN_SKILLS
    # The library's own skills stay out of setup, the level check, roadmaps and job matching.
    assert not TAXONOMY & OWN_SKILLS
    assert all(oer._keys_by_field()[name] for name in oer.career_fields().values())


def test_library_labels_and_licence_notes_have_arabic():
    words = {f["name"] for f in CATALOG["fields"]} | {s["name"] for s in CATALOG["skills"]}
    words |= {e["license_note"] for e in ENTRIES if e.get("license_note")}
    words |= {e["resource_type"] for e in ENTRIES} | {m for e in ENTRIES for m in e["media"]}
    words |= set(oer.LANGUAGE_LABELS.values())
    words |= {e["description"] for e in ENTRIES if e["language"] == "ar"}
    assert not [w for w in sorted(words) if w not in AR and w not in AR_APP]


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


async def test_a_career_field_covers_its_skills_and_its_own_entries(db):
    rows = {r.key for r in await oer.list_resources(db, field="Data & AI")}
    in_field = {s["key"] for s in oer.skill_catalog() if s["field"] == "Data & AI"}
    assert rows == {
        e["key"] for e in ENTRIES if in_field & set(e["skills"]) or e.get("field") == "Data & AI"
    }


async def test_languages_limit_the_list_and_put_the_first_one_on_top(db):
    english = await oer.list_resources(db, languages=("en",))
    assert english and {r.language for r in english} == {"en"}
    both = [r.language for r in await oer.list_resources(db, languages=("ar", "en"))]
    assert len(both) == len(ENTRIES) and both == sorted(both)


def test_arabic_resources_are_suggested_only_to_arabic_learners():
    assert oer.offered_languages("English", "en") == ("en",)
    assert oer.offered_languages(None, "en") == ("en",)
    assert oer.offered_languages("English", "ar") == ("ar", "en")
    assert oer.offered_languages("Arabic", "en") == ("ar", "en")


async def test_crosstab_counts_add_up(db):
    rows = await oer.list_resources(db)
    stats = oer.crosstab(rows)
    assert sum(n for _, n in stats["formats"]) == sum(n for _, n in stats["levels"]) == len(rows)
    assert sum(sum(counts) for _, counts in stats["grid"]) == len(rows)


def test_licence_helpers():
    assert oer.license_label("CC-BY-NC-SA-4.0") == "CC BY-NC-SA 4.0"
    assert not oer.allows_commercial_use("CC-BY-NC-4.0") and oer.allows_commercial_use("MIT")
    assert oer.license_family("public-domain") == "Public domain"
    assert oer.license_family("CC0-1.0") == "Public domain"
    assert oer.allows_commercial_use("CC0-1.0") and oer.license_label("CC0-1.0") == "CC0 1.0"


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
    url = "/library?field=x&skill=<script>&format=hologram&level=wizard&language=xx&page=-3"
    page = (await auth_client.get(url)).text
    assert f">{len(ENTRIES)}<" in page and "<script>&" not in page


def test_arabic_counts_of_resources_take_the_right_form():
    render = templates.env.from_string("{{ _n('resource', 'resources', n) }}").render
    forms = {1: "مورد", 2: "موردان", 5: "موارد", 40: "موردًا", 100: "مورد", 740: "موردًا"}
    assert {n: render(ui_lang="ar", n=n) for n in forms} == forms
    assert (render(ui_lang="en", n=1), render(ui_lang="en", n=2)) == ("resource", "resources")


async def test_provider_names_keep_their_own_direction(auth_client):
    # Without <bdi>, the leading dot jumps to the far side of the name on an Arabic page.
    await auth_client.get("/lang/ar", params={"next": "/"})
    page = (await auth_client.get("/library?skill=lang.csharp")).text
    assert "<bdi>.NET team (GitHub)</bdi>" in page


async def test_library_page_narrows_by_career_field(auth_client):
    page = (await auth_client.get("/library?field=nursing-healthcare")).text
    expected = [e for e in ENTRIES if "Nursing & healthcare" in oer.entry_fields(e)]
    assert f">{len(expected)}<" in page and "Nursing care" in page
    assert '<option value="health.nursing"' in page and '<option value="db.sql"' not in page
    # Switching field drops a skill that belongs to another one.
    page = (await auth_client.get("/library?field=nursing-healthcare&skill=db.sql")).text
    assert f">{len(expected)}<" in page


async def test_library_pages_split_the_list_and_keep_the_filters(auth_client):
    first = (await auth_client.get("/library")).text
    assert first.count("<article") == PER_PAGE
    assert 'href="/library?page=2"' in first and 'rel="prev"' not in first
    last = (await auth_client.get("/library?page=999")).text
    assert last.count("<article") == (len(ENTRIES) % PER_PAGE or PER_PAGE)
    assert 'rel="next"' not in last and 'rel="prev"' in last
    beginners = (await auth_client.get("/library?level=beginner&page=2")).text
    assert 'href="/library?level=beginner&amp;page=3"' in beginners


async def test_library_lists_the_page_language_first(auth_client):
    arabic = [e for e in ENTRIES if e["language"] == "ar"]
    page = (await auth_client.get("/library?language=ar")).text
    assert f">{len(arabic)}<" in page and 'lang="ar" dir="auto"' in page
    first = (await auth_client.get("/library")).text
    assert not [e["key"] for e in arabic if e["title"] in first]
    auth_client.cookies.set("lang", "ar")
    first = (await auth_client.get("/library")).text
    assert [e["key"] for e in arabic if e["title"] in first]


async def test_archived_checks_say_so(auth_client):
    copy = next(e for e in ENTRIES if e["verification"]["link_method"] == "archive")
    page = (await auth_client.get(f"/library?skill={copy['skills'][0]}")).text
    assert copy["title"] in page and "Checked in an archived copy from" in page


async def test_dashboard_picks_follow_the_page_language(auth_client, seeded):
    skills = ["python.syntax", "web.html_css", "web.javascript"]
    assert (await auth_client.post("/welcome/skills", data={"skills": skills})).status_code == 303
    arabic = [
        e["title"] for e in ENTRIES if e["language"] == "ar" and set(skills) & set(e["skills"])
    ]
    assert not [t for t in arabic if t in (await auth_client.get("/dashboard")).text]
    auth_client.cookies.set("lang", "ar")
    assert [t for t in arabic if t in (await auth_client.get("/dashboard")).text]


async def test_library_needs_login(client):
    resp = await client.get("/library")
    assert resp.status_code in (302, 303, 307) and "/login" in resp.headers["location"]
    assert (await client.get("/api/v1/oer")).status_code == 401


async def test_api_returns_filtered_metadata(auth_client):
    data = (await auth_client.get("/api/v1/oer", params={"skill": "data.statistics"})).json()
    assert data and all("data.statistics" in r["skills"] for r in data)
    first = data[0]
    assert {"license", "license_url", "format", "level", "media", "verified_at"} <= set(first)

    data = (await auth_client.get("/api/v1/oer?field=law-compliance&language=en")).json()
    assert {r["key"] for r in data} == {
        e["key"] for e in ENTRIES if "Law & compliance" in oer.entry_fields(e)
    }
    data = (await auth_client.get("/api/v1/oer?language=ar")).json()
    assert {r["language"] for r in data} == {"ar"}


# ---------------------------------------------------------------- ranking integration
@pytest.fixture
def links(monkeypatch):
    async def fake(urls, **_):
        return {u: LinkResult(LinkStatus.OK, u) for u in urls}

    monkeypatch.setattr(link_check, "check_many", fake)


def _suggested(entries: list[OERResource], skill: str, level: str) -> list[dict]:
    """The open library's list for one skill, as a roadmap stage would show it."""
    target = {"skill_key": skill, "name": skill, "to": level, "hours": 10, "terms": []}
    found = rs.oer_candidates(entries, target, 5, date.today())
    for c in found:
        c["score"], c["factors"] = rs.score_candidate(c, target, Budget.FREE, date.today())
    return rs.select_top(rs.select_top(found, rs.LINKS_CHECKED_PER_SKILL), rs.MAX_PER_SKILL)


async def test_every_roadmap_skill_gets_a_full_list_from_more_than_one_site(db):
    by_skill = await oer.by_skill(db, sorted(TAXONOMY), ("en",))
    for skill, entries in by_skill.items():
        for level in ("beginner", "intermediate", "advanced"):
            top = _suggested(entries, skill, level)
            assert len(top) == rs.MAX_PER_SKILL, (skill, level)
            assert len({urlsplit(c["url"]).netloc for c in top}) >= 2, (skill, level)


async def test_resources_mostly_about_another_skill_are_suggested_last(db):
    by_skill = await oer.by_skill(db, ["python.syntax", "web.http_apis"], ("en",))
    aside = {
        "python.syntax": "C# for Python developers",
        "web.http_apis": "Build a minimal API in C#",
    }
    for skill, title in aside.items():
        assert title in {e.title for e in by_skill[skill]}
        for level in ("beginner", "intermediate"):
            top = _suggested(by_skill[skill], skill, level)
            assert {oer.main_skill(c["oer_key"]) for c in top} == {skill}


async def test_arabic_learners_are_suggested_arabic_resources_first(db):
    language = {e["key"]: e["language"] for e in ENTRIES}
    in_arabic = {
        e["skills"][0] for e in ENTRIES if e["language"] == "ar" and e["level"] == "beginner"
    } & TAXONOMY
    both = await oer.by_skill(db, sorted(in_arabic), ("ar", "en"))
    for skill, entries in both.items():
        top = _suggested(entries, skill, "beginner")
        assert "ar" in [language[c["oer_key"]] for c in top], skill
    assert (
        language[_suggested(both["python.syntax"], "python.syntax", "beginner")[0]["oer_key"]]
        == "ar"
    )


async def test_dashboard_order_starts_with_the_main_skill(db):
    rows = await oer.list_resources(db, skills=["python.syntax"], languages=("en",))
    beginner = [r for r in rows if r.level == SkillLevel.BEGINNER]
    about = [oer.main_skill(r.key) == "python.syntax" for r in beginner]
    assert about == sorted(about, reverse=True) and False in about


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

    language = {e["url"]: e["language"] for e in ENTRIES}
    assert {language[u] for u in urls} == {"en"}  # Arabic ones are for Arabic learners

    page = (await auth_client.get("/resources?stage=1")).text
    assert "Open licence:" in page and "From the open educational resources library." in page
