"""The brand on the site: one logo, the next-step card, and the rules in docs/brand.md."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.core.templating import TEMPLATES_DIR
from app.services import next_step
from tests.conftest import register

STATIC = TEMPLATES_DIR.parent / "static"


class _Profile:
    target_role = "Data Analyst"
    learning_skills = None
    level_summary = {"skills": {}}


def _week(kind="learn", overdue=False):
    week = {"items": [{"kind": kind, "label": "SQL", "hours": 5}]}
    return {"week": week, "overdue": overdue, "stage": object(), "index": 1, "of": 6}


@pytest.mark.parametrize(
    ("changes", "given", "expected"),
    [
        ({"target_role": None}, {}, "target"),
        ({"level_summary": None}, {}, "level_check"),
        ({}, {}, "build_roadmap"),
        ({}, {"roadmap": object(), "this_week": _week()}, "this_week"),
        ({}, {"roadmap": object(), "this_week": _week("checkpoint")}, "stage_check"),
        ({}, {"roadmap": object(), "this_week": _week(overdue=True)}, "stage_check"),
        ({}, {"roadmap": object()}, "jobs"),
    ],
)
def test_next_step_follows_the_order_of_the_product(changes, given, expected):
    profile = _Profile()
    for name, value in changes.items():
        setattr(profile, name, value)
    args = {"roadmap": None, "this_week": None, **given}
    assert next_step.choose(profile, **args)["key"] == expected


def test_the_library_is_the_last_step_while_jobs_are_closed(monkeypatch):
    monkeypatch.setattr(next_step.get_settings(), "career_open", "applications")
    given = {"roadmap": object(), "this_week": None}
    assert next_step.choose(_Profile(), **given)["key"] == "finished"


async def test_dashboard_shows_exactly_one_next_step(auth_client):
    page = (await auth_client.get("/dashboard")).text
    assert page.count("data-next-step=") == 1 and "Your next step" in page
    assert "data-next-step=" not in (await auth_client.get("/dashboard?edit=1")).text


def test_the_stage_check_is_only_the_next_step_when_it_is_due():
    assert not next_step.stage_check_due(None) and not next_step.stage_check_due(_week())
    assert next_step.stage_check_due(_week("checkpoint"))
    assert next_step.stage_check_due(_week(overdue=True))


async def test_the_logo_is_the_same_in_both_languages(client):
    def logo(page):
        return re.search(r'<a href="[^"]*" class="brand[^>]*>.*?</a>', page, re.S).group()

    english = (await client.get("/")).text
    await client.get("/lang/ar")
    arabic = (await client.get("/")).text
    assert 'dir="rtl"' in arabic and logo(english) == logo(arabic)
    assert "AI Career Helper" in logo(arabic)
    assert 'dir="ltr"' in logo(arabic)  # or a right-to-left page would swap mark and name
    assert "/static/img/brand/favicon.svg" in english and "/static/img/brand/favicon.svg" in arabic
    assert "tagline-line-en.svg" in english and "tagline-line-ar.svg" in arabic


async def test_the_logo_leads_to_the_landing_page(client):
    for path in ("/login", "/dashboard", "/profile", "/cv"):
        if path == "/dashboard":
            await register(client)
            await client.post("/welcome/skip")
        assert '<a href="/" class="brand' in (await client.get(path)).text, path


def test_every_brand_file_named_in_the_code_exists():
    sources = [*TEMPLATES_DIR.rglob("*.html"), *(STATIC / "css").glob("*.css")]
    named = set()
    for path in sources:
        text = path.read_text(encoding="utf-8")
        named |= set(re.findall(r"/static/((?:img|fonts)/[\w./-]+\.\w+)", text))
    assert named and not [n for n in named if not (STATIC / n).exists()]


def test_templates_keep_to_one_kind_of_progress_display():
    """Progress is made of step bars, so no smooth rounded bars come back."""
    smooth = re.compile(r"rounded-full[^\"]*\" style=\"width")
    assert not [
        p.name for p in Path(TEMPLATES_DIR).rglob("*.html") if smooth.search(p.read_text("utf-8"))
    ]


async def test_hero_shows_only_the_headline_the_tagline_and_the_logo(client):
    """The project's choice: no lead line and no sign-up button in the first section."""
    page = (await client.get("/")).text
    hero = page[page.index('<section id="top"') : page.index('<section id="how"')]
    assert "Your step-by-step path from learning to your first job." in hero
    assert "tagline-line-en.svg" in hero and hero.count("hero-mark") == 1
    assert not re.search(r"<(a|p|button)\b", hero)  # \b, so the logo's <path> is fine


def test_arabic_headings_keep_ibm_plex_sans_arabic():
    css = (STATIC / "css" / "brand.css").read_text(encoding="utf-8")
    assert re.search(r'html\[lang="ar"\] :is\(h1[^{]*\{ font-family: "IBM Plex Sans Arabic"', css)


async def test_arabic_counts_agree_with_the_number():
    from app.core.i18n import ngettext

    ctx = {"ui_lang": "ar"}
    forms = [str(ngettext(ctx, "{n} week", "{n} weeks", n)) for n in (1, 2, 5, 52)]
    assert forms == ["أسبوع واحد", "أسبوعين", "5 أسابيع", "52 أسبوعًا"]
