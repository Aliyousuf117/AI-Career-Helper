"""First-run setup wizard: /welcome -> skills -> formats -> schedule -> about -> dashboard.

It opens right after sign-up and ends on the dashboard. Each step saves on its
own, so leaving halfway keeps what was answered; "Skip for now" moves on to the next step. Until
setup is finished, opening the dashboard leads back to the first unanswered step.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.datastructures import UploadFile

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.templating import templates
from app.models import Budget, DocumentKind, ExtractionStatus, User, UserStatus
from app.services import documents, profile_service, scheduling, setup, taxonomy_service

router = APIRouter(tags=["welcome"])

DEFAULT_AVAILABILITY = {
    "days": [0, 2, 4],
    "start": "18:00",
    "end": "20:00",
    "session_minutes": 60,
    "sessions_per_week": 3,
}


async def _context(db: DB, user: User, step: str, **extra: Any) -> dict[str, Any]:
    profile = await profile_service.get_or_create_profile(db, user)
    return {
        "user": user,
        "profile": profile,
        "step": step,
        "steps": setup.STEPS,
        "step_labels": setup.STEP_LABELS,
        "first_name": setup.first_name(user),
        "initials": setup.initials(user),
        "error": None,
        **extra,
    }


def _render(request: Request, template: str, ctx: dict[str, Any], status_code: int = 200):
    return templates.TemplateResponse(request, template, ctx, status_code=status_code)


@router.post("/welcome/skip")
async def skip_to_the_end(user: CurrentUser, db: DB) -> Response:
    """'Skip for now' on the last step: setup is finished, unanswered parts can come later."""
    await setup.finish(db, user)
    return RedirectResponse("/dashboard?welcome=skipped", status_code=303)


@router.get("/welcome")
async def welcome(user: CurrentUser, db: DB) -> Response:
    profile = await profile_service.get_or_create_profile(db, user)
    step = setup.next_step(profile)
    return RedirectResponse(f"/welcome/{step}" if step else "/dashboard", status_code=303)


# ---------------------------------------------------------------- 1. skills
async def _skills_ctx(db: DB, user: User, chosen: list[str] | None = None, **extra: Any):
    ctx = await _context(db, user, "skills", **extra)
    ctx["groups"] = setup.group_skills(await taxonomy_service.all_skills(db))
    ctx["chosen"] = set(chosen if chosen is not None else ctx["profile"].learning_skills or [])
    ctx["min_skills"], ctx["max_skills"] = setup.MIN_SKILLS, setup.MAX_SKILLS
    return ctx


@router.get("/welcome/skills", response_class=HTMLResponse)
async def skills_page(request: Request, user: CurrentUser, db: DB):
    return _render(request, "welcome/skills.html", await _skills_ctx(db, user))


@router.post("/welcome/skills", response_class=HTMLResponse)
async def skills_submit(request: Request, user: CurrentUser, db: DB):
    keys = [str(k) for k in (await request.form()).getlist("skills")]
    try:
        await setup.save_skills(db, user, keys)
    except setup.SetupError as exc:
        ctx = await _skills_ctx(db, user, chosen=keys, error=exc.message)
        return _render(request, "welcome/skills.html", ctx, status_code=exc.status_code)
    return RedirectResponse("/welcome/formats", status_code=303)


# ---------------------------------------------------------------- 2. formats
async def _formats_ctx(db: DB, user: User, chosen: list[str] | None = None, **extra: Any):
    ctx = await _context(db, user, "formats", **extra)
    ctx["formats"] = setup.FORMATS
    ctx["chosen"] = set(chosen if chosen is not None else ctx["profile"].preferred_formats or [])
    return ctx


@router.get("/welcome/formats", response_class=HTMLResponse)
async def formats_page(request: Request, user: CurrentUser, db: DB):
    return _render(request, "welcome/formats.html", await _formats_ctx(db, user))


@router.post("/welcome/formats", response_class=HTMLResponse)
async def formats_submit(request: Request, user: CurrentUser, db: DB):
    keys = [str(k) for k in (await request.form()).getlist("formats")]
    try:
        await setup.save_formats(db, user, keys)
    except setup.SetupError as exc:
        ctx = await _formats_ctx(db, user, chosen=keys, error=exc.message)
        return _render(request, "welcome/formats.html", ctx, status_code=exc.status_code)
    return RedirectResponse("/welcome/schedule", status_code=303)


# ---------------------------------------------------------------- 3. schedule
async def _schedule_ctx(db: DB, user: User, form: dict[str, Any] | None = None, **extra: Any):
    ctx = await _context(db, user, "schedule", **extra)
    profile = ctx["profile"]
    ctx["availability"] = form or {**DEFAULT_AVAILABILITY, **(profile.availability or {})}
    ctx["timezone"] = (form or {}).get("timezone", profile.timezone or "")
    ctx["day_names"] = scheduling.DAY_NAMES
    ctx["max_sessions"] = setup.MAX_SESSIONS
    ctx["calendar_status"] = scheduling.calendar_status(await scheduling.google_account(db, user))
    return ctx


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value))
    except ValueError:
        return default


@router.get("/welcome/schedule", response_class=HTMLResponse)
async def schedule_page(request: Request, user: CurrentUser, db: DB):
    return _render(request, "welcome/schedule.html", await _schedule_ctx(db, user))


@router.post("/welcome/schedule", response_class=HTMLResponse)
async def schedule_submit(request: Request, user: CurrentUser, db: DB):
    form = await request.form()
    timezone, start, end = (str(form.get(k, "")) for k in ("timezone", "start", "end"))
    days = [_int(d, -1) for d in form.getlist("days")]
    minutes, sessions = _int(form.get("session_minutes")), _int(form.get("sessions_per_week"))
    values: dict[str, Any] = {
        "timezone": timezone,
        "days": days,
        "start": start,
        "end": end,
        "session_minutes": minutes,
        "sessions_per_week": sessions,
    }
    try:
        await setup.save_schedule(
            db,
            user,
            timezone=timezone,
            days=days,
            start=start,
            end=end,
            session_minutes=minutes,
            sessions_per_week=sessions,
        )
    except setup.SetupError as exc:
        ctx = await _schedule_ctx(db, user, form=values, error=exc.message)
        return _render(request, "welcome/schedule.html", ctx, status_code=exc.status_code)
    if form.get("connect_calendar"):  # Google's consent screen, then back to the last step
        return RedirectResponse(
            "/auth/google/login?calendar=true&next=/welcome/about", status_code=303
        )
    return RedirectResponse("/welcome/about", status_code=303)


# ---------------------------------------------------------------- 4. about you
async def _about_ctx(db: DB, user: User, form: dict[str, Any] | None = None, **extra: Any):
    ctx = await _context(db, user, "about", **extra)
    profile = ctx["profile"]
    ctx["statuses"] = list(UserStatus)
    ctx["budgets"] = list(Budget)
    ctx["roles"] = await taxonomy_service.all_roles(db)
    ctx["values"] = form or {
        "status": profile.status.value if profile.status else "",
        "target_role": profile.target_role or "",
        "goal_date": profile.goal_date.isoformat() if profile.goal_date else "",
        "budget": profile.budget.value if profile.budget else "any",
    }
    ctx["today"] = date.today().isoformat()
    ctx["max_upload_mb"] = get_settings().max_upload_mb
    return ctx


@router.get("/welcome/about", response_class=HTMLResponse)
async def about_page(request: Request, user: CurrentUser, db: DB):
    return _render(request, "welcome/about.html", await _about_ctx(db, user))


@router.post("/welcome/about", response_class=HTMLResponse)
async def about_submit(request: Request, user: CurrentUser, db: DB):
    form = await request.form()
    fields = ("status", "target_role", "goal_date", "budget")
    values = {k: str(form.get(k, "")).strip() for k in fields}
    upload = form.get("cv")
    try:
        await setup.save_about(db, user, **values)
    except setup.SetupError as exc:
        ctx = await _about_ctx(db, user, form=values, error=exc.message)
        return _render(request, "welcome/about.html", ctx, status_code=exc.status_code)
    if isinstance(upload, UploadFile) and upload.filename:
        data = await upload.read(get_settings().max_upload_bytes + 1)
        try:
            doc, is_new = await documents.store_document(
                db, user, upload.filename, data, DocumentKind.CV
            )
        except documents.DocumentError as exc:
            ctx = await _about_ctx(db, user, form=values, error=f"CV: {exc.message}")
            return _render(request, "welcome/about.html", ctx, status_code=exc.status_code)
        if is_new or doc.extraction_status != ExtractionStatus.DONE:
            doc = await documents.run_extraction(db, user, doc)
        return RedirectResponse(f"/documents/{doc.id}", status_code=303)  # review what was found
    if form.get("level_check"):
        return RedirectResponse("/assessment", status_code=303)
    return RedirectResponse("/dashboard?welcome=done", status_code=303)
