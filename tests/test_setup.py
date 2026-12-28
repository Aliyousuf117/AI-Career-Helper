"""First-run setup wizard (/welcome): skills, formats, schedule; and roadmaps from chosen skills."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models import Profile
from app.services import setup


async def _signup(client, name="Sara Ali", email="sara@example.com"):
    resp = await client.post(
        "/auth/register",
        data={"email": email, "password": "s3cret-pass", "full_name": name, "accept_terms": "true"},
    )
    assert resp.status_code == 303, resp.text
    return resp


async def _profile(db) -> Profile:
    db.expire_all()
    return (await db.execute(select(Profile))).scalar_one()


SCHEDULE = {
    "timezone": "Asia/Muscat",
    "days": ["0", "2", "4"],
    "start": "18:00",
    "end": "20:00",
    "session_minutes": "60",
    "sessions_per_week": "4",
}


THREE = ["python.syntax", "db.sql", "data.excel"]


async def _finish(client, skills=tuple(THREE), formats=("video", "text")):
    resp = await client.post("/welcome/skills", data={"skills": list(skills)})
    assert resp.status_code == 303
    resp = await client.post("/welcome/formats", data={"formats": list(formats)})
    assert resp.status_code == 303
    return await client.post("/welcome/schedule", data=SCHEDULE)


# ---------------------------------------------------------------- the flow
async def test_new_account_goes_through_four_steps(client, seeded, db):
    resp = await _signup(client)
    assert resp.headers["location"] == "/welcome"  # setup first, then the dashboard
    assert (await client.get("/welcome")).headers["location"] == "/welcome/skills"

    page = (await client.get("/welcome/skills")).text
    assert "Hi Sara, let" in page and ">SA</span>" in page  # first name + initials avatar
    assert 'aria-current="step"' in page and "What do you want to learn?" in page
    assert 'value="python.syntax"' in page and ">Python</legend>" in page

    chosen = ["python.syntax", "nope", "db.sql", "data.excel"]
    resp = await client.post("/welcome/skills", data={"skills": chosen})
    assert resp.headers["location"] == "/welcome/formats"
    assert (await _profile(db)).learning_skills == THREE  # unknown dropped

    assert "How do you like to learn?" in (await client.get("/welcome/formats")).text
    resp = await client.post("/welcome/formats", data={"formats": ["text", "video", "bogus"]})
    assert resp.headers["location"] == "/welcome/schedule"
    assert (await _profile(db)).preferred_formats == ["video", "text"]

    assert "When can you study?" in (await client.get("/welcome/schedule")).text
    resp = await client.post("/welcome/schedule", data=SCHEDULE)
    assert resp.headers["location"] == "/welcome/about"  # step 4: getting to know you
    page = (await client.get("/welcome/about")).text
    assert "Getting to know you" in page and "Data Analyst" in page  # roles offered
    assert "Take the 5-minute level check when I finish" in page
    about = {"status": "job_seeker", "target_role": "Data analyst", "budget": "free"}
    resp = await client.post("/welcome/about", data={**about, "goal_date": "2030-06-30"})
    assert resp.headers["location"] == "/dashboard?welcome=done"
    p = await _profile(db)
    assert (p.status.value, p.target_role, p.budget.value) == ("job_seeker", "Data analyst", "free")
    assert p.goal_date.isoformat() == "2030-06-30"
    assert p.availability == {
        "days": [0, 2, 4],
        "start": "18:00",
        "end": "20:00",
        "session_minutes": 60,
        "sessions_per_week": 4,
    }
    assert p.timezone == "Asia/Muscat" and p.weekly_hours == 4 and p.setup_completed_at

    dash = (await client.get("/dashboard?welcome=done")).text
    assert "You're all set" in dash
    assert (await client.get("/welcome")).headers["location"] == "/dashboard"


async def test_each_step_explains_what_to_fix(client, seeded):
    await _signup(client)
    resp = await client.post("/welcome/skills", data={"skills": ["python.syntax", "db.sql"]})
    assert resp.status_code == 422 and "at least 3 skills" in resp.text  # 3 to 5
    six = ["python.syntax", "python.functions", "python.oop", "web.html_css", "db.sql", "tools.git"]
    resp = await client.post("/welcome/skills", data={"skills": six})
    assert resp.status_code == 422 and "up to 5" in resp.text
    assert resp.text.count(" checked>") >= 6  # the choices are kept on the page
    assert 'data-min="3" data-max="5"' in resp.text

    resp = await client.post("/welcome/formats", data={})
    assert resp.status_code == 422 and "at least one way" in resp.text

    bad_zone = {**SCHEDULE, "timezone": "Mars/Base"}
    resp = await client.post("/welcome/schedule", data=bad_zone)
    assert resp.status_code == 422 and "time zone" in resp.text
    too_busy = {**SCHEDULE, "sessions_per_week": "7"}  # 3 days x 2 one-hour slots = 6
    resp = await client.post("/welcome/schedule", data=too_busy)
    assert resp.status_code == 422 and "Only 6 sessions of 60 minutes fit" in resp.text
    assert 'value="7"' in resp.text  # what was typed stays

    resp = await client.post("/welcome/about", data={"status": "astronaut"})
    assert resp.status_code == 422 and "student or a job seeker" in resp.text
    resp = await client.post("/welcome/about", data={"goal_date": "2001-01-01"})
    assert resp.status_code == 422 and "Choose a goal date that hasn" in resp.text
    resp = await client.post("/welcome/about", data={"target_role": "x" * 130})
    assert resp.status_code == 422 and "under 120" in resp.text


async def test_skip_moves_to_the_next_step(client, seeded, db):
    await _signup(client)
    page = (await client.get("/welcome/skills")).text
    assert 'href="/welcome/formats"' in page and "Skip for now" in page  # skip goes on
    page = (await client.get("/welcome/formats")).text
    assert 'href="/welcome/schedule" class="text-sm' in page and "(skipped)" in page
    page = (await client.get("/welcome/schedule")).text
    assert 'href="/welcome/about" class="text-sm' in page  # step 3 skip goes to step 4
    page = (await client.get("/welcome/about")).text
    assert 'action="/welcome/skip"' in page  # skipping the last step finishes setup

    resp = await client.post("/welcome/skip")
    assert resp.headers["location"] == "/dashboard?welcome=skipped"
    p = await _profile(db)
    assert p.setup_completed_at and not p.learning_skills  # finished, nothing invented
    dash = (await client.get("/dashboard?welcome=skipped")).text
    assert "Setup finished" in dash
    assert "Choose skills" in dash  # the widgets still offer what was skipped
    assert (await client.get("/welcome")).headers["location"] == "/dashboard"


async def test_setup_comes_before_the_dashboard(client, seeded):
    async def opened(path="/dashboard"):
        resp = await client.get(path)
        return resp.headers["location"] if resp.status_code == 303 else resp.status_code

    await _signup(client)
    await client.post("/auth/logout")
    form = {"email": "sara@example.com", "password": "s3cret-pass"}
    assert (await client.post("/auth/login", data=form)).headers["location"] == "/"
    assert await opened() == "/welcome/skills"  # log in, then Dashboard: setup first
    assert await opened("/dashboard?edit=1") == "/welcome/skills"
    assert await opened("/library") == 200  # only the dashboard waits for setup
    await client.post("/welcome/skills", data={"skills": THREE})
    assert await opened() == await opened("/welcome") == "/welcome/formats"  # where it stopped
    await client.post("/welcome/formats", data={"formats": ["video"]})
    await client.post("/welcome/schedule", data=SCHEDULE)
    assert await opened() == "/welcome/about"
    await client.post("/welcome/about", data={"status": "student"})
    assert await opened() == 200

    await client.post("/auth/logout")  # finished once: it doesn't come back
    await client.post("/auth/login", data=form)
    assert await opened() == 200


async def test_finishing_can_go_straight_to_google_calendar(client, seeded, monkeypatch):
    from app.services import scheduling

    await _signup(client)
    monkeypatch.setattr(scheduling, "provider_enabled", lambda name: True)
    page = (await client.get("/welcome/schedule")).text
    assert "Connect Google Calendar next" in page
    resp = await client.post("/welcome/schedule", data={**SCHEDULE, "connect_calendar": "1"})
    assert resp.headers["location"] == "/auth/google/login?calendar=true&next=/welcome/about"


async def test_step_four_can_start_the_cv_review_or_level_check(client, seeded, db):
    await _signup(client)
    resp = await client.post("/welcome/about", data={"level_check": "1"})
    assert resp.headers["location"] == "/assessment"
    cv = b"Sara Ali - Python developer. Skills: Python, SQL, Git. Project: expense tracker."
    resp = await client.post(
        "/welcome/about",
        data={"status": "student"},
        files={"cv": ("cv.txt", cv, "text/plain")},
    )
    assert resp.status_code == 303 and resp.headers["location"].startswith("/documents/")
    review = await client.get(resp.headers["location"])
    assert review.status_code == 200 and "Python" in review.text


async def test_no_calendar_offer_when_google_is_not_set_up(client, seeded):
    await _signup(client)
    assert "Connect Google Calendar" not in (await client.get("/welcome/schedule")).text


async def test_setup_needs_login(client):
    resp = await client.get("/welcome/skills")
    assert resp.status_code == 302 and resp.headers["location"].startswith("/login")


async def test_schedule_page_edits_sessions_per_week(auth_client, seeded, db):
    data = {**SCHEDULE, "sessions_per_week": "2"}
    resp = await auth_client.post("/schedule/preferences", data=data)
    assert resp.status_code == 303
    assert (await _profile(db)).availability["sessions_per_week"] == 2
    resp = await auth_client.post("/schedule/preferences", data={**data, "sessions_per_week": "9"})
    assert resp.status_code == 422 and "Only 6 sessions" in resp.text


# ---------------------------------------------------------------- roadmap from chosen skills
async def test_roadmap_from_the_chosen_skills(client, seeded, db):
    await _signup(client)
    await _finish(client, skills=("db.sql", "data.excel", "data.statistics"))
    page = (await client.get("/roadmap")).text
    assert 'value="custom" selected' in page and "My chosen skills (3)" in page

    resp = await client.post("/api/v1/roadmap", json={"role_key": "custom"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["target_role"] == "My chosen skills" and data["role_key"] == "custom"
    planned = {t["skill_key"] for s in data["stages"] for t in s["skill_targets"]}
    assert planned and planned <= {"db.sql", "data.excel", "data.statistics"}
    items = data["gap_report"]["items"]
    assert {i["skill_key"] for i in items} == {"db.sql", "data.excel", "data.statistics"}
    assert all(i["required"] == "intermediate" for i in items)
    assert (await _profile(db)).target_role is None  # not overwritten with "My chosen skills"


async def test_custom_roadmap_needs_chosen_skills(auth_client, seeded):
    resp = await auth_client.post("/api/v1/roadmap", json={"role_key": "custom"})
    assert resp.status_code == 422 and "Choose the skills" in resp.json()["detail"]


# ---------------------------------------------------------------- helpers
@pytest.mark.parametrize(
    ("full_name", "email", "expected"),
    [
        ("Sara Ali", "s@example.com", "SA"),
        ("Sara", "s@example.com", "S"),
        ("Mohammed bin Rashid Al Maktoum", "m@example.com", "MM"),
        ("", "omar@example.com", "O"),
        ("سارة علي", "s@example.com", "سع"),
    ],
)
def test_initials(full_name, email, expected):
    assert setup.initials(SimpleNamespace(full_name=full_name, email=email)) == expected


def test_format_preferences_match_resources():
    video = {"fmt": "video", "media": ["video", "text"], "resource_type": "course"}
    docs = {"fmt": "text", "media": ["text", "code"], "resource_type": "reference"}
    book = {"fmt": "text", "media": ["text", "exercises"], "resource_type": "textbook"}
    assert setup.matches_format(["video"], **video) and not setup.matches_format(["video"], **docs)
    assert setup.matches_format(["documentation"], **docs)
    assert setup.matches_format(["text"], **book) and not setup.matches_format(["text"], **docs)
    assert not setup.matches_format(["interactive"], **docs)  # code to read is not hands-on
    lab = {"fmt": "text", "media": ["text", "code", "exercises"], "resource_type": "tutorial"}
    assert setup.matches_format(["interactive"], **lab)
    assert setup.matches_format(None, **book)  # no preference: everything fits


async def test_step_four_and_profile_offer_ready_made_roles(client, seeded):
    await _signup(client)
    page = (await client.get("/welcome/about")).text
    assert page.count("data-role-chip>") == 10
    assert 'value="Full-stack Developer"' in page and "DevOps and cloud" in page
    page = (await client.get("/profile/edit")).text
    assert page.count("data-role-chip>") == 10
    await client.get("/lang/ar")
    page = (await client.get("/welcome/about")).text
    assert "مهندس بيانات (مبتدئ)" in page and 'value="Data Engineer (Junior)"' in page
