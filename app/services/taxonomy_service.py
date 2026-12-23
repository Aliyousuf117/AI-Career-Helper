"""Skill taxonomy lookups, role matching and trust-aware user-skill updates."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Role, RoleSkillRequirement, Skill, SkillLevel, SkillSource, UserSkill

# Higher-trust evidence is never overwritten by lower-trust evidence.
TRUST: dict[SkillSource, int] = {
    SkillSource.SELF_REPORTED: 0,
    SkillSource.CV: 1,
    SkillSource.ASSESSMENT: 2,
    SkillSource.QUIZ: 3,
    SkillSource.CERTIFICATE: 3,
}


async def all_skills(db: AsyncSession) -> list[Skill]:
    result = await db.execute(select(Skill).order_by(Skill.category, Skill.sort_order, Skill.key))
    return list(result.scalars())


async def skill_map(db: AsyncSession) -> dict[str, Skill]:
    return {s.key: s for s in await all_skills(db)}


async def all_roles(db: AsyncSession) -> list[Role]:
    result = await db.execute(select(Role).order_by(Role.name))
    return list(result.scalars())


async def get_role(db: AsyncSession, key: str) -> Role | None:
    return (await db.execute(select(Role).where(Role.key == key))).scalar_one_or_none()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


async def match_role(db: AsyncSession, text: str | None) -> Role | None:
    """Map free text like "junior Python dev" to a taxonomy role, or None."""
    if not text or not _norm(text):
        return None
    wanted = _norm(text)
    roles = await all_roles(db)
    best: tuple[int, Role] | None = None
    for role in roles:
        names = [_norm(role.key), _norm(role.name)] + [
            _norm(a) for a in role.aliases.split(",") if a.strip()
        ]
        for name in names:
            if not name:
                continue
            if wanted == name:
                score = 100
            elif re.search(rf"\b{re.escape(name)}\b", wanted):
                score = 50 + len(name)
            elif re.search(rf"\b{re.escape(wanted)}\b", name):
                score = 20 + len(wanted)
            else:
                continue
            if best is None or score > best[0]:
                best = (score, role)
    return best[1] if best else None


CUSTOM_ROLE_KEY = "custom"
CUSTOM_ROLE_NAME = "My chosen skills"
CUSTOM_LEVEL = SkillLevel.INTERMEDIATE  # what "learn this skill" aims for


@dataclass
class CustomRequirement:
    skill: Skill
    min_level: SkillLevel = CUSTOM_LEVEL
    weight: float = 1.0
    is_core: bool = True


@dataclass
class CustomRole:
    """A roadmap target made of the skills a person chose in setup (no taxonomy role).

    It quacks like `Role` where the gap analysis and the roadmap need it: key, name, field,
    and requirements (each chosen skill to intermediate level, all core).
    """

    requirements: list[CustomRequirement] = field(default_factory=list)
    key: str = CUSTOM_ROLE_KEY
    name: str = CUSTOM_ROLE_NAME
    field: str | None = None


AnyRole = Role | CustomRole


async def custom_role(db: AsyncSession, keys: list[str] | None) -> CustomRole | None:
    skills = await skill_map(db)
    reqs = [CustomRequirement(skills[k]) for k in dict.fromkeys(keys or []) if k in skills]
    return CustomRole(reqs) if reqs else None


async def role_requirements(
    db: AsyncSession, role: AnyRole
) -> list[RoleSkillRequirement] | list[CustomRequirement]:
    """Requirements of a role, most important first."""
    if isinstance(role, CustomRole):
        return sorted(role.requirements, key=lambda r: r.skill.sort_order)
    result = await db.execute(
        select(RoleSkillRequirement)
        .where(RoleSkillRequirement.role_id == role.id)
        .options(selectinload(RoleSkillRequirement.skill))
    )
    reqs = list(result.scalars())
    reqs.sort(key=lambda r: (not r.is_core, -r.weight, -r.min_level.rank, r.skill.sort_order))
    return reqs


async def user_skills(db: AsyncSession, user_id: str) -> list[UserSkill]:
    result = await db.execute(
        select(UserSkill).where(UserSkill.user_id == user_id).options(selectinload(UserSkill.skill))
    )
    return sorted(result.scalars(), key=lambda us: (us.skill.category, us.skill.sort_order))


async def upsert_user_skill(
    db: AsyncSession,
    user_id: str,
    skill: Skill,
    level: SkillLevel,
    source: SkillSource,
    *,
    evidence: str | None = None,
    confidence: float = 0.5,
) -> tuple[UserSkill, bool]:
    """Create or update a user's skill. Returns (row, changed).

    Evidence of lower trust (e.g. self-reported) never replaces higher-trust evidence
    (e.g. an assessment result). The caller commits.
    """
    result = await db.execute(
        select(UserSkill).where(UserSkill.user_id == user_id, UserSkill.skill_id == skill.id)
    )
    row = result.scalar_one_or_none()
    if row is None:
        row = UserSkill(
            user_id=user_id,
            skill_id=skill.id,
            level=level,
            source=source,
            evidence=evidence,
            confidence=confidence,
            verified=source in (SkillSource.ASSESSMENT, SkillSource.QUIZ),
        )
        row.skill = skill
        db.add(row)
        return row, True
    if TRUST[source] < TRUST[row.source]:
        return row, False
    row.level = level
    row.source = source
    row.evidence = evidence or row.evidence
    row.confidence = confidence
    row.verified = source in (SkillSource.ASSESSMENT, SkillSource.QUIZ)
    return row, True


def find_skills_in_text(text: str, skills: list[Skill]) -> dict[str, str]:
    """Deterministic alias matching: {skill_key: matched alias} for skills mentioned in text."""
    lowered = text.lower()
    found: dict[str, str] = {}
    for skill in skills:
        for alias in [skill.name.lower(), *skill.alias_list]:
            if len(alias) < 2 or alias not in lowered:  # cheap check before the regex
                continue
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", lowered):
                found[skill.key] = alias
                break
    return found
