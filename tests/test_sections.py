"""The Career section: which parts are open and which of those say "Under Development" (a label:
everything works), what a part closed with CAREER_OPEN shows, and that the LinkedIn profile part,
the career agent and the coach are not on the site."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import CAREER_PARTS, Settings, get_settings
from app.core.deps import CAREER_CLOSED
from app.core.i18n import AR
from app.models import (
    ApprovalRequest,
    JobMatch,
    JobMatchStatus,
    JobPosting,
    Notification,
    OutreachMessage,
    User,
)
from app.services import approvals, notifications

MESSAGE = "In future development"
IN_PROGRESS = "Under Development"  # a label on an open part
OPEN = ("jobs", "applications", "cv", "outreach")
LABELLED = ("cv", "outreach")  # open, with the label
HIDDEN = ("linkedin", "agent")  # not mentioned at all
CLOSED = "outreach"  # what the tests below close to see the message instead
HIDDEN_LINK = re.compile(r'(?:href|action)="/(?:agent|profile/optimize|profile/drafts)')
CLOSED_LINK = re.compile(r'(?:href|action)="/(?:outreach|agent|profile/optimize|profile/drafts)')
SITE = (
    "/dashboard", "/dashboard?edit=1", "/profile", "/profile/edit", "/assessment", "/documents",
    "/settings", "/approvals", "/welcome/about", "/schedule", "/roadmap", "/library", "/resources",
    "/jobs", "/applications", "/cv", "/outreach",
)  # fmt: skip


@pytest.fixture
def outreach_closed(monkeypatch):
    monkeypatch.setattr(get_settings(), "career_open", "jobs,applications,cv")


@pytest.fixture
def agent_open(monkeypatch):
    monkeypatch.setattr(get_settings(), "career_open", ",".join((*OPEN, "agent")))


def _main(page: str) -> str:
    return re.search(r"<main.*?</main>", page, re.S).group()


async def _user(db) -> User:
    return (await db.execute(select(User))).scalar_one()


async def _saved_job(db) -> JobMatch:
    job = JobPosting(
        provider="arbeitnow", external_id="1", title="Junior Python Developer", company="Acme",
        url="https://jobs.example.com/1", description="Write to hiring@acme.example to apply.",
    )  # fmt: skip
    db.add(job)
    await db.flush()
    match = JobMatch(
        user_id=(await _user(db)).id, job_id=job.id, score=80, status=JobMatchStatus.SAVED,
        explanation="It fits.",
    )  # fmt: skip
    db.add(match)
    await db.commit()
    return match


def test_what_is_open_by_default():
    fields = Settings.model_fields
    assert fields["career_open"].default == ",".join(OPEN)
    assert fields["coach_enabled"].default is False
    assert {*OPEN, *HIDDEN} == CAREER_PARTS.keys()
    assert get_settings().career_parts_in_progress == {*LABELLED}


def test_career_open_takes_a_list_all_or_nothing():
    def parts(value):
        return Settings(_env_file=None, career_open=value).career_parts_open

    assert parts(" Jobs, cv ,") == {"jobs", "cv"} and parts("") == frozenset()
    assert parts("all") == CAREER_PARTS.keys()
    with pytest.raises(ValidationError, match="unknown parts: cvs"):  # a typo isn't ignored
        parts("jobs,cvs")


# ---------------------------------------------------------------- career: the menu
async def test_the_menu_lists_the_parts_and_flags_a_closed_one(auth_client, outreach_closed):
    page = (await auth_client.get("/dashboard")).text
    panel = re.search(r'<div id="menu-career".*?</ul>', page, re.S).group()
    drawer = re.search(r'<div id="mobile-menu".*', page, re.S).group()
    for menu in (panel, drawer):
        links = dict(re.findall(r'<a href="(/[^"]*)"[^>]*>(.*?)</a>', menu, re.S))
        for part in ("jobs", "applications", "cv"):
            assert MESSAGE not in links[CAREER_PARTS[part][0]], part
        assert MESSAGE in links[f"/career/{CLOSED}"]
        assert CAREER_PARTS[CLOSED][1] in links[f"/career/{CLOSED}"]
    assert panel.count("<a ") == len(OPEN) and page.count(MESSAGE) == 2
    assert not CLOSED_LINK.search(page)


async def test_a_flagged_part_is_marked_as_the_current_page(auth_client, outreach_closed):
    page = (await auth_client.get("/career/outreach")).text
    assert re.search(r'<a href="/career/outreach" class="nav-item[^"]*" aria-current="page"', page)
    assert re.search(r'class="nav-link nav-link-active"[^>]*aria-controls="menu-career"', page)


# ---------------------------------------------------------------- career: closed parts
@pytest.mark.parametrize("path", ("/outreach", "/outreach/1/cv.pdf"))
async def test_closed_pages_lead_to_their_message(auth_client, outreach_closed, path):
    resp = await auth_client.get(path)
    assert resp.status_code == 303
    assert resp.headers["location"] == f"/career/{CLOSED}"


async def test_a_closed_part_shows_only_the_message_in_both_languages(auth_client, outreach_closed):
    label = CAREER_PARTS[CLOSED][1]
    page = _main((await auth_client.get(f"/career/{CLOSED}")).text)
    assert MESSAGE in page and f"The {label} section isn't open yet." in page
    assert "<a " not in page and "<button" not in page
    await auth_client.get("/lang/ar")
    page = _main((await auth_client.get(f"/career/{CLOSED}")).text)
    assert AR[MESSAGE] in page and AR[label] in page and MESSAGE not in page


async def test_the_message_page_exists_only_for_closed_parts(auth_client):
    for part in OPEN:
        resp = await auth_client.get(f"/career/{part}")
        assert resp.status_code == 303 and resp.headers["location"] == CAREER_PARTS[part][0]
    assert (await auth_client.get("/career/nothing")).status_code == 404
    assert (await auth_client.get("/career")).headers["location"] == "/jobs"


async def test_a_page_left_open_moves_to_the_message(auth_client, outreach_closed):
    resp = await auth_client.post("/outreach/stop-list", headers={"HX-Request": "true"})
    assert resp.status_code == 204 and resp.headers["hx-redirect"] == "/career/outreach"


async def test_every_route_of_a_closed_part_is_closed(auth_client, outreach_closed):
    """Checked by asking each one, so a page added to a closed part later is covered too."""
    from app.api import career, outreach

    routers = {
        "outreach": outreach.router,
        "linkedin": career.linkedin_router,
        "agent": career.agent_router,
    }
    assert tuple(routers) == (CLOSED, *HIDDEN)
    for part, router in routers.items():
        assert router.routes, part
        for route in router.routes:
            path = re.sub(r"\{\w+\}", "x", route.path)
            for method in route.methods - {"HEAD"}:
                resp = await auth_client.request(method, path)
                if part in HIDDEN:
                    assert resp.status_code == 404 and "location" not in resp.headers, path
                elif path.startswith("/api/"):
                    assert resp.status_code == 404 and resp.json()["detail"] == CAREER_CLOSED, path
                else:
                    assert resp.headers.get("location") == f"/career/{part}", (method, path)


@pytest.mark.parametrize("path", ("/", *SITE))
async def test_the_hidden_parts_are_not_mentioned(auth_client, path):
    for lang in ("en", "ar"):
        await auth_client.get(f"/lang/{lang}")
        page = (await auth_client.get(path)).text
        assert not HIDDEN_LINK.search(page), (path, lang)
        assert not re.search(r"\bagent\b", re.sub(r"<[^>]+>", " ", _main(page)), re.I), path
        assert "الوكيل" not in page, path
        for part in HIDDEN:
            label = CAREER_PARTS[part][1]
            assert (AR[label] if lang == "ar" else label) not in page, (path, lang)
            assert f"/career/{part}" not in page, (path, lang)


@pytest.mark.parametrize("part", HIDDEN)
async def test_a_hidden_part_opens_with_the_setting(auth_client, monkeypatch, part):
    page = CAREER_PARTS[part][0]
    for path in (f"/career/{part}", page):
        assert (await auth_client.get(path)).status_code == 404
    monkeypatch.setattr(get_settings(), "career_open", f"jobs,{part}")
    menu = (await auth_client.get("/dashboard")).text
    assert f'<a href="{page}"' in menu and f"/career/{part}" not in menu
    assert (await auth_client.get(page)).status_code == 200


async def test_career_needs_login_first(client):
    for path in ("/career", "/career/outreach", "/career/agent", "/agent", "/jobs", "/cv"):
        resp = await client.get(path)
        assert resp.status_code == 302 and resp.headers["location"].startswith("/login")


# ---------------------------------------------------------------- career: open parts
async def test_open_parts_lead_nowhere_closed(auth_client, db, outreach_closed):
    from app.services import cv

    match = await _saved_job(db)
    version = await cv.save_version(db, await _user(db), None, "For Acme")
    db.add(
        OutreachMessage(
            user_id=match.user_id, job_match_id=match.id, channel="email", subject="Old draft",
            body="b", to_email="hiring@acme.example",
        )
    )  # fmt: skip
    await db.commit()
    for path in ("/jobs", "/applications", f"/applications/{match.id}"):
        resp = await auth_client.get(path)
        assert resp.status_code == 200 and "Junior Python Developer" in resp.text, path
        main = re.search(r"<main.*?</main>", resp.text, re.S).group()
        assert not CLOSED_LINK.search(main) and "/messages" not in main, path
        assert "Draft an email" not in main and "Old draft" not in main
    assert "CV to send" in main and f'<option value="{version.id}"' in main  # the tracker's page
    for path in ("/cv", f"/cv/{version.id}"):
        resp = await auth_client.get(path)
        assert resp.status_code == 200 and not CLOSED_LINK.search(resp.text), path
    assert "Track this job" in (await auth_client.get("/jobs")).text
    resp = await auth_client.post(f"/applications/{match.id}/messages")
    assert resp.headers["location"] == "/career/outreach"


async def test_tracking_a_job_keeps_the_cv_chosen_earlier(auth_client, db, monkeypatch):
    from app.services import cv

    monkeypatch.setattr(get_settings(), "career_open", "jobs,applications")  # no CV choice shown

    match = await _saved_job(db)
    version = await cv.save_version(db, await _user(db), None, "For Acme")
    match.cv_version_id = version.id
    await db.commit()
    resp = await auth_client.post(
        f"/applications/{match.id}",
        data={"status": "applied", "notes": "Sent on Monday", "follow_up_at": "2027-01-10"},
    )
    assert resp.status_code == 303
    await db.refresh(match)
    assert match.status == JobMatchStatus.APPLIED and match.notes == "Sent on Monday"
    assert match.cv_version_id == version.id


async def test_requests_from_closed_parts_are_out_of_reach(auth_client, db, outreach_closed):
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


async def test_only_reminders_that_open_a_closed_page_are_hidden(auth_client, db, outreach_closed):
    user = await _user(db)
    for link in ("/outreach/1", "/applications/1", "/schedule", None):
        db.add(
            Notification(
                user_id=user.id, kind="follow_up", dedupe_key=str(link), title="t", body="b",
                link=link,
            )
        )  # fmt: skip
    await db.commit()
    links = {n.link for n in await notifications.unread(db, user)}
    assert links == {"/applications/1", "/schedule", None}


async def test_every_part_opens_with_the_setting(auth_client, career_on):
    for part, (page, _) in CAREER_PARTS.items():
        assert (await auth_client.get(f"/career/{part}")).headers["location"] == page
        assert (await auth_client.get(page)).status_code == 200, part
    assert MESSAGE not in (await auth_client.get("/dashboard")).text


# ---------------------------------------------------------------- coach
@pytest.mark.parametrize("path", SITE)
async def test_no_page_mentions_the_coach(auth_client, path):
    page = (await auth_client.get(path)).text
    text = re.sub(r"<script.*?</script>|<[^>]+>", " ", page, flags=re.S)
    assert not re.search(r"\bcoach", text, re.I), path
    assert "chat.js" not in page and "show=coach" not in page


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
async def test_landing_page_promises_only_what_is_open(client, monkeypatch):
    page = (await client.get("/")).text
    main = re.search(r"<main.*?</main>", page, re.S).group()
    assert "coach" not in main.lower().replace("coach-", "")
    for claim in (
        "Openings from public job boards",
        "Every job you save",
        "track your applications",
        "tailored per job",
        "only after you approve",
    ):
        assert claim in main, claim
    for claim in (
        MESSAGE, "text to copy", "prepares drafts", "the app never contacts anyone for you",
    ):  # fmt: skip
        assert claim not in main, claim

    monkeypatch.setattr(get_settings(), "career_open", "jobs,applications,cv")
    main = _main((await client.get("/")).text)
    assert main.count(MESSAGE) == 1
    assert "the app never contacts anyone for you" in main
    assert "only after you approve" not in main


async def test_landing_page_with_every_career_part_closed(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "career_open", "")
    main = re.search(r"<main.*?</main>", (await client.get("/")).text, re.S).group()
    assert main.count(MESSAGE) == len(OPEN) and "Can I look for jobs here?" in main
    assert "matching jobs" not in main and "Turn your progress into applications" not in main


async def test_the_label_is_in_the_menus_and_on_the_landing_page(auth_client):
    def labelled(page: str, label: str) -> list[str]:
        item = r'<a href="(/[^"]*)" class="(?:nav-item|mobile-link)[^>]*>(.*?)</a>'
        return [href for href, text in re.findall(item, page, re.S) if label in text]

    pages = [CAREER_PARTS[part][0] for part in LABELLED]
    for lang, label in (("en", IN_PROGRESS), ("ar", AR[IN_PROGRESS])):
        await auth_client.get(f"/lang/{lang}")
        page = (await auth_client.get("/dashboard")).text
        assert labelled(page, label) == pages * 2  # the menu, then the list on a phone
        assert _main((await auth_client.get("/")).text).count(label) == len(LABELLED)


async def test_a_labelled_cv_still_works(auth_client):
    assert (await auth_client.post("/cv/versions", data={"title": "First"})).status_code == 303
    page = (await auth_client.get("/cv")).text
    version = re.search(r'href="(/cv/[0-9a-f-]{36})"', page).group(1)
    for path in ("/cv", version):
        main = _main((await auth_client.get(path)).text)
        assert IN_PROGRESS in main and "disabled" not in main
        for kind in ("pdf", "docx"):  # the label changes nothing: files still download
            assert (await auth_client.get(f"{path}/download.{kind}")).status_code == 200


async def test_labelled_outreach_still_works(auth_client, db):
    match = await _saved_job(db)
    main = _main((await auth_client.get("/outreach")).text)
    assert IN_PROGRESS in main and "disabled" not in main

    resp = await auth_client.post(
        f"/applications/{match.id}/messages", data={"to_email": "hiring@acme.example"}
    )
    link = resp.headers["location"]
    assert resp.status_code == 303 and re.fullmatch(r"/outreach/[0-9a-f-]{36}", link)
    main = _main((await auth_client.get(link)).text)
    assert IN_PROGRESS in main and "Review and send" in main and "I sent it myself" in main
    assert (await auth_client.post(f"{link}/manual")).status_code == 303
    assert "Mark as replied" in (await auth_client.get(link)).text
    assert (await auth_client.post(f"{link}/replied", data={"stop": "1"})).status_code == 303
    assert "hiring@acme.example" in (await auth_client.get("/outreach")).text


async def test_the_agent_still_works_when_opened(auth_client, monkeypatch, agent_open):
    from app.agents import career_agent, llm

    monkeypatch.setattr(llm, "llm_configured", lambda: True)
    started = []

    async def run(task_id: str) -> None:
        started.append(task_id)

    monkeypatch.setattr(career_agent, "run_task", run)
    main = _main((await auth_client.get("/agent")).text)
    assert IN_PROGRESS in main and 'action="/agent/tasks"' in main
    assert "Draft an email to the recruiter" in main and "LinkedIn" not in main
    resp = await auth_client.post("/agent/tasks", data={"request": "What should I improve?"})
    assert resp.headers["location"] == f"/agent/tasks/{started[0]}"
    assert IN_PROGRESS in _main((await auth_client.get(resp.headers["location"])).text)


async def test_the_agent_without_an_ai_says_so_plainly_on_the_live_site(
    auth_client, monkeypatch, agent_open
):
    assert "ANTHROPIC_API_KEY" in _main((await auth_client.get("/agent")).text)
    monkeypatch.setattr(get_settings(), "app_env", "production")
    main = _main((await auth_client.get("/agent")).text)
    assert "isn't connected on this site yet" in main and "ANTHROPIC_API_KEY" not in main
    assert 'href="/cv"' in main  # doing it yourself still works


async def test_the_agent_only_uses_tools_of_open_parts(auth_client, db, monkeypatch, agent_open):
    """The LinkedIn profile part is hidden, so a draft for it could never be opened."""
    from app.agents import tools

    assert tools.TOOL_PARTS.keys() <= tools.REGISTRY.keys()
    assert set(tools.TOOL_PARTS.values()) <= CAREER_PARTS.keys()
    names = {s["name"] for s in tools.specs()}
    assert names == tools.REGISTRY.keys() - {"draft_profile_update"}
    ok, out, _ = await tools.execute(db, await _user(db), "draft_profile_update", {})
    assert not ok and "Unknown tool" in out["error"]
    monkeypatch.setattr(get_settings(), "career_open", "all")
    assert "draft_profile_update" in {s["name"] for s in tools.specs()}


async def test_a_closed_part_never_says_under_development(auth_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "career_open", "jobs")
    page = (await auth_client.get("/dashboard")).text
    assert IN_PROGRESS not in page and "/career/cv" in page


async def test_the_parts_keep_their_order(auth_client):
    page = (await auth_client.get("/dashboard")).text
    items = re.findall(r'<a href="(/[^"]*)" class="(?:nav-item|mobile-link)', page)
    order = [CAREER_PARTS[part][0] for part in OPEN]  # the CV next to Applications
    career = [i for i in items if i in order or "/career/" in i]
    assert career == order * 2  # the menu, then the same list on a phone

    landing = (await auth_client.get("/")).text
    cards = [landing.index(f">{name}</p>") for name in ("Applications", "CV", "Recruiter emails")]
    assert cards == sorted(cards)
