"""The one thing to do next, for the yellow card at the top of the dashboard.

The brand promises "Know your next step", so the dashboard names exactly one. `choose` walks the
same order as the product: set up, choose a target, check your level, build the roadmap, do this
week, take the stage check, look at jobs (or, while the Career section is closed, keep learning in
the open library). It only picks a key and the facts the card needs; the
wording lives in templates/dashboard/_next_step.html so both languages stay together.
"""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.models import Profile, Roadmap


def stage_check_due(this_week: dict[str, Any] | None) -> bool:
    """True once the stage's planned weeks are over, or this week holds nothing but the check."""
    if this_week is None:
        return False
    items = this_week["week"].get("items", [])
    return bool(this_week["overdue"] or not items or items[0]["kind"] == "checkpoint")


def choose(
    profile: Profile,
    *,
    setup_step: str | None,
    roadmap: Roadmap | None,
    this_week: dict[str, Any] | None,
) -> dict[str, Any]:
    if setup_step:
        return {"key": "setup"}
    if roadmap is None:
        if not profile.target_role and not profile.learning_skills:
            return {"key": "target"}
        if profile.level_summary is None:
            return {"key": "level_check"}
        return {"key": "build_roadmap"}
    if this_week is None:
        return {"key": "jobs" if get_settings().career_enabled else "finished"}
    if stage_check_due(this_week):
        return {"key": "stage_check", "stage": this_week["stage"]}
    return {"key": "this_week", "item": this_week["week"]["items"][0], "week": this_week}
