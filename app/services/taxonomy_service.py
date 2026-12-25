"""Skill taxonomy lookups, role matching and trust-aware user-skill updates."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import PROJECT_ROOT
from app.models import Role, RoleSkillRequirement, Skill, SkillLevel, SkillSource, UserSkill

TAXONOMY_PATH = PROJECT_ROOT / "data" / "taxonomy.json"

# Higher-trust evidence is never overwritten by lower-trust evidence.
TRUST: dict[SkillSource, int] = {
    SkillSource.SELF_REPORTED: 0,
    SkillSource.CV: 1,
    SkillSource.ASSESSMENT: 2,
    SkillSource.QUIZ: 3,
    SkillSource.CERTIFICATE: 3,
}


async def sync_taxonomy(db: AsyncSession, path: Path = TAXONOMY_PATH) -> tuple[int, int]:
    """Upsert skills, roles and role requirements. Returns (n_skills, n_roles)."""
    data = json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))

    existing = {s.key: s for s in (await db.execute(select(Skill))).scalars()}
    for order, item in enumerate(data["skills"]):
        skill = existing.get(item["key"]) or Skill(key=item["key"])
        skill.name = item["name"]
        skill.category = item["category"]
        skill.aliases = item.get("aliases", "")
        skill.description = item.get("description")
        skill.sort_order = order
        db.add(skill)
        existing[skill.key] = skill
    await db.flush()

    roles = {r.key: r for r in (await db.execute(select(Role))).scalars()}
    for item in data["roles"]:
        role = roles.get(item["key"]) or Role(key=item["key"])
        role.name = item["name"]
        role.field = item["field"]
        role.aliases = item.get("aliases", "")
        role.description = item.get("description")
        db.add(role)
        await db.flush()

        # Replace requirements wholesale so removals in the JSON are honoured.
        old = await db.execute(
            select(RoleSkillRequirement).where(RoleSkillRequirement.role_id == role.id)
        )
        for req in old.scalars():
            await db.delete(req)
        await db.flush()
        for req in item["requirements"]:
            if req["skill"] not in existing:
                raise ValueError(f"Role {role.key} references unknown skill {req['skill']}")
            db.add(
                RoleSkillRequirement(
                    role_id=role.id,
                    skill_id=existing[req["skill"]].id,
                    min_level=SkillLevel(req["min_level"]),
                    weight=req.get("weight", 1.0),
                    is_core=req.get("is_core", True),
                )
            )
    await db.commit()
    return len(data["skills"]), len(data["roles"])


async def ensure_taxonomy(db: AsyncSession, path: Path = TAXONOMY_PATH) -> bool:
    """Load the taxonomy when the database lacks part of it (fresh deploy, a new role in the
    JSON). Called at startup; returns True when it loaded."""
    data = json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))
    n_skills = await db.scalar(select(func.count()).select_from(Skill)) or 0
    n_roles = await db.scalar(select(func.count()).select_from(Role)) or 0
    if n_skills >= len(data["skills"]) and n_roles >= len(data["roles"]):
        return False
    await sync_taxonomy(db, path)
    return True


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
