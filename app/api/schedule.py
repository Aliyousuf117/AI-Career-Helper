"""Phase 5 pages: Schedule, workshop scheduling/registration, and the Approval Queue."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api.auth import _safe_next
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import templates
from app.models import ApprovalRequest, ApprovalStatus
from app.services import (
    approvals,
    career_profile,
    notifications,
    outreach,
    profile_service,
    resources,
    scheduling,
    setup,
)
from app.services import registration as reg_service
from app.services.scheduling import DAY_NAMES, SchedulingError

router = APIRouter(tags=["schedule"])


def _flash(request: Request, message: str) -> None:
    """One-time message shown on the next page (kept in the signed session, not the URL)."""
    request.session["flash"] = message[:300]


def _pop_flash(request: Request) -> str | None:
    return request.session.pop("flash", None)


def _err(
    exc: SchedulingError
    | reg_service.RegistrationFlowError
    | approvals.ApprovalError
    | career_profile.ProfileError,
):
    return HTTPException(status_code=exc.status_code, detail=exc.message)


async def _schedule_context(db, user, week_of: date | None = None) -> dict[str, Any]:
    profile = await profile_service.get_or_create_profile(db, user)
    week = await scheduling.week_view(db, user, profile, week_of, date.today())
    queue = await approvals.list_for_user(db, user, limit=10)
    return {
        "user": user,
        "profile": profile,
        "week": week,
        "availability": profile.availability
        or {"days": [0, 2, 4], "start": "18:00", "end": "20:00", "session_minutes": 60},
        "day_names": DAY_NAMES,
        "calendar_status": week["calendar_status"],
        "upcoming": await scheduling.upcoming(db, user),
        "workshops": await scheduling.selected_workshops(db, user),
        "pending": [a for a in queue if a.status == ApprovalStatus.PENDING],
        "notices": await notifications.unread(db, user),
        "error": None,
        "local_text": scheduling.local_text,
        "local_hm": scheduling.local_hm,
    }


@router.get("/schedule", response_class=HTMLResponse)
async def schedule_page(request: Request, user: CurrentUser, db: DB, week: str | None = None):
    try:
        week_of = date.fromisoformat(week) if week else None
    except ValueError:
        week_of = None
    ctx = await _schedule_context(db, user, week_of)
    ctx["saved"] = request.query_params.get("saved")
    return templates.TemplateResponse(request, "schedule/index.html", ctx)


@router.post("/schedule/preferences", response_class=HTMLResponse)
async def save_preferences(request: Request, user: CurrentUser, db: DB):
    form = await request.form()
    try:
        minutes = int(str(form.get("session_minutes") or 0))
        availability = scheduling.validate_availability(
            [int(str(d)) for d in form.getlist("days")],
            str(form.get("start", "")),
            str(form.get("end", "")),
            minutes,
        )
        if form.get("sessions_per_week"):
            availability = setup.check_sessions(availability, int(str(form["sessions_per_week"])))
        await scheduling.save_preferences(db, user, str(form.get("timezone", "")), availability)
    except (SchedulingError, setup.SetupError, ValueError) as exc:
        ctx = await _schedule_context(db, user)
        ctx["error"] = (
            exc.message
            if isinstance(exc, (SchedulingError, setup.SetupError))
            else "Please check the numbers."
        )
        return templates.TemplateResponse(request, "schedule/index.html", ctx, status_code=422)
    return RedirectResponse("/schedule?saved=1", status_code=303)


@router.post("/schedule/study", dependencies=[Depends(rate_limit(10, 60))])
async def plan_study(user: CurrentUser, db: DB, weeks: Annotated[int, Form()] = 1):
    try:
        approval = await scheduling.preview_study(db, user, weeks)
    except SchedulingError as exc:
        raise _err(exc) from exc
    return RedirectResponse(f"/approvals/{approval.id}", status_code=303)


# ---------- Workshops ----------
async def _workshop(db, user, resource_id: str):
    resource = await resources.get_resource(db, user, resource_id)
    if resource is None or resource.kind not in ("workshop", "event"):
        raise HTTPException(status_code=404, detail="Workshop not found")
    return resource


@router.get("/schedule/workshops/{resource_id}", response_class=HTMLResponse)
async def workshop_page(resource_id: str, request: Request, user: CurrentUser, db: DB):
    resource = await _workshop(db, user, resource_id)
    profile = await profile_service.get_or_create_profile(db, user)
    return templates.TemplateResponse(
        request,
        "schedule/workshop.html",
        {
            "user": user,
            "r": resource,
            "profile": profile,
            "registration": await reg_service.latest_for(db, user, resource.id),
            "registration_ready": reg_service.driver_factory() is not None,
            "error": _pop_flash(request),
        },
    )


@router.post(
    "/schedule/workshops/{resource_id}/calendar", dependencies=[Depends(rate_limit(10, 60))]
)
async def workshop_calendar(
    resource_id: str,
    user: CurrentUser,
    db: DB,
    day: Annotated[date, Form()],
    start: Annotated[str, Form()],
    minutes: Annotated[int, Form()],
    timezone: Annotated[str, Form()],
):
    resource = await _workshop(db, user, resource_id)
    try:
        approval = await scheduling.preview_workshop(
            db, user, resource, day, start, minutes, timezone
        )
    except SchedulingError as exc:
        raise _err(exc) from exc
    return RedirectResponse(f"/approvals/{approval.id}", status_code=303)


@router.post(
    "/schedule/workshops/{resource_id}/register", dependencies=[Depends(rate_limit(5, 60))]
)
async def workshop_register(resource_id: str, request: Request, user: CurrentUser, db: DB):
    resource = await _workshop(db, user, resource_id)
    try:
        reg = await reg_service.prepare(db, user, resource)
    except reg_service.RegistrationFlowError as exc:
        _flash(request, exc.message)
        return RedirectResponse(f"/schedule/workshops/{resource_id}", status_code=303)
    return RedirectResponse(f"/registrations/{reg.id}", status_code=303)


# ---------- Registration preview / confirm ----------
async def _registration(db, user, registration_id: str):
    reg = await reg_service.get(db, user, registration_id)
    if reg is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    return reg


async def _registration_page(
    request, db, user, reg, problems=None, values=None, status=200, ticks=None
):
    resource = await resources.get_resource(db, user, reg.resource_id)
    preview = reg.preview or {}
    return templates.TemplateResponse(
        request,
        "schedule/registration.html",
        {
            "user": user,
            "reg": reg,
            "r": resource,
            "snapshot": preview.get("snapshot", {}),
            "rows": preview.get("rows", []),
            "problems": problems or [],
            "values": values or {},
            "ticks": ticks or set(),
        },
        status_code=status,
    )


@router.get("/registrations/{registration_id}", response_class=HTMLResponse)
async def registration_page(registration_id: str, request: Request, user: CurrentUser, db: DB):
    reg = await _registration(db, user, registration_id)
    return await _registration_page(request, db, user, reg)


@router.post(
    "/registrations/{registration_id}/confirm",
    response_class=HTMLResponse,
    dependencies=[Depends(rate_limit(5, 60))],
)
async def registration_confirm(registration_id: str, request: Request, user: CurrentUser, db: DB):
    reg = await _registration(db, user, registration_id)
    form = await request.form()
    if form.get("confirm") != "yes":
        return await _registration_page(
            request,
            db,
            user,
            reg,
            ["Tick the confirmation box to send this registration."],
            {k: str(v) for k, v in form.items()},
            422,
            {str(v) for v in form.getlist("tick")},
        )
    values = {k: str(v) for k, v in form.items() if k.startswith(("f", "r-"))}
    ticks = {str(v) for v in form.getlist("tick")}
    try:
        reg = await reg_service.confirm(db, user, reg, values, ticks)
    except reg_service.RegistrationFlowError as exc:
        return await _registration_page(
            request, db, user, reg, exc.problems or [exc.message], values, exc.status_code, ticks
        )
    return RedirectResponse(f"/registrations/{reg.id}", status_code=303)


@router.post("/registrations/{registration_id}/cancel")
async def registration_cancel(registration_id: str, user: CurrentUser, db: DB):
    reg = await _registration(db, user, registration_id)
    try:
        await reg_service.cancel(db, user, reg)
    except reg_service.RegistrationFlowError as exc:
        raise _err(exc) from exc
    return RedirectResponse(f"/schedule/workshops/{reg.resource_id}", status_code=303)


# ---------- Approval Queue ----------
async def _approval(db, user, approval_id: str) -> ApprovalRequest:
    approval = await approvals.get(db, user, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return approval


@router.get("/nav/approvals-badge", response_class=HTMLResponse)
async def approvals_badge(user: CurrentUser, db: DB):
    """The pending count next to "Approvals" in the menu (empty when nothing is waiting)."""
    count = await approvals.pending_count(db, user)
    if not count:
        return HTMLResponse("")
    label = "99+" if count > 99 else str(count)
    return HTMLResponse(
        f'<span class="nav-count" aria-label="{count} waiting for your approval">{label}</span>'
    )


@router.get("/approvals", response_class=HTMLResponse)
async def approvals_page(request: Request, user: CurrentUser, db: DB):
    return templates.TemplateResponse(
        request,
        "schedule/approvals.html",
        {
            "user": user,
            "items": await approvals.list_for_user(db, user),
            "is_expired": approvals.is_expired,
        },
    )


@router.get("/approvals/{approval_id}", response_class=HTMLResponse)
async def approval_page(approval_id: str, request: Request, user: CurrentUser, db: DB):
    approval = await _approval(db, user, approval_id)
    if approval.action_type == approvals.REGISTRATION:
        return RedirectResponse(
            f"/registrations/{approval.payload.get('registration_id')}", status_code=303
        )
    if approval.action_type == career_profile.PROFILE_APPLY:
        return RedirectResponse(
            f"/profile/drafts/{approval.payload.get('version_id')}", status_code=303
        )
    if approval.action_type == outreach.GMAIL_SEND:
        return RedirectResponse(
            f"/outreach/{approval.payload.get('message_id')}#send", status_code=303
        )
    account = await scheduling.google_account(db, user)
    return templates.TemplateResponse(
        request,
        "schedule/approval.html",
        {
            "user": user,
            "a": approval,
            "notes": scheduling.shown_notes(approval),
            "events": await scheduling.events_for(db, approval.id),
            "calendar_status": scheduling.calendar_status(account),
            "expired": approval.status == ApprovalStatus.PENDING and approvals.is_expired(approval),
            "local_text": scheduling.local_text,
            "local_hm": scheduling.local_hm,
            "error": _pop_flash(request),
        },
    )


@router.post("/approvals/{approval_id}/approve", dependencies=[Depends(rate_limit(10, 60))])
async def approval_approve(approval_id: str, request: Request, user: CurrentUser, db: DB):
    approval = await _approval(db, user, approval_id)
    if approval.action_type == outreach.GMAIL_SEND:
        # Emails are approved on their own page, where the exact message and attachment are shown.
        return RedirectResponse(
            f"/outreach/{approval.payload.get('message_id')}#send", status_code=303
        )
    try:
        await scheduling.approve(db, user, approval_id)
    except (SchedulingError, approvals.ApprovalError) as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/approvals/{approval_id}", status_code=303)


@router.post("/approvals/{approval_id}/decline")
async def approval_decline(approval_id: str, user: CurrentUser, db: DB):
    approval = await _approval(db, user, approval_id)
    try:
        if approval.action_type == approvals.REGISTRATION:
            reg = await reg_service.get(db, user, approval.payload.get("registration_id", ""))
            if reg is not None:
                await reg_service.cancel(db, user, reg)
        elif approval.action_type == career_profile.PROFILE_APPLY:
            version = await career_profile.get_version(
                db, user, approval.payload.get("version_id", "")
            )
            if version is not None:
                await career_profile.discard(db, user, version)
        elif approval.action_type == outreach.GMAIL_SEND:
            await outreach.decline(db, user, approval_id)
        else:
            await scheduling.decline(db, user, approval_id)
    except (
        approvals.ApprovalError,
        reg_service.RegistrationFlowError,
        career_profile.ProfileError,
    ) as exc:
        raise _err(exc) from exc
    return RedirectResponse("/approvals", status_code=303)


@router.get("/approvals/{approval_id}/calendar.ics")
async def approval_ics(approval_id: str, user: CurrentUser, db: DB):
    try:
        body = await scheduling.ics_for(db, user, approval_id)
    except SchedulingError as exc:
        raise _err(exc) from exc
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ai-career-helper-plan.ics"'},
    )


@router.post("/notifications/read")
async def notifications_read(request: Request, user: CurrentUser, db: DB):
    form = await request.form()
    await notifications.mark_read(db, user, str(form.get("id") or "") or None)
    return RedirectResponse(_safe_next(str(form.get("next") or "/schedule")), status_code=303)


# ---------- JSON API ----------
@router.get("/api/v1/approvals")
async def api_approvals(user: CurrentUser, db: DB):
    return [
        {
            "id": a.id,
            "action_type": a.action_type,
            "title": a.title,
            "status": a.status.value,
            "preview": a.preview,
            "created_at": a.created_at.isoformat(),
        }
        for a in await approvals.list_for_user(db, user)
    ]


@router.get("/api/v1/schedule/events")
async def api_events(user: CurrentUser, db: DB):
    return [
        {
            "id": e.id,
            "kind": e.kind,
            "title": e.title,
            "start": e.start_at.isoformat(),
            "end": e.end_at.isoformat(),
            "timezone": e.timezone,
            "status": e.status,
            "html_link": e.html_link,
        }
        for e in await scheduling.upcoming(db, user)
    ]
