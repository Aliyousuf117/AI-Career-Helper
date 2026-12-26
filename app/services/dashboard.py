"""Dashboard widgets and each person's layout.

The dashboard is a list of widgets (coach, roadmap, this week, ...). Everyone starts with
`DEFAULT_LAYOUT`; in edit mode they can reorder widgets (drag and drop, or move up/down
buttons that work without JavaScript), make one wide or narrow, hide it, add a hidden one
back, or reset. The layout is stored on the profile as [{"key": ..., "size": ...}, ...].
Only the widgets on screen load their data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import chatbot, llm
from app.core.config import get_settings
from app.models import ApprovalStatus, Profile, StageStatus, User
from app.services import (
    approvals,
    next_step,
    onboarding,
    profile_service,
    scheduling,
    setup,
    taxonomy_service,
)
from app.services import oer as oer_service
from app.services import roadmap as roadmap_service
from app.services.audit import log_action

SIZES = ("half", "full")


@dataclass(frozen=True)
class Widget:
    key: str
    title: str
    description: str
    size: str  # default size


WIDGETS: dict[str, Widget] = {
    w.key: w
    for w in (
        Widget("coach", "Coach", "Chat with your learning coach. It saves what you share.", "full"),
        Widget("roadmap", "Roadmap", "Your three stages and where you are now.", "full"),
        Widget("this_week", "This week", "What this week of your roadmap asks of you.", "half"),
        Widget("my_skills", "Skills you're learning", "The skills you chose to learn.", "half"),
        Widget("library", "Open library picks", "Free resources in the formats you like.", "half"),
        Widget("schedule", "Study schedule", "Your study days, times and next sessions.", "half"),
        Widget("approvals", "Waiting for you", "Actions that need your approval.", "half"),
        Widget("skill_levels", "Skill levels", "Your results from the level check.", "half"),
        Widget("profile", "Profile completeness", "How much of your profile is filled in.", "half"),
        Widget("background", "Background", "Your certificates and projects.", "full"),
    )
}
DEFAULT_LAYOUT: list[dict[str, str]] = [
    {"key": k, "size": WIDGETS[k].size}
    for k in (
        "coach",
        "roadmap",
        "this_week",
        "my_skills",
        "library",
        "schedule",
        "skill_levels",
        "profile",
        "background",
    )
]


def available() -> dict[str, Widget]:
    """The widgets on offer: all of them, without the coach while it is switched off."""
    if get_settings().coach_enabled:
        return WIDGETS
    return {k: w for k, w in WIDGETS.items() if k != "coach"}


ACTIONS = ("up", "down", "top", "hide", "show", "resize", "reset")


class LayoutError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------- layout
def normalise(items: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    """Available widgets only, each once, with a valid size. None means the default layout."""
    known = available()
    if items is None:
        return [dict(i) for i in DEFAULT_LAYOUT if i["key"] in known]
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        key = str(item.get("key", "")) if isinstance(item, dict) else ""
        if key in known and key not in seen:
            seen.add(key)
            size = str(item.get("size", ""))
            out.append({"key": key, "size": size if size in SIZES else WIDGETS[key].size})
    return out


def layout_of(profile: Profile) -> list[dict[str, str]]:
    return normalise(profile.dashboard_layout)


def hidden(items: list[dict[str, str]]) -> list[Widget]:
    shown = {i["key"] for i in items}
    return [w for k, w in available().items() if k not in shown]


def apply(items: list[dict[str, str]], action: str, key: str = "") -> list[dict[str, str]]:
    """Return the layout after one edit (pure: the caller saves it)."""
    if action == "reset":
        return normalise(None)
    if action not in ACTIONS or key not in available():
        raise LayoutError("That change isn't possible.")
    items = [dict(i) for i in items]
    keys = [i["key"] for i in items]
    if action == "show":
        if key not in keys:
            items.append({"key": key, "size": WIDGETS[key].size})
        return items
    if key not in keys:
        raise LayoutError("That widget isn't on your dashboard.")
    i = keys.index(key)
    if action == "hide":
        items.pop(i)
    elif action == "resize":
        items[i]["size"] = "half" if items[i]["size"] == "full" else "full"
    elif action == "up" and i > 0:
        items[i - 1], items[i] = items[i], items[i - 1]
    elif action == "down" and i < len(items) - 1:
        items[i + 1], items[i] = items[i], items[i + 1]
    elif action == "top":
        items.insert(0, items.pop(i))
    return items


def reorder(items: list[dict[str, str]], order: list[str]) -> list[dict[str, str]]:
    """Put the shown widgets in the given order (drag and drop). Unknown keys are ignored."""
    by_key = {i["key"]: i for i in items}
    ordered = [by_key[k] for k in dict.fromkeys(order) if k in by_key]
    ordered += [i for i in items if i["key"] not in set(order)]
    return ordered


async def save(db: AsyncSession, user: User, items: list[dict[str, str]]) -> list[dict[str, str]]:
    profile = await profile_service.get_or_create_profile(db, user)
    profile.dashboard_layout = normalise(items)
    await log_action(
        db,
        "dashboard.layout_saved",
        user_id=user.id,
        entity_type="profile",
        details={"widgets": [i["key"] for i in profile.dashboard_layout]},
    )
    await db.commit()
    return profile.dashboard_layout


# ---------------------------------------------------------------- data for the widgets
async def context(
    db: AsyncSession, user: User, profile: Profile, keys: set[str], page_lang: str = "en"
) -> dict[str, Any]:
    """Everything the shown widgets need (and nothing for hidden ones)."""
    ctx: dict[str, Any] = {
        "progress": await onboarding.compute_progress(db, user, profile),
        "setup_step": setup.next_step(profile),
        "setup_answered": setup.answered(profile),
    }
    # Always loaded: the next-step card needs it whichever widgets are shown.
    roadmap = await roadmap_service.active_roadmap(db, user)
    this_week = roadmap_service.current_week(roadmap, date.today()) if roadmap else None
    ctx["roadmap"] = roadmap
    ctx["next"] = next_step.choose(
        profile, setup_step=ctx["setup_step"], roadmap=roadmap, this_week=this_week
    )
    if "coach" in keys:
        history = await chatbot.load_history(db, user.id)
        ctx["messages"] = chatbot.display_messages(history)[-40:]
        ctx["llm_ready"] = llm.llm_configured()
    if "this_week" in keys:
        ctx["this_week"] = this_week
    if keys & {"my_skills", "library"}:
        names = {k: s.name for k, s in (await taxonomy_service.skill_map(db)).items()}
        chosen = [k for k in (profile.learning_skills or []) if k in names]
        stage_skills: list[str] = []
        if roadmap is not None:
            active = next((s for s in roadmap.stages if s.status == StageStatus.ACTIVE), None)
            stage_skills = list(active.skills) if active else []
        ctx["skill_names"] = names
        ctx["chosen_skills"] = chosen
        if "library" in keys:
            wanted = chosen or stage_skills
            languages = oer_service.offered_languages(profile.preferred_language, page_lang)
            rows = (
                await oer_service.list_resources(db, skills=wanted, languages=languages)
                if wanted
                else []
            )
            prefs = profile.preferred_formats
            picks = [
                r
                for r in rows
                if setup.matches_format(
                    prefs, fmt=r.format.value, media=r.media, resource_type=r.resource_type
                )
            ]
            ctx["library_picks"] = (picks or rows)[:4]
            ctx["library_matched"] = bool(picks) and bool(prefs)
            ctx["library_skills"] = wanted
    if "schedule" in keys:
        ctx["calendar_status"] = scheduling.calendar_status(
            await scheduling.google_account(db, user)
        )
        ctx["upcoming"] = (await scheduling.upcoming(db, user))[:3]
        ctx["local_text"] = scheduling.local_text
        ctx["day_names"] = scheduling.DAY_NAMES
    if "approvals" in keys:
        pending = [
            a
            for a in await approvals.list_for_user(db, user, limit=10)
            if a.status == ApprovalStatus.PENDING
        ]
        ctx["pending"] = pending[:4]
    if "background" in keys:
        ctx["counts"] = {
            "certificates": len(await profile_service.list_certificates(db, user)),
            "projects": len(await profile_service.list_projects(db, user)),
        }
    return ctx
