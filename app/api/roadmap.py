"""Gap analysis and three-stage roadmap: HTML page + JSON API."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from app.agents import llm
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import is_htmx, templates
from app.models import User
from app.schemas.roadmap import RoadmapOut, RoadmapRequest
from app.services import gap_analysis, next_step, profile_service, stage_check, taxonomy_service
from app.services import resources as resources_service
from app.services import roadmap as roadmap_service
from app.services.roadmap import RoadmapError

router = APIRouter(tags=["roadmap"])

DEFAULT_WEEKLY_HOURS = 5


async def _resolve(db, user: User, data: RoadmapRequest) -> tuple[taxonomy_service.AnyRole, int]:
    profile = await profile_service.get_or_create_profile(db, user)
    role: taxonomy_service.AnyRole | None
    if data.role_key == taxonomy_service.CUSTOM_ROLE_KEY:
        role = await taxonomy_service.custom_role(db, profile.learning_skills)
        if role is None:
            raise RoadmapError("Choose the skills you want to learn first (Setup, step 1).", 422)
    elif data.role_key:
        role = await taxonomy_service.get_role(db, data.role_key)
    else:
        role = await taxonomy_service.match_role(
            db, profile.target_role or profile.target_field
        ) or await taxonomy_service.custom_role(db, profile.learning_skills)
    if role is None:
        raise RoadmapError("Choose a target role to build your roadmap.", 422)
    return role, data.weekly_hours or profile.weekly_hours or DEFAULT_WEEKLY_HOURS


# ---------------------------------------------------------------- HTML
@router.get("/roadmap", response_class=HTMLResponse)
async def roadmap_page(request: Request, user: CurrentUser, db: DB):
    return await _page(request, user, db)


async def _page(request: Request, user: User, db, error: str | None = None, status: int = 200):
    profile = await profile_service.get_or_create_profile(db, user)
    roadmap = await roadmap_service.active_roadmap(db, user)
    matched = await taxonomy_service.match_role(db, profile.target_role or profile.target_field)
    return templates.TemplateResponse(
        request,
        "roadmap/index.html",
        {
            "user": user,
            "profile": profile,
            "roadmap": roadmap,
            "report": (roadmap.gap_report or {}) if roadmap else {},
            "stale": await roadmap_service.is_stale(db, user, roadmap) if roadmap else False,
            "roles": await taxonomy_service.all_roles(db),
            "custom_skills": [
                r.skill.name
                for r in (
                    await taxonomy_service.custom_role(db, profile.learning_skills)
                    or taxonomy_service.CustomRole()
                ).requirements
            ],
            "custom_key": taxonomy_service.CUSTOM_ROLE_KEY,
            "selected_role": roadmap.role_key
            if roadmap
            else (
                matched.key
                if matched
                else (taxonomy_service.CUSTOM_ROLE_KEY if profile.learning_skills else None)
            ),
            "weekly_hours": profile.weekly_hours or DEFAULT_WEEKLY_HOURS,
            "llm_ready": llm.llm_configured(),
            "today": date.today(),
            "error": error,
            # Yellow only when the check really is the next step, as on the dashboard.
            "check_due": next_step.stage_check_due(
                roadmap_service.current_week(roadmap, date.today()) if roadmap else None
            ),
            "resource_counts": await resources_service.counts_by_stage(
                db, [s.id for s in roadmap.stages] if roadmap else []
            ),
            "checks": {s.id: await stage_check.last_result(db, user, s.id) for s in roadmap.stages}
            if roadmap
            else {},
        },
        status_code=status,
    )


@router.get("/roadmap/weeks", response_class=HTMLResponse)
async def roadmap_weeks(request: Request, user: CurrentUser, db: DB, stage: int | None = None):
    """The week-by-week plan on its own page, one stage at a time or all of them."""
    roadmap = await roadmap_service.active_roadmap(db, user)
    if roadmap is None:
        return RedirectResponse("/roadmap", status_code=303)
    planned = [s for s in roadmap.stages if s.weekly_plan]
    shown = [s for s in planned if s.order == stage] or planned
    now = roadmap_service.current_week(roadmap, date.today())
    return templates.TemplateResponse(
        request,
        "roadmap/weeks.html",
        {
            "user": user,
            "roadmap": roadmap,
            "planned": planned,
            "shown": shown,
            "stage": stage if any(s.order == stage for s in planned) else None,
            "starts": roadmap_service.week_starts(roadmap),
            "current_week": now["week"]["week"] if now else None,
        },
    )


@router.post("/roadmap", dependencies=[Depends(rate_limit(5, 60))])
async def roadmap_generate(request: Request, user: CurrentUser, db: DB):
    form = await request.form()
    try:
        data = RoadmapRequest(
            role_key=str(form.get("role_key") or "") or None,
            weekly_hours=int(str(form.get("weekly_hours"))) if form.get("weekly_hours") else None,
        )
        role, hours = await _resolve(db, user, data)
        await roadmap_service.generate(db, user, role, hours)
    except (ValidationError, ValueError):
        return await _page(request, user, db, "Weekly hours must be a number from 1 to 80.", 422)
    except RoadmapError as exc:
        return await _page(request, user, db, exc.message, exc.status_code)
    if is_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": "/roadmap"})
    return RedirectResponse("/roadmap", status_code=303)


# ---------------------------------------------------------------- JSON API
@router.get("/api/v1/roadmap", response_model=RoadmapOut)
async def get_roadmap(user: CurrentUser, db: DB):
    roadmap = await roadmap_service.active_roadmap(db, user)
    if roadmap is None:
        raise HTTPException(status_code=404, detail="No roadmap yet")
    return roadmap


@router.post(
    "/api/v1/roadmap",
    response_model=RoadmapOut,
    status_code=201,
    dependencies=[Depends(rate_limit(5, 60))],
)
async def create_roadmap(data: RoadmapRequest, user: CurrentUser, db: DB):
    """Run the gap analysis and build a new active three-stage roadmap."""
    try:
        role, hours = await _resolve(db, user, data)
        roadmap = await roadmap_service.generate(db, user, role, hours)
    except RoadmapError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return await roadmap_service.active_roadmap(db, user) or roadmap


@router.get("/api/v1/roadmap/gaps")
async def get_gaps(user: CurrentUser, db: DB, role_key: str | None = None) -> dict[str, Any]:
    """Gap analysis for a role (default: the profile's target role) without saving anything."""
    try:
        role, _ = await _resolve(db, user, RoadmapRequest(role_key=role_key))
    except RoadmapError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    profile = await profile_service.get_or_create_profile(db, user)
    return await gap_analysis.gap_report(db, user, profile, role)
