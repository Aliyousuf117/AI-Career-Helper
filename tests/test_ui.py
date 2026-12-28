"""Navigation (grouped menus, active section, approvals badge) and dark mode."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import select

from app.models import User
from app.services import approvals
from scripts import build_dark_css


@pytest.mark.usefixtures("career_on")
async def test_grouped_nav_marks_the_current_section(auth_client):
    page = (await auth_client.get("/cv")).text
    for label in (
        "Dashboard",
        "Learn",
        "Career",
        "Approvals",
        "Open library",
        "Roadmap",
        "Jobs",
        "LinkedIn profile",
        "Career agent",
        "My documents",
        "Settings",
        "Log out",
    ):
        assert label in page, label
    assert 'href="/chat"' not in page  # the coach moved onto the dashboard
    assert re.search(r'<a href="/cv" class="nav-item" aria-current="page"', page)
    assert re.search(r'class="nav-link nav-link-active"[^>]*aria-controls="menu-career"', page)
    assert not re.search(r'class="nav-link nav-link-active"[^>]*aria-controls="menu-learn"', page)
    assert 'aria-controls="mobile-menu"' in page and 'id="mobile-menu"' in page
    assert 'href="#main"' in page and "data-back-to-top" in page

    checks = (await auth_client.get("/profile/optimize")).text
    assert re.search(r'<a href="/profile/optimize" class="nav-item" aria-current="page"', checks)
    assert not re.search(r'<a href="/profile" class="nav-item" aria-current="page"', checks)


async def test_logged_out_nav_is_minimal(client):
    page = (await client.get("/login")).text
    assert "Create account" in page and "Get started" not in page
    assert "menu-learn" not in page and "/nav/approvals-badge" not in page


async def test_approvals_badge_counts_pending_requests(auth_client, db):
    assert (await auth_client.get("/nav/approvals-badge")).text == ""
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    for i in range(2):
        await approvals.create(
            db, user, action_type="calendar.create_events", title=f"s{i}", preview="p", payload={}
        )
    await db.commit()
    badge = (await auth_client.get("/nav/approvals-badge")).text
    assert ">2<" in badge and "2 waiting for your approval" in badge


async def test_settings_offers_system_light_and_dark(auth_client):
    page = (await auth_client.get("/settings")).text
    assert "Appearance" in page and "Match my device" in page
    assert len(re.findall(r'name="theme" value="(system|light|dark)"', page)) == 3
    assert "prefers-color-scheme: dark" in page


def test_dark_css_is_up_to_date_and_covers_every_colour_class():
    for token in build_dark_css.scan():
        build_dark_css.dark_value(token)  # raises UnmappedClass for a colour with no dark value
    assert build_dark_css.OUTPUT.read_text(encoding="utf-8") == build_dark_css.build(), (
        "run python -m scripts.build_dark_css"
    )


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("bg-white", "#101c38"),
        ("text-white", build_dark_css.KEEP),
        ("bg-indigo-600", "#1757ea"),
        ("text-amber-800", "rgb(255 240 170)"),
        ("hover:bg-slate-50", "#1a2850"),
    ],
)
def test_dark_mapping_examples(token, expected):
    assert build_dark_css.dark_value(token) == expected


def test_unknown_colour_classes_are_reported():
    with pytest.raises(build_dark_css.UnmappedClass):
        build_dark_css.dark_value("bg-teal-50")
    assert build_dark_css.selector("hover:file:bg-indigo-100") == (
        r".dark .hover\:file\:bg-indigo-100:hover::file-selector-button"
    )


@pytest.mark.usefixtures("career_on")
async def test_landing_page_is_split_into_sections(client):
    page = (await client.get("/")).text
    for anchor in ("how", "features", "faq"):
        assert f'id="{anchor}"' in page and f'href="#{anchor}"' in page, anchor
    assert page.count("<details") == 6
    # Removed on request: the "You stay in control" section and the closing call to action.
    for gone in ('id="control"', 'href="#control"', "You stay in control", "Start with where you"):
        assert gone not in page, gone
    assert "Recruiter emails" in page and "only after you approve" in page
    deleted = (await client.get("/?deleted=1")).text
    assert "Your account and all associated data have been deleted." in deleted


async def test_landing_page_anchor_links_only_on_the_landing_page(client):
    assert 'href="#how"' not in (await client.get("/login")).text


async def test_a_rejected_form_shows_its_message(client):
    # HTMX ignores 4xx replies unless told otherwise; the forms answer 422 with the message.
    js = (await client.get("/static/js/app.js")).text
    rule = js[js.index("htmx:beforeSwap") :][:400]
    assert "=== 422" in rule and "text/html" in rule and "shouldSwap = true" in rule


async def test_motion_is_light_and_respects_reduced_motion(client):
    css = (await client.get("/static/css/app.css")).text
    motion = css[css.index("motion") :]
    assert "prefers-reduced-motion: reduce" in motion and "@starting-style" in motion
    assert "transition: all" not in css and "ease-in " not in css
    page = (await client.get("/")).text
    assert page.count("data-reveal") >= 10
    assert 'classList.remove("reveal-on")' in page  # content can't stay hidden if app.js fails


def test_styles_and_scripts_are_served_locally():
    """No CDN at run time (works offline at a demo), and the built CSS has every component."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    base = (root / "app/templates/base.html").read_text(encoding="utf-8")
    assert "cdn.tailwindcss.com" not in base and "unpkg.com" not in base
    assert "/static/css/tailwind.css" in base and "/static/js/htmx.min.js" in base
    config = (root / "tailwind.config.js").read_text(encoding="utf-8")
    assert 'darkMode: "class"' in config  # the theme switch toggles html.dark
    source = (root / "app/static/css/tailwind.input.css").read_text(encoding="utf-8")
    built = (root / "app/static/css/tailwind.css").read_text(encoding="utf-8")
    components = set(re.findall(r"^\s*\.([a-z][\w-]*)\s*[{\[:]", source, re.M))
    assert components and all(f".{c}" in built for c in components), components
    assert (root / "app/static/js/htmx.min.js").stat().st_size > 10_000
