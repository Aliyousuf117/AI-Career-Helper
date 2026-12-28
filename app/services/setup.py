"""First-run setup (/welcome): the skills to learn, how to learn them, and when.

Four short steps right after sign-up, each saved on its own so a person can
stop and come back: (1) 3 to 5 skills to learn, from the skill taxonomy; (2) preferred learning
formats; (3) a personal study schedule (days, times, session length, sessions per week);
(4) status, target role, goal date and budget ("Getting to know you"). "Skip for now" moves on to
the next step; skipping the last one finishes setup. The answers feed the dashboard, the open
library, resource ranking, the roadmap and study scheduling.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Budget, Profile, Skill, User, UserStatus
from app.models.base import utcnow
from app.services import profile_service, scheduling, taxonomy_service
from app.services.audit import log_action

STEPS = ("skills", "formats", "schedule", "about")
STEP_LABELS = {
    "skills": "Skills",
    "formats": "Formats",
    "schedule": "Schedule",
    "about": "About you",
}
MIN_SKILLS = 3
MAX_SKILLS = 5
MAX_SESSIONS = 21


@dataclass(frozen=True)
class FormatOption:
    key: str
    label: str
    hint: str


FORMATS: tuple[FormatOption, ...] = (
    FormatOption("video", "Video", "Lectures and walkthroughs you can watch"),
    FormatOption("text", "Reading", "Books, articles and lecture notes"),
    FormatOption("documentation", "Documentation", "Official docs and guides to look things up"),
    FormatOption("interactive", "Hands-on", "Exercises and code you run as you learn"),
    FormatOption("slides", "Slides", "Short decks that sum up each topic"),
)
FORMAT_KEYS = tuple(f.key for f in FORMATS)
FORMAT_LABEL = {f.key: f.label for f in FORMATS}


class SetupError(Exception):
    """A user-facing validation problem (safe to display)."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------- who
def first_name(user: User) -> str:
    name = (user.full_name or "").strip()
    return name.split()[0] if name else user.email.split("@")[0]


def initials(user: User) -> str:
    """Up to two initials for the avatar: "Sara Ali" -> "SA", "sara@x.com" -> "S"."""
    parts = (user.full_name or "").split() or [user.email]
    letters = [p[0] for p in parts if p and p[0].isalpha()]
    picked = letters[:1] + letters[-1:] if len(letters) > 1 else letters
    return "".join(picked).upper() or "?"


# ---------------------------------------------------------------- progress
def next_step(profile: Profile) -> str | None:
    """The first unanswered step, or None once setup is finished (saved or skipped to the end)."""
    if profile.setup_completed_at is not None:
        return None
    if not profile.learning_skills:
        return "skills"
    if not profile.preferred_formats:
        return "formats"
    if not profile.availability:
        return "schedule"
    return "about"


def answered(profile: Profile) -> int:
    """How many of the four steps have an answer (for the activity log)."""
    about = profile.status or profile.target_role
    return sum(
        bool(x)
        for x in (profile.learning_skills, profile.preferred_formats, profile.availability, about)
    )


def is_complete(profile: Profile) -> bool:
    return next_step(profile) is None


# ---------------------------------------------------------------- step 1: skills
def group_skills(skills: list[Skill]) -> list[tuple[str, list[Skill]]]:
    """Skills by category, keeping the taxonomy's order (categories in first-seen order)."""
    groups: dict[str, list[Skill]] = {}
    for s in sorted(skills, key=lambda s: s.sort_order):
        groups.setdefault(s.category, []).append(s)
    return list(groups.items())


async def save_skills(db: AsyncSession, user: User, keys: list[str]) -> list[str]:
    known = {s.key for s in await taxonomy_service.all_skills(db)}
    chosen = list(dict.fromkeys(k for k in keys if k in known))
    if len(chosen) < MIN_SKILLS:
        raise SetupError(
            f"Choose at least {MIN_SKILLS} skills you want to learn (up to {MAX_SKILLS})."
        )
    if len(chosen) > MAX_SKILLS:
        raise SetupError(f"Choose up to {MAX_SKILLS} skills for now. You can change them any time.")
    profile = await profile_service.get_or_create_profile(db, user)
    profile.learning_skills = chosen
    await log_action(
        db, "setup.skills_saved", user_id=user.id, entity_type="profile", details={"n": len(chosen)}
    )
    await db.commit()
    return chosen


# ---------------------------------------------------------------- step 2: formats
async def save_formats(db: AsyncSession, user: User, keys: list[str]) -> list[str]:
    chosen = [k for k in FORMAT_KEYS if k in set(keys)]
    if not chosen:
        raise SetupError("Choose at least one way you like to learn.")
    profile = await profile_service.get_or_create_profile(db, user)
    profile.preferred_formats = chosen
    await log_action(
        db,
        "setup.formats_saved",
        user_id=user.id,
        entity_type="profile",
        details={"formats": chosen},
    )
    await db.commit()
    return chosen


