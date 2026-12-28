"""English/Arabic interface: the language switch, the catalogues and Arabic signed-in pages."""

from __future__ import annotations

import re

import pytest

from app.core.i18n import AR, AR_APP, translate
from app.core.templating import TEMPLATES_DIR

CATALOGUE = {**AR_APP, **AR}


async def test_landing_defaults_to_english_with_arabic_switch(client):
    page = (await client.get("/")).text
    assert '<html lang="en" dir="ltr"' in page
    assert "Your step-by-step path from learning to your first job." in page
    assert 'href="/lang/ar?next=/"' in page and "<span>AR</span>" in page
    assert "<span>EN</span>" not in page


async def test_switching_to_arabic_sets_cookie_and_renders_rtl(client):
    resp = await client.get("/lang/ar", params={"next": "/"})
    assert resp.status_code == 303 and resp.headers["location"] == "/"
    assert "lang=ar" in resp.headers["set-cookie"].replace('"', "")

    page = (await client.get("/")).text
    assert '<html lang="ar" dir="rtl"' in page
    assert AR["Your step-by-step path from learning to your first job."] in page
    assert AR["Create account"] in page and AR["Log in"] in page
    assert 'href="/lang/en?next=/"' in page and "<span>EN</span>" in page
    assert "<span>AR</span>" not in page

    await client.get("/lang/en")
    assert '<html lang="en" dir="ltr"' in (await client.get("/")).text


@pytest.mark.parametrize("target", ["//evil.example", "/\\evil.example", "https://evil.example"])
async def test_language_switch_never_redirects_off_site(client, target):
    resp = await client.get("/lang/ar", params={"next": target})
    assert resp.headers["location"] == "/"


async def test_unknown_language_is_ignored(client):
    resp = await client.get("/lang/fr")
    assert resp.status_code == 303 and "set-cookie" not in resp.headers


async def test_every_page_follows_the_language_switch(auth_client):
    await auth_client.get("/lang/ar")
    page = (await auth_client.get("/dashboard")).text
    assert '<html lang="ar" dir="rtl"' in page and 'data-lang-switch="en"' in page
    await auth_client.get("/lang/en")
    page = (await auth_client.get("/dashboard")).text
    assert '<html lang="en" dir="ltr"' in page and 'data-lang-switch="ar"' in page


SIGNED_IN_PAGES = (
    "/dashboard", "/welcome/skills", "/welcome/formats", "/welcome/schedule", "/welcome/about",
    "/roadmap", "/library", "/schedule", "/profile", "/profile/edit", "/documents", "/cv",
    "/jobs", "/applications", "/outreach", "/approvals", "/settings", "/assessment", "/agent",
)  # fmt: skip


@pytest.mark.usefixtures("career_on")
@pytest.mark.parametrize("path", SIGNED_IN_PAGES)
async def test_signed_in_pages_render_in_arabic(auth_client, path):
    await auth_client.get("/lang/ar")
    resp = await auth_client.get(path)
    assert resp.status_code == 200, path
    page = resp.text
    assert '<html lang="ar" dir="rtl"' in page and 'data-lang-switch="en"' in page
    assert AR["Dashboard"] in page  # the navigation
    assert "<!doctype html>" in page


@pytest.mark.usefixtures("coach_on")
async def test_dashboard_in_arabic_translates_widgets_and_setup(auth_client, seeded):
    await auth_client.get("/lang/ar")
    page = (await auth_client.get("/dashboard")).text
    for text in ("Choose your target role", "Study schedule", "Your learning coach"):
        assert CATALOGUE[text] in page and text not in page
    page = (await auth_client.get("/welcome/skills")).text
    assert CATALOGUE["What do you want to learn?"] in page
    assert CATALOGUE["Python syntax & basics"] in page and CATALOGUE["Soft skills"] in page


def test_python_side_labels_have_arabic():
    from app.api import career, outreach
    from app.services import applications, dashboard, oer, roadmap, scheduling, setup

    labels = [*outreach.STATUS_LABEL.values(), *career.SUGGESTIONS]
    labels += [w.title for w in dashboard.WIDGETS.values()]
    labels += [w.description for w in dashboard.WIDGETS.values()]
    labels += list(setup.STEP_LABELS.values()) + [f.label for f in setup.FORMATS]
    labels += [f.hint for f in setup.FORMATS] + list(scheduling.DAY_NAMES)
    labels += list(applications.LABELS.values()) + list(oer.FORMAT_LABELS.values())
    labels += list(roadmap.STAGE_NAMES.values()) + list(roadmap.STAGE_DESCRIPTIONS.values())
    missing = [text for text in labels if text not in CATALOGUE]
    assert not missing, missing


def test_skill_names_and_categories_have_arabic():
    import json

    data = json.loads((TEMPLATES_DIR.parents[1] / "data" / "taxonomy.json").read_text("utf-8"))
    names = {s["name"] for s in data["skills"]} | {s["category"] for s in data["skills"]}
    assert not names - CATALOGUE.keys(), sorted(names - CATALOGUE.keys())


