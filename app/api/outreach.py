"""Phase 9 pages: application tracker, recruiter outreach (drafts, approval, Gmail), stop list."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import templates
from app.models import ApprovalStatus
from app.services import applications, approvals, cv, job_matching, notifications, outreach
from app.services.applications import TrackerError
from app.services.outreach import OutreachError

# The tracker and the messages are separate parts of the Career section (CAREER_OPEN).
tracker = APIRouter(tags=["applications"])
router = APIRouter(tags=["outreach"])

STATUS_LABEL = {
    "drafted": "Draft",
    "approved": "Sending",
    "sent": "Sent",
    "replied": "Replied",
    "failed": "Not sent",
    "discarded": "Discarded",
}


def _flash(request: Request, message: str, kind: str = "error") -> None:
    request.session["flash"] = message[:400]
    request.session["flash_kind"] = kind


def _pop_flash(request: Request) -> tuple[str | None, str]:
    return request.session.pop("flash", None), request.session.pop("flash_kind", "error")


async def _form(request: Request) -> dict[str, Any]:
    return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}


async def _match(db, user, match_id: str):
    match = await job_matching.get_match(db, user, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return match


async def _message(db, user, message_id: str):
    msg = await outreach.get_message(db, user, message_id)
    if msg is None:
        raise HTTPException(status_code=404, detail="Message not found")
    return msg


def _messages_open() -> bool:
    return "outreach" in get_settings().career_parts_open


def _linkedin_people_search(company: str | None) -> str | None:
    """A normal LinkedIn search the user opens themselves (no scraping, no automation)."""
    if not company:
        return None
    return "https://www.linkedin.com/search/results/people/?keywords=" + quote(
        f"recruiter {company}"
    )


# ================================================================ tracker
@tracker.get("/applications", response_class=HTMLResponse)
async def applications_page(request: Request, user: CurrentUser, db: DB, status: str | None = None):
    matches = await applications.tracked(db, user)
    shown = [m for m in matches if not status or m.status.value == status]
    error, kind = _pop_flash(request)
    return templates.TemplateResponse(
        request,
        "applications/index.html",
        {
            "user": user,
            "matches": shown,
            "total": len(matches),
            "counts": applications.counts(matches),
            "labels": applications.LABELS,
            "filter": status,
            "summary": await applications.message_summary(db, user) if _messages_open() else {},
            "due": applications.due_follow_ups(matches),
            "error": error,
            "flash_kind": kind,
        },
    )


@tracker.get("/applications/{match_id}", response_class=HTMLResponse)
async def application_detail(match_id: str, request: Request, user: CurrentUser, db: DB):
    match = await _match(db, user, match_id)
    if applications.detect_contact(match):
        await db.commit()
    error, kind = _pop_flash(request)
    return templates.TemplateResponse(
        request,
        "applications/detail.html",
        {
            "user": user,
            "m": match,
            "j": match.job,
            "labels": applications.LABELS,
            "pipeline": applications.PIPELINE,
            "messages": await outreach.list_messages(db, user, match_id=match.id),
            "status_label": STATUS_LABEL,
            "versions": await cv.list_versions(db, user),
            "people_search": _linkedin_people_search(match.job.company),
            "error": error,
            "flash_kind": kind,
        },
    )


@tracker.post("/applications/{match_id}")
async def application_update(match_id: str, request: Request, user: CurrentUser, db: DB):
    match = await _match(db, user, match_id)
    try:
        await applications.update(db, user, match, await _form(request))
        _flash(request, "Saved.", "ok")
    except TrackerError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/applications/{match_id}", status_code=303)


@router.post("/applications/{match_id}/messages", dependencies=[Depends(rate_limit(10, 60))])
async def application_new_message(match_id: str, request: Request, user: CurrentUser, db: DB):
    match = await _match(db, user, match_id)
    form = await _form(request)
    try:
        if form.get("channel") == "manual":
            msg, notes = await outreach.create_manual_draft(db, user, match)
        else:
            msg, notes = await outreach.create_draft(
                db,
                user,
                match,
                to_email=form.get("to_email", ""),
                to_name=form.get("to_name"),
                confirmed_basis=bool(form.get("contact_confirm")),
            )
    except OutreachError as exc:
        _flash(request, exc.message)
        return RedirectResponse(f"/applications/{match_id}#contact", status_code=303)
    if notes:
        _flash(request, " ".join(notes), "note")
    return RedirectResponse(f"/outreach/{msg.id}", status_code=303)


# ================================================================ outreach log + stop list
@router.get("/outreach", response_class=HTMLResponse)
async def outreach_page(request: Request, user: CurrentUser, db: DB):
    if not get_settings().scheduler_enabled:  # the hosted site has no background checks
        await notifications.message_follow_ups(db, user)
        await db.commit()
    messages = await outreach.list_messages(db, user)
    error, kind = _pop_flash(request)
    matches = {m.id: m for m in await applications.tracked(db, user)}
    return templates.TemplateResponse(
        request,
        "outreach/index.html",
        {
            "user": user,
            "messages": messages,
            "matches": matches,
            "status_label": STATUS_LABEL,
            "usage": await outreach.usage(db, user),
            "stops": await outreach.stop_list(db, user),
            "gmail": outreach.gmail_status(await outreach.google_account(db, user)),
            "error": error,
            "flash_kind": kind,
        },
    )


@router.post("/outreach/stop-list")
async def stop_add(request: Request, user: CurrentUser, db: DB):
    form = await _form(request)
    try:
        entry = await outreach.add_stop(db, user, form.get("entry", ""), form.get("reason"))
        await db.commit()
        _flash(request, f"{entry} is on your stop list. Nothing will be sent to it.", "ok")
    except OutreachError as exc:
        _flash(request, exc.message)
    return RedirectResponse("/outreach#stop-list", status_code=303)


@router.post("/outreach/stop-list/{entry_id}/delete")
async def stop_remove(entry_id: str, request: Request, user: CurrentUser, db: DB):
    try:
        await outreach.remove_stop(db, user, entry_id)
        await db.commit()
    except OutreachError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return RedirectResponse("/outreach#stop-list", status_code=303)


# ================================================================ one message
@router.get("/outreach/{message_id}", response_class=HTMLResponse)
async def message_page(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    match = await outreach.match_for(db, user, msg)
    approval = await approvals.get(db, user, msg.approval_id) if msg.approval_id else None
    if approval is not None and approval.status != ApprovalStatus.PENDING:
        approval = None
    original = (
        await outreach.get_message(db, user, msg.follow_up_of_id) if msg.follow_up_of_id else None
    )
    error, kind = _pop_flash(request)
    return templates.TemplateResponse(
        request,
        "outreach/message.html",
        {
            "user": user,
            "msg": msg,
            "m": match,
            "approval": approval,
            "expired": approval is not None and approvals.is_expired(approval),
            "original": original,
            "editable": outreach.editable(msg),
            "status_label": STATUS_LABEL,
            "versions": await cv.list_versions(db, user),
            "usage": await outreach.usage(db, user),
            "gmail": outreach.gmail_status(await outreach.google_account(db, user)),
            "people_search": _linkedin_people_search(match.job.company if match else None),
            "mailto": (
                f"mailto:{quote(msg.to_email)}?subject={quote(msg.subject)}&body={quote(msg.body)}"
                if msg.to_email
                else None
            ),
            "error": error,
            "flash_kind": kind,
        },
    )


@router.post("/outreach/{message_id}")
async def message_edit(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    try:
        await outreach.edit_draft(db, user, msg, await _form(request))
        _flash(request, "Saved. Review it, then ask to send it.", "ok")
    except OutreachError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/outreach/{message_id}", status_code=303)


@router.post("/outreach/{message_id}/request")
async def message_request(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    try:
        await outreach.request_approval(db, user, msg)
    except OutreachError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/outreach/{message_id}#send", status_code=303)


@router.post("/outreach/{message_id}/send", dependencies=[Depends(rate_limit(10, 60))])
async def message_send(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    form = await _form(request)
    if form.get("approval_id") != msg.approval_id:
        _flash(request, "This approval is out of date. Please review the message again.")
        return RedirectResponse(f"/outreach/{message_id}#send", status_code=303)
    try:
        await outreach.send_approved(db, user, form["approval_id"])
        _flash(request, f"Sent from your Gmail to {msg.to_email}.", "ok")
    except (OutreachError, approvals.ApprovalError) as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/outreach/{message_id}", status_code=303)


@router.post("/outreach/{message_id}/manual")
async def message_manual(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    try:
        await outreach.mark_sent_manually(db, user, msg)
        _flash(request, "Recorded as sent by you.", "ok")
    except OutreachError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/outreach/{message_id}", status_code=303)


@router.post("/outreach/{message_id}/resolve")
async def message_resolve(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    delivered = (await _form(request)).get("delivered") == "yes"
    try:
        await outreach.resolve_uncertain(db, user, msg, delivered=delivered)
        _flash(
            request,
            "Recorded as sent." if delivered else "Back to draft. You can send it again.",
            "ok",
        )
    except OutreachError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/outreach/{message_id}", status_code=303)


@router.post("/outreach/{message_id}/replied")
async def message_replied(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    form = await _form(request)
    try:
        await outreach.mark_replied(db, user, msg, stop=bool(form.get("stop")))
        _flash(request, "Marked as replied. No follow-up will be suggested.", "ok")
    except OutreachError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/outreach/{message_id}", status_code=303)


@router.post("/outreach/{message_id}/discard")
async def message_discard(message_id: str, request: Request, user: CurrentUser, db: DB):
    msg = await _message(db, user, message_id)
    try:
        await outreach.discard(db, user, msg)
    except OutreachError as exc:
        _flash(request, exc.message)
        return RedirectResponse(f"/outreach/{message_id}", status_code=303)
    target = f"/applications/{msg.job_match_id}" if msg.job_match_id else "/outreach"
    return RedirectResponse(target, status_code=303)


@router.get("/outreach/{message_id}/cv.pdf")
async def message_attachment(message_id: str, user: CurrentUser, db: DB):
    """Exactly the CV file that this message attaches."""
    msg = await _message(db, user, message_id)
    att = await outreach.attachment_for(db, user, msg)
    return Response(
        att.content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{att.filename}"'},
    )


# ================================================================ JSON
@tracker.get("/api/v1/applications")
async def api_applications(user: CurrentUser, db: DB):
    return [
        {
            "id": m.id,
            "title": m.job.title,
            "company": m.job.company,
            "status": m.status.value,
            "contact_email": m.contact_email,
            "follow_up_at": m.follow_up_at.isoformat() if m.follow_up_at else None,
            "notes": m.notes,
            "url": m.job.url,
        }
        for m in await applications.tracked(db, user)
    ]


@router.get("/api/v1/outreach/messages")
async def api_messages(user: CurrentUser, db: DB):
    return [
        {
            "id": m.id,
            "job_match_id": m.job_match_id,
            "channel": m.channel,
            "to": m.to_email,
            "subject": m.subject,
            "status": m.status.value,
            "sent_at": m.sent_at.isoformat() if m.sent_at else None,
            "provider_message_id": m.provider_message_id,
            "follow_up_of": m.follow_up_of_id,
        }
        for m in await outreach.list_messages(db, user)
    ]
