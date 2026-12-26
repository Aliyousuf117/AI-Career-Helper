"""Sections switched off for now: Career shows only its message, the coach isn't on the site."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import CAREER_CLOSED
from app.core.i18n import AR
from app.models import ApprovalRequest, Notification, User
from app.services import approvals, notifications

MESSAGE = "In future development"
CAREER_LINK = re.compile(
    r'(?:href|action)="/(?:jobs|applications|outreach|cv|agent|profile/optimize)'
)
CAREER_PAGES = (
    "/jobs", "/applications", "/outreach", "/cv", "/cv/download.pdf", "/profile/optimize",
    "/agent",
)  # fmt: skip
SITE = (
    "/dashboard", "/dashboard?edit=1", "/profile", "/profile/edit", "/assessment", "/documents",
    "/settings", "/approvals", "/welcome/about", "/schedule", "/roadmap", "/library", "/resources",
)  # fmt: skip


async def _user(db) -> User:
    return (await db.execute(select(User))).scalar_one()


def test_both_sections_are_off_unless_switched_on():
    fields = type(get_settings()).model_fields
    assert fields["career_enabled"].default is False and fields["coach_enabled"].default is False


# ---------------------------------------------------------------- career
async def test_career_in_the_menu_shows_only_the_message(auth_client):
    page = (await auth_client.get("/dashboard")).text
    panel = re.search(r'<div id="menu-career".*?</div>\s*</div>', page, re.S).group()
    assert MESSAGE in panel and "<a " not in panel
    drawer = re.search(r"<details.*?</details>", page, re.S).group()
    assert "Career" in drawer and MESSAGE in drawer and "<a " not in drawer
    assert not CAREER_LINK.search(page)


@pytest.mark.parametrize("path", CAREER_PAGES)
async def test_career_pages_lead_to_the_message(auth_client, path):
    resp = await auth_client.get(path)
    assert resp.status_code == 303 and resp.headers["location"] == "/career"


async def test_career_page_shows_only_the_message_in_both_languages(auth_client):
    main = r"<main.*?</main>"
    page = re.search(main, (await auth_client.get("/career")).text, re.S).group()
    assert MESSAGE in page and "<a " not in page and "<button" not in page
    await auth_client.get("/lang/ar")
    page = re.search(main, (await auth_client.get("/career")).text, re.S).group()
    assert AR[MESSAGE] in page and MESSAGE not in page


async def test_a_page_left_open_moves_to_the_message(auth_client):
    resp = await auth_client.post("/cv/versions", headers={"HX-Request": "true"})
    assert resp.status_code == 204 and resp.headers["hx-redirect"] == "/career"


async def test_every_career_route_is_closed(auth_client):
    """Checked by asking each one, so a page added to a Career router later is covered too."""
    from app.api import career, jobs, outreach

    routes = [r for m in (career, jobs, outreach) for r in m.router.routes]
    assert len(routes) > 30
    for route in routes:
        path = re.sub(r"\{\w+\}", "x", route.path)
        for method in route.methods - {"HEAD"}:
            resp = await auth_client.request(method, path)
            if path.startswith("/api/"):
                assert resp.status_code == 404 and resp.json()["detail"] == CAREER_CLOSED, path
            else:
                assert resp.headers.get("location") == "/career", (method, path)


async def test_career_needs_login_first(client):
    for path in ("/career", "/jobs"):
        resp = await client.get(path)
        assert resp.status_code == 302 and resp.headers["location"].startswith("/login")


async def test_waiting_career_requests_are_out_of_reach(auth_client, db):
    user = await _user(db)
    for kind in ("gmail.send", "profile.apply", "calendar.create_events"):
        await approvals.create(db, user, action_type=kind, title=kind, preview="p", payload={})
    await db.commit()
    assert [a.action_type for a in await approvals.list_for_user(db, user)] == [
        "calendar.create_events"
    ]
    assert await approvals.pending_count(db, user) == 1
    email = (
        await db.execute(select(ApprovalRequest).where(ApprovalRequest.action_type == "gmail.send"))
    ).scalar_one()
    assert (await auth_client.post(f"/approvals/{email.id}/approve")).status_code == 404


async def test_career_reminders_are_hidden(auth_client, db):
    user = await _user(db)
    for kind in ("follow_up", "deadline"):
        db.add(
            Notification(
                user_id=user.id, kind=kind, dedupe_key=kind, title=kind, body="b", link="/schedule"
            )
        )
    await db.commit()
    assert [n.kind for n in await notifications.unread(db, user)] == ["deadline"]


async def test_career_opens_again_with_the_setting(auth_client, career_on):
    page = (await auth_client.get("/career")).headers["location"]
    assert page == "/jobs" and (await auth_client.get("/jobs")).status_code == 200


# ---------------------------------------------------------------- coach
@pytest.mark.parametrize("path", SITE)
async def test_no_page_mentions_the_coach(auth_client, path):
    page = (await auth_client.get(path)).text
    text = re.sub(r"<script.*?</script>|<[^>]+>", " ", page, flags=re.S)
    assert not re.search(r"\bcoach", text, re.I), path
    assert "chat.js" not in page and "show=coach" not in page
    assert not CAREER_LINK.search(page)


async def test_the_coach_is_off_the_dashboard(auth_client, db):
    for path in ("/dashboard", "/dashboard?show=coach", "/dashboard?edit=1"):
        assert 'data-widget="coach"' not in (await auth_client.get(path)).text
    assert (await auth_client.get("/chat")).headers["location"] == "/dashboard"
    assert (await auth_client.get("/chat/progress")).status_code == 404
    assert (await auth_client.post("/chat/reset")).status_code == 404
    resp = await auth_client.post("/api/v1/chat/messages", json={"message": "hi"})
    assert resp.status_code == 404


async def test_a_saved_layout_with_the_coach_still_works(auth_client, db):
    from app.services import profile_service

    profile = await profile_service.get_or_create_profile(db, await _user(db))
    profile.dashboard_layout = [
        {"key": "coach", "size": "full"},
        {"key": "roadmap", "size": "full"},
    ]
    await db.commit()
    page = (await auth_client.get("/dashboard")).text
    assert re.findall(r'data-widget="([a-z_]+)"', page) == ["roadmap"]


# ---------------------------------------------------------------- landing page
async def test_landing_page_flags_career_and_leaves_the_coach_out(client):
    page = (await client.get("/")).text
    main = re.search(r"<main.*?</main>", page, re.S).group()
    assert "coach" not in main.lower().replace("coach-", "")
    assert main.count(MESSAGE) == 1 and "Can I look for jobs here?" in main
    for claim in ("only after you approve", "Openings from public job boards", "matched jobs"):
        assert claim not in main, claim
