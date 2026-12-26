"""Dashboard widgets: default layout, edit mode, saved order, sizes, hiding and the coach."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import select

from app.models import Profile
from app.services import dashboard as dash

pytestmark = pytest.mark.usefixtures("coach_on")  # hidden for now; see test_sections.py


def _order(page: str) -> list[str]:
    return re.findall(r'data-widget="([a-z_]+)"', page)


async def _layout(db) -> list[dict]:
    db.expire_all()
    return (await db.execute(select(Profile))).scalar_one().dashboard_layout


async def _edit(client, action, key="", htmx=True):
    headers = {"HX-Request": "true"} if htmx else {}
    return await client.post(
        "/dashboard/layout", data={"action": action, "key": key}, headers=headers
    )


# ---------------------------------------------------------------- page
async def test_default_dashboard_has_the_coach_and_no_journey(auth_client):
    page = (await auth_client.get("/dashboard")).text
    assert _order(page) == [i["key"] for i in dash.DEFAULT_LAYOUT]
    assert _order(page)[0] == "coach" and 'id="chat-form"' in page and "/static/js/chat.js" in page
    assert "Your journey" not in page and "Available now" not in page
    assert "draggable" not in page and "Add widgets" not in page  # not in edit mode
    assert 'href="/dashboard?edit=1"' in page


async def test_edit_mode_shows_tools_and_hidden_widgets(auth_client):
    page = (await auth_client.get("/dashboard?edit=1")).text
    assert page.count('draggable="true"') == len(dash.DEFAULT_LAYOUT)
    assert 'aria-label="Move Coach up"' in page and "Hide Coach" in page
    assert "Add widgets" in page and 'aria-label="Add Waiting for you"' in page
    assert "inert" in page and "/static/js/dashboard.js" in page


# ---------------------------------------------------------------- edits
async def test_hide_add_move_resize_and_reset(auth_client, db):
    resp = await _edit(auth_client, "hide", "coach")
    assert resp.status_code == 200 and 'id="dashboard-widgets"' in resp.text
    assert "coach" not in _order(resp.text) and 'aria-label="Add Coach"' in resp.text
    assert [i["key"] for i in await _layout(db)][0] == "roadmap"

    resp = await _edit(auth_client, "show", "approvals")
    assert _order(resp.text)[-1] == "approvals"
    resp = await _edit(auth_client, "top", "approvals")
    assert _order(resp.text)[0] == "approvals"
    resp = await _edit(auth_client, "down", "approvals")
    assert _order(resp.text)[:2] == ["roadmap", "approvals"]

    await _edit(auth_client, "resize", "roadmap")
    sizes = {i["key"]: i["size"] for i in await _layout(db)}
    assert sizes["roadmap"] == "half" and sizes["approvals"] == "half"

    resp = await _edit(auth_client, "reset")
    assert _order(resp.text) == [i["key"] for i in dash.DEFAULT_LAYOUT]


async def test_edits_without_javascript_redirect_back(auth_client):
    resp = await _edit(auth_client, "hide", "profile", htmx=False)
    assert resp.status_code == 303 and resp.headers["location"] == "/dashboard?edit=1"
    assert "profile" not in _order((await auth_client.get("/dashboard")).text)


@pytest.mark.parametrize(("action", "key"), [("explode", "coach"), ("up", "nope"), ("up", "")])
async def test_impossible_edits_are_refused(auth_client, action, key):
    resp = await _edit(auth_client, action, key)
    assert resp.status_code == 422


async def test_drag_and_drop_order_is_saved(auth_client, db):
    order = ["background", "coach", "nope", "library"]
    resp = await auth_client.post("/dashboard/layout/order", json={"order": order})
    assert resp.status_code == 204
    keys = [i["key"] for i in await _layout(db)]
    assert keys[:3] == ["background", "coach", "library"] and "nope" not in keys
    assert len(keys) == len(dash.DEFAULT_LAYOUT)  # nothing lost
    assert _order((await auth_client.get("/dashboard")).text)[:3] == keys[:3]


async def test_layout_routes_need_login(client):
    assert (await _edit(client, "reset", htmx=False)).status_code == 302
    resp = await client.post("/dashboard/layout/order", json={"order": []})
    assert resp.status_code == 302


# ---------------------------------------------------------------- the coach moved here
async def test_hidden_coach_still_opens_from_old_links(auth_client):
    await _edit(auth_client, "hide", "coach")
    moved = await auth_client.get("/chat")
    assert moved.headers["location"] == "/dashboard?show=coach#coach"
    page = (await auth_client.get("/dashboard?show=coach")).text
    assert _order(page)[0] == "coach" and 'id="chat-form"' in page
    assert "coach" not in _order((await auth_client.get("/dashboard")).text)  # not saved


# ---------------------------------------------------------------- widget content
async def test_widgets_follow_the_setup_choices(auth_client, seeded):
    skills = ["python.syntax", "db.sql", "data.pandas"]
    assert (await auth_client.post("/welcome/skills", data={"skills": skills})).status_code == 303
    await auth_client.post("/welcome/formats", data={"formats": ["video"]})
    await _edit(auth_client, "show", "approvals")
    page = (await auth_client.get("/dashboard")).text
    assert 'href="/library?skill=python.syntax"' in page  # my skills + library link
    assert "In the formats you prefer." in page and " · Video · " in page  # a video pick
    assert "Nothing needs your approval" in page
    assert "Set my study times" in page  # schedule widget, before step 3
    assert ">Experience<" not in page and ">Certificates<" in page  # background: no experience


async def test_this_week_after_building_a_roadmap(auth_client, seeded):
    await auth_client.patch(
        "/api/v1/me/profile", json={"target_role": "Python developer", "weekly_hours": 6}
    )
    assert (await auth_client.post("/api/v1/roadmap", json={})).status_code == 201
    page = (await auth_client.get("/dashboard")).text
    assert "Week 1 of" in page and 'href="/roadmap/weeks#week-1"' in page
    assert "Roadmap: Python Developer" in page and 'href="/roadmap/weeks"' in page


# ---------------------------------------------------------------- pure layout rules
def test_normalise_keeps_known_widgets_once_with_valid_sizes():
    items = [
        {"key": "coach", "size": "tiny"},
        {"key": "coach", "size": "half"},
        {"key": "ghost"},
        "junk",
        {"key": "roadmap", "size": "half"},
    ]
    assert dash.normalise(items) == [
        {"key": "coach", "size": "full"},
        {"key": "roadmap", "size": "half"},
    ]
    assert dash.normalise(None) == dash.DEFAULT_LAYOUT
    assert dash.normalise([]) == []  # an emptied dashboard stays empty


def test_moves_stop_at_the_edges():
    items = dash.normalise(None)
    assert dash.apply(items, "up", "coach") == items
    assert dash.apply(items, "down", items[-1]["key"]) == items
    with pytest.raises(dash.LayoutError):
        dash.apply(items, "hide", "approvals")  # not shown
