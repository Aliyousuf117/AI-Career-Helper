"""Learning resources per roadmap stage: HTML page + JSON API."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.core.deps import DB, CurrentUser
from app.core.i18n import request_lang
from app.core.rate_limit import rate_limit
from app.core.templating import is_htmx, templates
from app.integrations.search import get_search_provider
from app.models import ResourceStatus, User
from app.schemas.resources import ResourceOut, ResourceSearchOut, ResourceStatusUpdate
from app.services import resources as resources_service
from app.services import roadmap as roadmap_service
from app.services.resources import ResourceError

router = APIRouter(tags=["resources"])


async def _owned_stage(db, user: User, stage_id: str):
    stage = await resources_service.get_stage(db, user, stage_id)
    if stage is None:
        raise HTTPException(status_code=404, detail="Stage not found")
    return stage


async def _set_status(db, user: User, resource_id: str, status: str):
    resource = await resources_service.get_resource(db, user, resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    resource.status = ResourceStatus(status)
    await db.commit()
    return resource


# ---------------------------------------------------------------- HTML
@router.get("/resources", response_class=HTMLResponse)
async def resources_page(
    request: Request,
    user: CurrentUser,
    db: DB,
    stage: int | None = None,
    free: bool = False,
    found: int | None = None,
    dropped: int = 0,
    starter: bool = False,
    failed: bool = False,
):
    roadmap = await roadmap_service.active_roadmap(db, user)
    current = None
    if roadmap is not None:
        stages = roadmap.stages
        current = next((s for s in stages if s.order == stage), None) or next(
            (s for s in stages if s.status.value == "active"), stages[0] if stages else None
        )
    items = await resources_service.list_for_stage(db, current, free_only=free) if current else []
    return templates.TemplateResponse(
        request,
        "resources/index.html",
        {
            "user": user,
            "roadmap": roadmap,
            "stage": current,
            "free_only": free,
            "view": resources_service.group_by_skill(current, items) if current else None,
            "counts": await resources_service.counts_by_stage(
                db, [s.id for s in roadmap.stages] if roadmap else []
            ),
            "search_ready": get_search_provider() is not None,
            "result": {"found": found, "dropped": dropped, "starter": starter, "failed": failed},
        },
    )


@router.post("/resources/stages/{stage_id}/find", dependencies=[Depends(rate_limit(3, 60))])
async def resources_find(stage_id: str, request: Request, user: CurrentUser, db: DB):
    stage = await _owned_stage(db, user, stage_id)
    order = stage.order
    try:
        result = await resources_service.find_for_stage(db, user, stage, request_lang(request))
    except ResourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    query = (
        f"stage={order}&found={result['found']}&dropped={result['links_dropped']}"
        f"&starter={str(result['used_starter_list']).lower()}"
        f"&failed={str(result['search_failed']).lower()}"
    )
    return RedirectResponse(f"/resources?{query}", status_code=303)


@router.post("/resources/{resource_id}/status", response_class=HTMLResponse)
async def resources_status(resource_id: str, request: Request, user: CurrentUser, db: DB):
    form = await request.form()
    try:
        data = ResourceStatusUpdate(status=str(form.get("status")))  # type: ignore[arg-type]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Unknown status") from exc
    resource = await _set_status(db, user, resource_id, data.status)
    if not is_htmx(request):
        return RedirectResponse("/resources", status_code=303)
    if resource.status == ResourceStatus.DISMISSED:
        return Response(status_code=200)  # HTMX removes the card
    return templates.TemplateResponse(request, "resources/_card.html", {"r": resource})


# ---------------------------------------------------------------- JSON API
@router.get("/api/v1/roadmap/stages/{stage_id}/resources", response_model=list[ResourceOut])
async def get_resources(stage_id: str, user: CurrentUser, db: DB, free: bool = False):
    stage = await _owned_stage(db, user, stage_id)
    return await resources_service.list_for_stage(db, stage, free_only=free)


@router.post(
    "/api/v1/roadmap/stages/{stage_id}/resources",
    response_model=ResourceSearchOut,
    status_code=201,
    dependencies=[Depends(rate_limit(3, 60))],
)
async def find_resources(stage_id: str, request: Request, user: CurrentUser, db: DB):
    """Search, rank and verify resources for a stage, replacing its unchosen suggestions."""
    stage = await _owned_stage(db, user, stage_id)
    try:
        return await resources_service.find_for_stage(db, user, stage, request_lang(request))
    except ResourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch("/api/v1/resources/{resource_id}", response_model=ResourceOut)
async def update_resource(resource_id: str, data: ResourceStatusUpdate, user: CurrentUser, db: DB):
    return await _set_status(db, user, resource_id, data.status)
