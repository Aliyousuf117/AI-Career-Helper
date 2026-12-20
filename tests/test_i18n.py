"""English/Arabic landing page and the language switch."""

from __future__ import annotations

import re

import pytest

from app.core.i18n import AR
from app.core.templating import TEMPLATES_DIR


async def test_landing_defaults_to_english_with_arabic_switch(client):
    page = (await client.get("/")).text
    assert '<html lang="en" dir="ltr"' in page
    assert "Personal AI career coach" in page
    assert 'href="/lang/ar?next=/"' in page and "<span>AR</span>" in page
    assert "<span>EN</span>" not in page


async def test_switching_to_arabic_sets_cookie_and_renders_rtl(client):
    resp = await client.get("/lang/ar", params={"next": "/"})
    assert resp.status_code == 303 and resp.headers["location"] == "/"
    assert "lang=ar" in resp.headers["set-cookie"].replace('"', "")

    page = (await client.get("/")).text
    assert '<html lang="ar" dir="rtl"' in page
    assert AR["Personal AI career coach"] in page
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


async def test_untranslated_pages_stay_english(client):
    await client.get("/lang/ar")
    page = (await client.get("/login")).text
    assert '<html lang="en" dir="ltr"' in page
    assert "data-lang-switch" not in page and "Create account" in page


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
    for weight in (400, 700):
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
    used = {ord(ch) for text in AR.values() for ch in text if 0x0600 <= ord(ch) <= 0x06FF}
    assert not used - set(cmap), sorted(hex(c) for c in used - set(cmap))


def test_every_template_string_has_an_arabic_entry():
    literal = re.compile(r"""_\(\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')""")
    missing = set()
    for path in TEMPLATES_DIR.rglob("*.html"):
        for dq, sq in literal.findall(path.read_text(encoding="utf-8")):
            if (dq or sq) not in AR:
                missing.add(f"{path.name}: {dq or sq}")
    assert not missing, sorted(missing)