def matches_format(
    prefs: list[str] | None, *, fmt: str, media: list[str] | None, resource_type: str
) -> bool:
    """Whether a resource suits any of the preferred formats (no preference: everything does)."""
    if not prefs:
        return True
    media = media or []
    checks = {
        "video": fmt == "video" or "video" in media,
        "text": resource_type in ("textbook", "article", "lesson", "course") and "text" in media,
        "documentation": resource_type == "reference",
        "interactive": fmt == "interactive" or {"code", "exercises"} <= set(media),
        "slides": "slides" in media,
    }
    return any(checks.get(p, False) for p in prefs)


async def finish(db: AsyncSession, user: User) -> None:
    """Skipping the last step ends setup; anything unanswered can be set later."""
    profile = await profile_service.get_or_create_profile(db, user)
    if profile.setup_completed_at is None:
        profile.setup_completed_at = utcnow()
        await log_action(
            db,
            "setup.finished",
            user_id=user.id,
            entity_type="profile",
            details={"answered": answered(profile)},
        )
        await db.commit()


# ---------------------------------------------------------------- step 4: about you
async def save_about(
    db: AsyncSession,
    user: User,
    *,
    status: str,
    target_role: str,
    goal_date: str,
    budget: str,
) -> None:
    """Status, target role, goal date and budget ("Getting to know you"); finishes setup."""
    if status and status not in {s.value for s in UserStatus}:
        raise SetupError("Choose whether you're a student or a job seeker.")
    role = " ".join(target_role.split())
    if len(role) > 120:
        raise SetupError("Keep the target role under 120 characters.")
    goal: date | None = None
    if goal_date:
        try:
            goal = date.fromisoformat(goal_date)
        except ValueError as exc:
            raise SetupError("Enter the goal date as a date, for example 2027-06-30.") from exc
        if goal < date.today():
            raise SetupError("Choose a goal date that hasn't passed.")
    if budget and budget not in {b.value for b in Budget}:
        raise SetupError("Choose a budget from the list.")
    profile = await profile_service.get_or_create_profile(db, user)
    if status:
        profile.status = UserStatus(status)
    if role:
        profile.target_role = role
    if goal:
        profile.goal_date = goal
    if budget:
        profile.budget = Budget(budget)
    profile.setup_completed_at = profile.setup_completed_at or utcnow()
    await log_action(
        db,
        "setup.about_saved",
        user_id=user.id,
        entity_type="profile",
        details={"status": status or None, "role": bool(role), "goal": bool(goal)},
    )
    await db.commit()


# ---------------------------------------------------------------- step 3: schedule
def sessions_that_fit(availability: dict[str, Any]) -> int:
    """How many sessions of the chosen length fit in the chosen days and window each week."""
    start, end = scheduling._hhmm(availability["start"]), scheduling._hhmm(availability["end"])
    window = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    per_day = max(0, window // int(availability["session_minutes"]))
    return len(availability["days"]) * per_day


def check_sessions(availability: dict[str, Any], sessions_per_week: int) -> dict[str, Any]:
    if not 1 <= sessions_per_week <= MAX_SESSIONS:
        raise SetupError(f"Choose between 1 and {MAX_SESSIONS} sessions a week.")
    fit = sessions_that_fit(availability)
    if sessions_per_week > fit:
        minutes = availability["session_minutes"]
        raise SetupError(
            f"Only {fit} session{'' if fit == 1 else 's'} of {minutes} minutes fit in those days "
            "and times. Add a day, widen your times or choose fewer sessions."
        )
    return {**availability, "sessions_per_week": sessions_per_week}


async def save_schedule(
    db: AsyncSession,
    user: User,
    *,
    timezone: str,
    days: list[int],
    start: str,
    end: str,
    session_minutes: int,
    sessions_per_week: int,
) -> dict[str, Any]:
    try:
        availability = scheduling.validate_availability(days, start, end, session_minutes)
        tz = scheduling.valid_timezone(timezone)
    except scheduling.SchedulingError as exc:
        raise SetupError(exc.message) from exc
    availability = check_sessions(availability, sessions_per_week)
    profile = await profile_service.get_or_create_profile(db, user)
    profile.timezone = tz
    profile.availability = availability
    profile.weekly_hours = max(1, min(80, round(sessions_per_week * session_minutes / 60)))
    await log_action(
        db,
        "setup.schedule_saved",
        user_id=user.id,
        entity_type="profile",
        details={"sessions_per_week": sessions_per_week, "days": availability["days"]},
    )
    await db.commit()
    return availability
