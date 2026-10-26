"""Onboarding progress for the learning chatbot (Phase 2 steps 1-4)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Certificate, Experience, Profile, Project, User, UserSkill

STEPS: list[tuple[str, str, str]] = [
    (
        "goal",
        "Status & target role",
        "Tell the coach whether you're a student or job seeker and what role you want.",
    ),
    (
        "background",
        "Experience & skills",
        "Upload your CV or describe your skills, courses and projects.",
    ),
    ("constraints", "Time & budget", "Share your weekly study hours, goal date and budget."),
    ("level", "Level check", "Take the short adaptive quiz so the coach knows your real level."),
]


async def _count(db: AsyncSession, model: Any, user_id: str) -> int:
    result = await db.execute(
        select(func.count()).select_from(model).where(model.user_id == user_id)
    )
    return int(result.scalar_one())


async def compute_progress(db: AsyncSession, user: User, profile: Profile) -> dict[str, Any]:
    background = 0
    for model in (UserSkill, Certificate, Experience, Project):
        background += await _count(db, model, user.id)
    done = {
        "goal": bool(profile.status and profile.target_role),
        "background": background > 0,
        "constraints": profile.weekly_hours is not None,
        "level": profile.level_summary is not None,
    }
    steps = [
        {"key": key, "label": label, "hint": hint, "done": done[key]} for key, label, hint in STEPS
    ]
    next_step = next((s for s in steps if not s["done"]), None)
    return {
        "steps": steps,
        "done": sum(done.values()),
        "total": len(steps),
        "next": next_step["key"] if next_step else None,
        "ready_for_level_check": done["goal"],
    }


async def refresh_onboarding(db: AsyncSession, user: User, profile: Profile) -> dict[str, Any]:
    """Recompute progress and persist `profile.onboarding_step` (caller commits)."""
    progress = await compute_progress(db, user, profile)
    profile.onboarding_step = progress["done"]
    return progress
