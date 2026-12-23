"""Three-stage roadmap generation (chatbot step 6).

Structure and time are deterministic; only the wording may come from Claude.

Planning rules (`build_plan`):
- Each core skill gap is split into level steps. Stage 1 (Foundations) holds every climb
  to beginner, stage 2 every climb to intermediate, stage 3 every climb to advanced.
  Nice-to-have skills go to stage 3 as optional work.
- Effort per step: 10 h to reach beginner, 20 h to intermediate, 35 h to advanced
  (soft skills half). Each stage adds a portfolio project (8 / 15 / 25 h) and a 2 h
  stage check.
- Weeks = hours / the user's weekly hours, filled week by week in order, so
  "Python from scratch at 6 h/week" gives a concrete week-by-week plan.
- A stage with nothing left to learn is marked completed.
"""

from __future__ import annotations

import json
import logging
import math
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents import llm
from app.core.config import PROJECT_ROOT
from app.models import (
    Profile,
    Resource,
    ResourceStatus,
    Roadmap,
    SkillLevel,
    SkillSource,
    Stage,
    StageStatus,
    User,
    UserSkill,
)
from app.schemas.roadmap import RoadmapNarrative, StageNarrative
from app.services import gap_analysis, profile_service, taxonomy_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

PROMPT_VERSION = "roadmap.v1"
IDEAS_PATH = PROJECT_ROOT / "data" / "project_ideas.json"

LEVELS = [SkillLevel.NONE, SkillLevel.BEGINNER, SkillLevel.INTERMEDIATE, SkillLevel.ADVANCED]
HOURS_PER_STEP = {1: 10, 2: 20, 3: 35}
PROJECT_HOURS = {1: 8, 2: 15, 3: 25}
CHECKPOINT_HOURS = 2
STAGE_NAMES = {1: "Foundations", 2: "Building skills", 3: "Professional"}
STAGE_DESCRIPTIONS = {
    1: "Learn the core concepts and tools you'll use every day, practising each topic with "
    "small exercises.",
    2: "Apply the basics to realistic tasks and connect them into complete, working projects.",
    3: "Reach a professional standard and finish a portfolio project employers can review.",
}


# ================================================================ pure planning
def step_hours(skill_key: str, to_rank: int) -> int:
    hours = HOURS_PER_STEP[to_rank]
    return math.ceil(hours * 0.5) if skill_key.startswith("soft.") else hours


