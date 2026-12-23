"""Roadmap planning (pure) and the generate / view flow over HTTP."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app.agents import llm
from app.models import Profile, Roadmap, Skill, SkillLevel, SkillSource
from app.schemas.roadmap import RoadmapNarrative, StageNarrative
from app.services import roadmap as rs
from app.services import taxonomy_service
from tests.conftest import register


def item(key, current, required, *, core=True, order=0):
    return {
        "skill_key": key,
        "name": key.title(),
        "current": current,
        "required": required,
        "is_core": core,
        "sort_order": order,
    }


# ---------------------------------------------------------------- pure planner
def test_gap_steps_are_split_across_the_three_stages():
    stages = rs.plan_stage_targets(
        [
            item("syntax", "none", "advanced", order=1),
            item("sql", "beginner", "intermediate", order=2),
            item("docker", "none", "beginner", core=False, order=3),
            item("git", "advanced", "intermediate", order=4),  # already met
        ]
    )
    assert [(t["skill_key"], t["to"]) for t in stages[1]] == [("syntax", "beginner")]
    assert [(t["skill_key"], t["to"]) for t in stages[2]] == [
        ("syntax", "intermediate"),
        ("sql", "intermediate"),
    ]
    assert [(t["skill_key"], t["to"], t["optional"]) for t in stages[3]] == [
        ("syntax", "advanced", False),
        ("docker", "beginner", True),  # nice-to-have goes last, optional
    ]
    assert [t["hours"] for t in stages[1] + stages[2]] == [10, 20, 20]
    assert stages[3][0]["hours"] == 35


def test_soft_skills_take_half_the_time():
    stages = rs.plan_stage_targets([item("soft.communication", "none", "beginner")])
    assert stages[1][0]["hours"] == 5


def test_schedule_respects_weekly_capacity_and_keeps_all_hours():
    work = [
        {"kind": "learn", "label": "A", "hours": 10},
        {"kind": "project", "label": "P", "hours": 7},
    ]
    weeks = rs.schedule(work, 6, start_week=4)
    assert [w["week"] for w in weeks] == [4, 5, 6]
    assert [w["hours"] for w in weeks] == [6, 6, 5]
    assert sum(i["hours"] for w in weeks for i in w["items"]) == 17
    assert weeks[1]["items"] == [
        {"kind": "learn", "label": "A", "hours": 4},
        {"kind": "project", "label": "P", "hours": 2},
    ]


def test_python_from_scratch_at_six_hours_a_week():
    """The spec example: a complete beginner, 6 h/week, gets a realistic week-by-week plan."""
    items = [
        item("python.syntax", "none", "advanced", order=1),
        item("python.functions", "none", "intermediate", order=2),
        item("db.sql", "none", "intermediate", order=3),
        item("tools.git", "none", "intermediate", order=4),
    ]
    plan = rs.build_plan(items, 6)
    s1, s2, s3 = plan["stages"]
    assert s1["learn_hours"] == 40 and s1["hours"] == 40 + 8 + 2
    assert s1["weeks"] == 9 and s1["start_week"] == 1 and s1["end_week"] == 9
    assert s2["start_week"] == 10  # stages follow each other, each on a fresh week
    assert s3["skill_targets"][0]["to"] == "advanced"
    assert plan["total_hours"] == 50 + (80 + 15 + 2) + (35 + 25 + 2)
    assert plan["total_weeks"] == sum(-(-s["hours"] // 6) for s in plan["stages"])
    for stage in plan["stages"]:
        assert all(w["hours"] <= 6 for w in stage["weekly_plan"])
        assert sum(w["hours"] for w in stage["weekly_plan"]) == stage["hours"]
        kinds = [i["kind"] for w in stage["weekly_plan"] for i in w["items"]]
        assert kinds[-1] == "checkpoint" and "project" in kinds


def test_a_stage_with_nothing_to_learn_is_complete():
    plan = rs.build_plan([item("sql", "beginner", "intermediate")], 5)
    assert plan["stages"][0]["complete"] is True and plan["stages"][0]["weeks"] == 0
    assert plan["stages"][1]["complete"] is False and plan["stages"][1]["start_week"] == 1
    assert plan["stages"][2]["complete"] is True


def test_feasibility_against_goal_date():
    today = date(2026, 1, 1)
    ok = rs.feasibility(100, 20, 5, today + timedelta(weeks=30), today)
    assert ok["on_track"] is True and ok["finish_date"] == "2026-05-21"
    late = rs.feasibility(100, 20, 5, today + timedelta(weeks=10), today)
    assert late["on_track"] is False and late["hours_needed_per_week"] == 10
    assert rs.feasibility(100, 20, 5, None, today)["on_track"] is None


def test_template_narrative_covers_every_stage():
    plan = rs.build_plan([item("python.syntax", "none", "advanced")], 5)
    words = rs.template_narrative("python_developer", plan, "Python Developer")
    assert len(words["stages"]) == 3
    assert words["stages"][0]["project_title"] == "Command-line expense tracker"
    assert "Python.Syntax" in words["stages"][0]["objectives"][0]
    assert str(plan["total_weeks"]) in words["summary"]


# ---------------------------------------------------------------- HTTP flow
async def _set_profile(client, **fields):
    resp = await client.patch("/api/v1/me/profile", json=fields)
    assert resp.status_code == 200, resp.text


async def test_generate_roadmap_and_view_it(auth_client, seeded):
    await _set_profile(
        auth_client,
        status="job_seeker",
        target_role="Python developer",
        weekly_hours=6,
        goal_date=(date.today() + timedelta(weeks=26)).isoformat(),
    )
    page = await auth_client.get("/roadmap")
    assert "Build your roadmap" in page.text and 'value="python_developer" selected' in page.text

    resp = await auth_client.post(
        "/roadmap", data={"role_key": "python_developer", "weekly_hours": "6"}
    )
    assert resp.status_code == 303

    data = (await auth_client.get("/api/v1/roadmap")).json()
    assert data["target_role"] == "Python Developer" and data["weekly_hours"] == 6
    assert [s["order"] for s in data["stages"]] == [1, 2, 3]
    assert [s["status"] for s in data["stages"]] == ["active", "locked", "locked"]
    assert data["prompt_version"] == "template.v1"
    report = data["gap_report"]
    assert report["readiness"] == 0 and report["counts"]["met"] == 0
    assert report["schedule"]["on_track"] is False  # 26 weeks is not enough from zero
    assert report["schedule"]["hours_needed_per_week"] > 6
    assert data["total_weeks"] == sum(s["estimated_weeks"] for s in data["stages"])

    page = await auth_client.get("/roadmap")
    assert "Gap analysis" in page.text and "Command-line expense tracker" in page.text
    # Objectives, skills, project and milestones are grouped; the weekly plan has its own page.
    for group in ("Objectives", "Skills in this stage", "Project", "Milestones"):
        assert group in page.text, group
    assert 'href="/roadmap/weeks?stage=1"' in page.text and "Week 1<" not in page.text
    weeks = await auth_client.get("/roadmap/weeks")
    assert weeks.status_code == 200 and 'id="week-1"' in weeks.text and "This week" in weeks.text
    one = await auth_client.get("/roadmap/weeks?stage=2")
    assert 'id="weeks-stage-2"' in one.text and 'id="weeks-stage-1"' not in one.text
    dash = await auth_client.get("/dashboard")
    assert "Roadmap: Python Developer" in dash.text


async def test_assessed_skills_shrink_the_plan_and_mark_stages_done(auth_client, seeded):
    await _set_profile(auth_client, target_role="Frontend developer", weekly_hours=10)
    first = (await auth_client.post("/api/v1/roadmap", json={})).json()

    seeded.expire_all()
    user_id = (await seeded.execute(select(Profile))).scalar_one().user_id
    skills = {s.key: s for s in (await seeded.execute(select(Skill))).scalars()}
    for key in (
        "web.html_css",
        "web.javascript",
        "web.react",
        "web.http_apis",
        "tools.git",
        "soft.teamwork",
    ):
        await taxonomy_service.upsert_user_skill(
            seeded, user_id, skills[key], SkillLevel.INTERMEDIATE, SkillSource.ASSESSMENT
        )
    await seeded.commit()

    page = await auth_client.get("/roadmap")
    assert "skill levels changed since this roadmap was built" in page.text

    second = (await auth_client.post("/api/v1/roadmap", json={})).json()
    assert second["total_weeks"] < first["total_weeks"]
    statuses = [s["status"] for s in second["stages"]]
    assert statuses[:2] == ["completed", "completed"] and statuses[2] == "active"
    assert second["gap_report"]["readiness"] > 50

    seeded.expire_all()
    roadmaps = (await seeded.execute(select(Roadmap))).scalars().all()
    assert sum(r.is_active for r in roadmaps) == 1 and len(roadmaps) == 2


async def test_ai_wording_is_used_but_structure_stays_deterministic(
    auth_client, seeded, monkeypatch
):
    seen = {}

    async def fake_parse(schema, *, system, content, **_):
        seen["content"] = content
        assert schema is RoadmapNarrative
        stage = StageNarrative(
            title="Python foundations",
            description="You will write small programs.",
            objectives=["Write functions", "Use lists and dicts"],
            project_title="Recipe scaler",
            project_description="Scale recipe quantities.",
            deliverables=["CLI", "Tests"],
            milestones=["Finish topics", "Pass the stage check"],
        )
        return RoadmapNarrative(summary="A plan made for you.", stages=[stage, stage, stage])

    monkeypatch.setattr(llm, "llm_configured", lambda: True)
    monkeypatch.setattr(llm, "parse_structured", fake_parse)
    await _set_profile(auth_client, target_role="Python developer", weekly_hours=6)
    data = (await auth_client.post("/api/v1/roadmap", json={})).json()
    assert data["prompt_version"] == "roadmap.v1" and data["summary"] == "A plan made for you."
    assert data["stages"][0]["name"] == "Python foundations"
    assert data["stages"][0]["projects"][0]["title"] == "Recipe scaler"
    assert data["stages"][0]["projects"][0]["hours"] == 8  # hours come from the planner
    assert '"weekly_hours": 6' in seen["content"]


async def test_ai_failure_falls_back_to_template(auth_client, seeded, monkeypatch):
    async def broken(*_a, **_k):
        raise llm.LLMError("down")

    monkeypatch.setattr(llm, "llm_configured", lambda: True)
    monkeypatch.setattr(llm, "parse_structured", broken)
    await _set_profile(auth_client, target_role="Data analyst", weekly_hours=8)
    data = (await auth_client.post("/api/v1/roadmap", json={})).json()
    assert data["prompt_version"] == "template.v1"
    assert data["stages"][0]["projects"][0]["title"] == "Personal spending analysis"


async def test_unknown_role_and_bad_hours_are_reported(auth_client, seeded):
    await _set_profile(auth_client, target_role="Astronaut")
    resp = await auth_client.post("/api/v1/roadmap", json={})
    assert resp.status_code == 422 and "Choose a target role" in resp.json()["detail"]
    page = await auth_client.post(
        "/roadmap", data={"role_key": "python_developer", "weekly_hours": "500"}
    )
    assert page.status_code == 422 and "from 1 to 80" in page.text
    gaps = await auth_client.get("/api/v1/roadmap/gaps", params={"role_key": "data_analyst"})
    assert gaps.status_code == 200 and gaps.json()["role_name"] == "Data Analyst"
    assert (await auth_client.get("/api/v1/roadmap")).status_code == 404


async def test_generating_sets_profile_hours_and_roadmaps_are_private(auth_client, client, seeded):
    await auth_client.post("/roadmap", data={"role_key": "backend_developer", "weekly_hours": "12"})
    profile = (await auth_client.get("/api/v1/me/profile")).json()
    assert profile["weekly_hours"] == 12 and profile["target_role"].startswith("Backend Developer")

    auth_client.cookies.clear()
    await register(client, email="other@example.com")
    assert (await client.get("/api/v1/roadmap")).status_code == 404
    assert "Build your roadmap" in (await client.get("/roadmap")).text