def test_plural_forms_and_placeholders():
    assert translate("{n} event", "en", n=1) == "1 event"
    assert translate("{n} events", "ar", n=4) == CATALOGUE["{n} events"].format(n=4)
    placeholder = re.compile(r"\{(\w+)\}")
    for en, ar in CATALOGUE.items():
        assert set(placeholder.findall(ar)) <= set(placeholder.findall(en)), en


def test_outreach_messages_with_an_address_have_arabic():
    from app.core.i18n import _generated

    when = "You already wrote to hr@acme.example on 05 Jan 2027. "
    for text, part in (
        ("@acme.example is on your stop list. Nothing will be sent to it.", "@acme.example"),
        ("hr@acme.example is on your stop list, so nothing can be sent to it.", "قائمة الحظر"),
        ("hr@acme.example is on your stop list.", "قائمة الحظر"),
        (when + "Use its follow-up instead.", "5 يناير 2027"),
        (
            when + "To avoid repeated messages, only the follow-up draft of that message can be "
            "sent to this contact.",
            "hr@acme.example",
        ),
        ("Sent from your Gmail to hr@acme.example.", "hr@acme.example"),
        (
            "You reached today's limit of 10 emails. It resets 24 hours after your earlier sends.",
            "(10)",
        ),
        ("Follow-up draft ready for hr@acme.example", "hr@acme.example"),
    ):
        arabic = _generated(text)
        assert arabic != text and part in arabic, text


def test_arabic_dates():
    from datetime import datetime

    from app.core.i18n import format_date

    when = datetime(2027, 1, 4, 18, 30)
    assert format_date(when, "en", year=True, time=True) == "04 Jan 2027, 18:30"
    assert format_date(when, "ar", year=True, time=True, day=True) == "الإثنين 4 يناير 2027، 18:30"


@pytest.mark.usefixtures("career_on")
async def test_logged_in_nav_is_translated_on_landing(auth_client):
    await auth_client.get("/lang/ar")
    page = (await auth_client.get("/")).text
    assert AR["Dashboard"] in page and AR["Career agent"] in page
    assert 'data-lang-switch="en"' in page


FONT_WEIGHTS = (400, 500, 600, 700)


async def test_arabic_font_is_preloaded_only_in_arabic(client):
    assert "ibm-plex-sans-arabic" not in (await client.get("/")).text
    await client.get("/lang/ar")
    page = (await client.get("/")).text
    for weight in (400, 600):
        font = f"/static/fonts/ibm-plex-sans-arabic-{weight}.woff2"
        assert f'<link rel="preload" href="{font}"' in page
    for weight in FONT_WEIGHTS:
        font = f"/static/fonts/ibm-plex-sans-arabic-{weight}.woff2"
        assert (await client.get(font)).status_code == 200


@pytest.mark.parametrize("weight", FONT_WEIGHTS)
def test_arabic_font_covers_every_translated_character(weight):
    from fontTools.ttLib import TTFont

    font = TEMPLATES_DIR.parent / "static" / "fonts" / f"ibm-plex-sans-arabic-{weight}.woff2"
    cmap = TTFont(font).getBestCmap()
    used = {ord(ch) for text in CATALOGUE.values() for ch in text if 0x0600 <= ord(ch) <= 0x06FF}
    assert not used - set(cmap), sorted(hex(c) for c in used - set(cmap))


def test_every_template_string_has_an_arabic_entry():
    one = re.compile(r"""_\(\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')""")
    two = re.compile(r"""_n\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*"((?:[^"\\]|\\.)*)\"""")
    unescape = lambda text: re.sub(r"\\(.)", r"\1", text)  # noqa: E731
    missing = set()
    for path in TEMPLATES_DIR.rglob("*.html"):
        source = path.read_text(encoding="utf-8")
        keys = [dq or sq for dq, sq in one.findall(source)]
        keys += [form for pair in two.findall(source) for form in pair]
        for key in map(unescape, keys):
            if key not in CATALOGUE:
                missing.add(f"{path.name}: {key}")
    assert not missing, sorted(missing)


@pytest.mark.parametrize(
    ("english", "arabic", "retired"),
    [
        (r"level check", "تحديد المستوى", "اختبار المستوى"),
        (r"\bmilestones?\b", "المعالم الرئيسية", "المحطات"),
        (r"\bportfolio\b", "ملف", "معرض"),
        (r"\b(your|python|the) code\b", "كود", "شيفر"),
        (r"\bstop list\b", "قائمة الحظر", "قائمة الإيقاف"),
        (r"\blearning resources?\b", "الموارد|مورد|موارد", "مصادر"),
        (r"\bverified\b", "التحقق", "موثّق"),
    ],
)
def test_main_terms_use_one_arabic_word(english, arabic, retired):
    """docs/arabic-glossary.md: one Arabic word per term, everywhere."""
    found = [ar for en, ar in CATALOGUE.items() if re.search(english, en, re.I)]
    assert found
    assert not [ar for ar in found if not re.search(arabic, ar) or retired in ar]
