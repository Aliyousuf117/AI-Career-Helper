"""Gap analysis: the user's skills versus a target role's requirements (chatbot step 5).

Deterministic and explainable, no LLM involved. For every required skill we compare the
user's current level with the minimum the role needs:

- gap_steps   = required rank - current rank (0 when met)
- status      = met | partial (some level, not enough) | missing (none)
- priority    = gap_steps x weight, x1.5 for core skills (used to order the work)
- readiness % = weighted share of required levels already reached; nice-to-have skills
                count half as much as core ones.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Certificate,
    Experience,
    ExperienceKind,
    Profile,
    Project,
    SkillLevel,
    SkillSource,
    User,
    UserStatus,
)
from app.services import taxonomy_service

UNVERIFIED_SOURCES = {SkillSource.SELF_REPORTED, SkillSource.CV}


@dataclass(frozen=True)
class Requirement:
    skill_key: str
    name: str
    category: str
    sort_order: int
    min_level: SkillLevel
    weight: float = 1.0
    is_core: bool = True


@dataclass(frozen=True)
class Holding:
    level: SkillLevel
    source: SkillSource


@dataclass(frozen=True)
class Background:
    status: UserStatus | None = None
    projects: int = 0
    work: int = 0  # work + freelance
    internships: int = 0
    certificates: int = 0


def analyze(
    reqs: list[Requirement], have: dict[str, Holding], background: Background
) -> dict[str, Any]:
    """Pure gap analysis. Returns a JSON-ready report."""
    items: list[dict[str, Any]] = []
    num = den = 0.0
    for r in reqs:
        held = have.get(r.skill_key)
        current = held.level if held else SkillLevel.NONE
        gap = max(0, r.min_level.rank - current.rank)
        status = "met" if gap == 0 else ("missing" if current == SkillLevel.NONE else "partial")
        w = r.weight * (1.0 if r.is_core else 0.5)
        if r.min_level.rank > 0:
            num += w * min(current.rank, r.min_level.rank) / r.min_level.rank
            den += w
        items.append(
            {
                "skill_key": r.skill_key,
                "name": r.name,
                "category": r.category,
                "sort_order": r.sort_order,
                "required": r.min_level.value,
                "current": current.value,
                "source": held.source.value if held else None,
                "verified": bool(held and held.source not in UNVERIFIED_SOURCES),
                "is_core": r.is_core,
                "weight": r.weight,
                "gap_steps": gap,
                "status": status,
                "priority": round(gap * r.weight * (1.5 if r.is_core else 1.0), 2),
            }
        )
    order = {"missing": 0, "partial": 1, "met": 2}
    items.sort(key=lambda i: (order[i["status"]], -i["priority"], i["sort_order"]))

    unverified = [i for i in items if i["source"] and not i["verified"] and i["current"] != "none"]
    return {
        "readiness": round(100 * num / den) if den else 0,
        "items": items,
        "counts": {s: sum(1 for i in items if i["status"] == s) for s in order},
        "strengths": [i["name"] for i in items if i["status"] == "met"],
        "experience_gaps": experience_gaps(background, len(unverified)),
    }


def experience_gaps(bg: Background, unverified_skills: int) -> list[str]:
    """Plain-language notes about experience, not just skills."""
    notes: list[str] = []
    if bg.projects == 0:
        notes.append("No portfolio projects yet. Each stage of your roadmap includes one to build.")
    if bg.status == UserStatus.JOB_SEEKER and bg.work + bg.internships == 0:
        notes.append(
            "No work or internship experience recorded. Portfolio projects, freelance work or "
            "volunteering can help close this gap."
        )
    if bg.status == UserStatus.STUDENT and bg.internships == 0:
        notes.append("No internship yet. Aim for one once you reach the intermediate stage.")
    if unverified_skills:
        notes.append(
            f"{unverified_skills} of your skill levels are self-reported or from your CV. "
            "Take the level check to verify them."
        )
    return notes


# ---------------------------------------------------------------- DB loading
async def load_inputs(
    db: AsyncSession, user: User, profile: Profile, role: taxonomy_service.AnyRole
) -> tuple[list[Requirement], dict[str, Holding], Background]:
    reqs = [
        Requirement(
            skill_key=r.skill.key,
            name=r.skill.name,
            category=r.skill.category,
            sort_order=r.skill.sort_order,
            min_level=r.min_level,
            weight=r.weight,
            is_core=r.is_core,
        )
        for r in await taxonomy_service.role_requirements(db, role)
    ]
    have = {
        us.skill.key: Holding(us.level, us.source)
        for us in await taxonomy_service.user_skills(db, user.id)
    }

    async def count(model: Any, *where: Any) -> int:
        q = select(func.count()).select_from(model).where(model.user_id == user.id, *where)
        return int((await db.execute(q)).scalar_one())

    background = Background(
        status=profile.status,
        projects=await count(Project),
        work=await count(
            Experience, Experience.kind.in_([ExperienceKind.WORK, ExperienceKind.FREELANCE])
        ),
        internships=await count(Experience, Experience.kind == ExperienceKind.INTERNSHIP),
        certificates=await count(Certificate),
    )
    return reqs, have, background


async def gap_report(
    db: AsyncSession, user: User, profile: Profile, role: taxonomy_service.AnyRole
) -> dict[str, Any]:
    reqs, have, background = await load_inputs(db, user, profile, role)
    report = analyze(reqs, have, background)
    report.update(role_key=role.key, role_name=role.name, role_field=role.field)
    return report