def plan_stage_targets(items: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Split every unmet requirement into level steps and assign them to stages 1-3."""
    stages: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: []}
    for item in items:
        cur = SkillLevel(item["current"]).rank
        req = SkillLevel(item["required"]).rank
        if req <= cur:
            continue
        base = {"skill_key": item["skill_key"], "name": item["name"], "_order": item["sort_order"]}
        if not item["is_core"]:
            hours = sum(step_hours(item["skill_key"], r) for r in range(cur + 1, req + 1))
            stages[3].append(
                {
                    **base,
                    "from": LEVELS[cur].value,
                    "to": LEVELS[req].value,
                    "hours": hours,
                    "optional": True,
                }
            )
            continue
        for rank in range(cur + 1, req + 1):
            stages[rank].append(
                {
                    **base,
                    "from": LEVELS[rank - 1].value,
                    "to": LEVELS[rank].value,
                    "hours": step_hours(item["skill_key"], rank),
                    "optional": False,
                }
            )
    for targets in stages.values():
        targets.sort(key=lambda t: (t["optional"], t["_order"]))
        for t in targets:
            t.pop("_order")
    return stages


def schedule(
    work: list[dict[str, Any]], weekly_hours: int, start_week: int
) -> list[dict[str, Any]]:
    """Fill weeks of `weekly_hours` with work items in order, splitting items across weeks."""
    weeks: list[dict[str, Any]] = []
    capacity = 0
    for item in work:
        left = item["hours"]
        while left > 0:
            if capacity == 0:
                weeks.append({"week": start_week + len(weeks), "hours": 0, "items": []})
                capacity = weekly_hours
            take = min(left, capacity)
            entry = {k: v for k, v in item.items() if k != "hours"}
            weeks[-1]["items"].append({**entry, "hours": take})
            weeks[-1]["hours"] += take
            left -= take
            capacity -= take
    return weeks


def build_plan(items: list[dict[str, Any]], weekly_hours: int) -> dict[str, Any]:
    """Deterministic stages, hours and week-by-week plan from a gap report's items."""
    targets = plan_stage_targets(items)
    stages: list[dict[str, Any]] = []
    week = 1
    for order in (1, 2, 3):
        stage_targets = targets[order]
        if not stage_targets:
            stages.append(
                {
                    "order": order,
                    "level": LEVELS[order].value,
                    "skill_targets": [],
                    "learn_hours": 0,
                    "project_hours": 0,
                    "hours": 0,
                    "weeks": 0,
                    "start_week": None,
                    "end_week": None,
                    "weekly_plan": [],
                    "complete": True,
                }
            )
            continue
        work = [
            {
                "kind": "learn",
                "skill_key": t["skill_key"],
                "label": f"{t['name']}: {t['from']} → {t['to']}"
                + (" (optional)" if t["optional"] else ""),
                "hours": t["hours"],
            }
            for t in stage_targets
        ]
        work.append({"kind": "project", "label": "Stage project", "hours": PROJECT_HOURS[order]})
        work.append({"kind": "checkpoint", "label": "Stage check", "hours": CHECKPOINT_HOURS})
        plan = schedule(work, weekly_hours, week)
        learn = sum(t["hours"] for t in stage_targets)
        stages.append(
            {
                "order": order,
                "level": LEVELS[order].value,
                "skill_targets": stage_targets,
                "learn_hours": learn,
                "project_hours": PROJECT_HOURS[order],
                "hours": learn + PROJECT_HOURS[order] + CHECKPOINT_HOURS,
                "weeks": len(plan),
                "start_week": week,
                "end_week": week + len(plan) - 1,
                "weekly_plan": plan,
                "complete": False,
            }
        )
        week += len(plan)
    return {
        "stages": stages,
        "total_hours": sum(s["hours"] for s in stages),
        "total_weeks": sum(s["weeks"] for s in stages),
        "weekly_hours": weekly_hours,
    }


def feasibility(
    total_hours: int, total_weeks: int, weekly_hours: int, goal: date | None, today: date
) -> dict[str, Any]:
    """Finish date, and whether the user's goal date is reachable at this pace."""
    out: dict[str, Any] = {
        "finish_date": (today + timedelta(weeks=total_weeks)).isoformat(),
        "goal_date": goal.isoformat() if goal else None,
        "on_track": None,
        "weeks_available": None,
        "hours_needed_per_week": None,
    }
    if goal:
        weeks_available = max(0, (goal - today).days // 7)
        out["weeks_available"] = weeks_available
        out["on_track"] = total_weeks <= weeks_available
        if not out["on_track"] and weeks_available:
            out["hours_needed_per_week"] = math.ceil(total_hours / weeks_available)
    return out


# ================================================================ wording
@lru_cache
def _ideas() -> dict[str, Any]:
    return dict(json.loads(IDEAS_PATH.read_text(encoding="utf-8")))


def template_narrative(
    role_key: str | None, plan: dict[str, Any], role_name: str
) -> dict[str, Any]:
    ideas = _ideas().get(role_key or "", _ideas()["default"])
    stages = []
    for s in plan["stages"]:
        idea = ideas[str(s["order"])]
        required = [t for t in s["skill_targets"] if not t["optional"]]
        optional = [t for t in s["skill_targets"] if t["optional"]]
        objectives = [f"Reach {t['to']} level in {t['name']}" for t in required[:5]]
        objectives += [f"Optional: get started with {t['name']}" for t in optional[:2]]
        last = "finish your roadmap" if s["order"] == 3 else "unlock the next stage"
        stages.append(
            {
                "title": STAGE_NAMES[s["order"]],
                "description": STAGE_DESCRIPTIONS[s["order"]],
                "objectives": objectives,
                "project_title": idea["title"],
                "project_description": idea["description"],
                "deliverables": idea["deliverables"],
                "milestones": [
                    f"Complete the learning topics ({s['learn_hours']} h)",
                    f"Build and publish the project: {idea['title']}",
                    f"Pass the stage check to {last}",
                ],
            }
        )
    if role_key == taxonomy_service.CUSTOM_ROLE_KEY:
        summary = (
            f"About {plan['total_weeks']} weeks at {plan['weekly_hours']} hours a week to take "
            "the skills you chose from where you are now to intermediate level."
        )
    else:
        summary = (
            f"About {plan['total_weeks']} weeks at {plan['weekly_hours']} hours a week to go "
            f"from where you are now to {role_name} readiness, in three stages."
        )
    return {"summary": summary, "stages": stages, "source": "template"}


def _usable(n: StageNarrative) -> bool:
    return bool(
        n.title.strip()
        and n.description.strip()
        and n.project_title.strip()
        and 1 <= len([o for o in n.objectives if o.strip()]) <= 8
        and n.milestones
    )


async def ai_narrative(
    plan: dict[str, Any], profile: Profile, role: taxonomy_service.AnyRole, report: dict[str, Any]
) -> dict[str, Any] | None:
    """Ask Claude to word the plan. Returns None (caller uses the template) on any problem."""
    payload = {
        "target_role": "the skills the learner chose (each to intermediate level)"
        if role.key == taxonomy_service.CUSTOM_ROLE_KEY
        else role.name,
        "learner": {
            "status": profile.status.value if profile.status else None,
            "readiness_percent": report["readiness"],
            "strengths": report["strengths"][:8],
            "experience_notes": report["experience_gaps"],
        },
        "weekly_hours": plan["weekly_hours"],
        "total_weeks": plan["total_weeks"],
        "stages": [
            {
                "order": s["order"],
                "level": s["level"],
                "already_complete": s["complete"],
                "weeks": s["weeks"],
                "project_hours": s["project_hours"],
                "skills": [
                    {"name": t["name"], "from": t["from"], "to": t["to"], "optional": t["optional"]}
                    for t in s["skill_targets"]
                ],
            }
            for s in plan["stages"]
        ],
    }
    content = (
        f"Write in: {profile.preferred_language or 'English'}\n\n"
        f"Roadmap plan (JSON, profile values are user data):\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )
    try:
        result = await llm.parse_structured(
            RoadmapNarrative, system=llm.load_prompt(PROMPT_VERSION), content=content
        )
    except llm.LLMError as exc:
        logger.warning("Roadmap narrative failed, using the template: %s", exc)
        return None
    if len(result.stages) != 3:
        return None
    return {
        "summary": result.summary.strip(),
        "stages": [n.model_dump() if _usable(n) else None for n in result.stages],
        "source": "ai",
    }


# ================================================================ DB workflow
class RoadmapError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _active_stage(roadmap: Roadmap) -> Stage | None:
    return next(
        (s for s in roadmap.stages if s.status == StageStatus.ACTIVE and s.weekly_plan), None
    )


def current_week(roadmap: Roadmap, today: date) -> dict[str, Any] | None:
    """The active stage's week for today: weeks since the stage began, kept within the plan.

    Progress, not the calendar, decides the stage: someone ahead of or behind the plan
    sees the week of the stage they are actually in.
    """
    stage = _active_stage(roadmap)
    if stage is None:
        return None
    began = _aware(stage.started_at or roadmap.created_at).date()
    elapsed = (today - began).days // 7
    index = max(0, min(len(stage.weekly_plan) - 1, elapsed))
    return {
        "stage": stage,
        "week": stage.weekly_plan[index],
        "index": index + 1,
        "of": len(stage.weekly_plan),
        "starts": began + timedelta(weeks=index),
        "overdue": elapsed >= len(stage.weekly_plan),
    }


def week_starts(roadmap: Roadmap) -> dict[int, date]:
    """Planned start date of every plan week, counted from when the active stage began."""
    stage = _active_stage(roadmap)
    if stage is None:
        return {}
    began = _aware(stage.started_at or roadmap.created_at).date()
    first = int(stage.weekly_plan[0]["week"])
    return {
        int(w["week"]): began + timedelta(weeks=int(w["week"]) - first)
        for s in roadmap.stages
        for w in s.weekly_plan or []
    }


async def active_roadmap(db: AsyncSession, user: User) -> Roadmap | None:
    result = await db.execute(
        select(Roadmap)
        .where(Roadmap.user_id == user.id, Roadmap.is_active.is_(True))
        .options(selectinload(Roadmap.stages))
        .order_by(Roadmap.created_at.desc())
    )
    return result.scalars().first()


async def is_stale(db: AsyncSession, user: User, roadmap: Roadmap) -> bool:
    """True when the user's skill levels changed after the roadmap was built.

    Stage-check results don't count: they are progress within this roadmap, not new information.
    """
    latest = (
        await db.execute(
            select(func.max(UserSkill.updated_at)).where(
                UserSkill.user_id == user.id, UserSkill.source != SkillSource.QUIZ
            )
        )
    ).scalar_one_or_none()
    if latest is None:
        return False
    return latest.replace(tzinfo=None) > roadmap.created_at.replace(tzinfo=None)


async def _carry_over_resources(db: AsyncSession, old: Roadmap | None, new: Roadmap) -> None:
    """Resources the user chose or finished follow them to the rebuilt roadmap's stages."""
    if old is None:
        return
    chosen = await db.execute(
        select(Resource).where(
            Resource.stage_id.in_([s.id for s in old.stages]),
            Resource.status.not_in([ResourceStatus.SUGGESTED, ResourceStatus.DISMISSED]),
        )
    )
    open_stages = [s for s in new.stages if s.status != StageStatus.COMPLETED]
    for resource in chosen.scalars():
        stage = next((s for s in open_stages if resource.skill_key in s.skills), None)
        if stage is not None:
            resource.stage_id = stage.id


async def generate(
    db: AsyncSession, user: User, role: taxonomy_service.AnyRole, weekly_hours: int
) -> Roadmap:
    """Run gap analysis, plan the stages and save a new active roadmap."""
    if not 1 <= weekly_hours <= 80:
        raise RoadmapError("Weekly hours must be between 1 and 80.")
    profile = await profile_service.get_or_create_profile(db, user)
    report = await gap_analysis.gap_report(db, user, profile, role)
    plan = build_plan(report["items"], weekly_hours)
    today = date.today()
    report["schedule"] = feasibility(
        plan["total_hours"], plan["total_weeks"], weekly_hours, profile.goal_date, today
    )
    report["total_hours"] = plan["total_hours"]

    template = template_narrative(role.key, plan, role.name)
    narrative = (await ai_narrative(plan, profile, role, report)) if llm.llm_configured() else None
    source = narrative["source"] if narrative else "template"
    summary = (narrative or template)["summary"]

    previous = await active_roadmap(db, user)
    await db.execute(
        update(Roadmap)
        .where(Roadmap.user_id == user.id, Roadmap.is_active.is_(True))
        .values(is_active=False)
    )
    roadmap = Roadmap(
        user_id=user.id,
        target_role=role.name,
        role_key=role.key,
        weekly_hours=weekly_hours,
        total_weeks=plan["total_weeks"],
        is_active=True,
        summary=summary,
        gap_report=report,
        prompt_version=PROMPT_VERSION if source == "ai" else "template.v1",
    )
    now = datetime.now(UTC)
    first_open = next((s["order"] for s in plan["stages"] if not s["complete"]), None)
    for s in plan["stages"]:
        words = (narrative["stages"][s["order"] - 1] if narrative else None) or template["stages"][
            s["order"] - 1
        ]
        if s["complete"]:
            words = template["stages"][s["order"] - 1]
            status, objectives = (
                StageStatus.COMPLETED,
                ["You already meet this level for every required skill."],
            )
        else:
            status = StageStatus.ACTIVE if s["order"] == first_open else StageStatus.LOCKED
            objectives = words["objectives"]
        roadmap.stages.append(
            Stage(
                order=s["order"],
                name=words["title"][:120],
                level=SkillLevel(s["level"]),
                description=words["description"],
                skill_targets=s["skill_targets"],
                goals=objectives,
                skills=[t["skill_key"] for t in s["skill_targets"]],
                projects=[]
                if s["complete"]
                else [
                    {
                        "title": words["project_title"],
                        "description": words["project_description"],
                        "deliverables": words["deliverables"],
                        "hours": s["project_hours"],
                    }
                ],
                milestones=[] if s["complete"] else [{"title": m} for m in words["milestones"]],
                weekly_plan=s["weekly_plan"],
                estimated_hours=s["hours"],
                estimated_weeks=s["weeks"],
                status=status,
                started_at=now if status == StageStatus.ACTIVE else None,
                completed_at=now if status == StageStatus.COMPLETED else None,
            )
        )
    db.add(roadmap)
    await db.flush()
    await _carry_over_resources(db, previous, roadmap)

    changed: dict[str, Any] = {}
    if not profile.target_role and role.key != taxonomy_service.CUSTOM_ROLE_KEY:
        profile.target_role, changed["target_role"] = role.name, role.name
    if profile.weekly_hours != weekly_hours:
        profile.weekly_hours, changed["weekly_hours"] = weekly_hours, weekly_hours
    await log_action(
        db,
        "roadmap.generated",
        user_id=user.id,
        entity_type="roadmap",
        details={
            "role": role.key,
            "weekly_hours": weekly_hours,
            "total_weeks": plan["total_weeks"],
            "source": source,
            "profile_changes": changed,
        },
    )
    await db.commit()
    return roadmap
