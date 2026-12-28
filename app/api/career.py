"""Phase 8 pages: profile optimizer (drafts + approval), CV generator, career agent."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.agents import career_agent, llm
from app.agents.career_agent import AgentError
from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import templates
from app.models import JobMatchStatus
from app.services import career_profile, cv, job_matching
from app.services.career_profile import ProfileError
from app.services.cv import CVError

# One router per part, so each can be opened on its own (CAREER_OPEN).
linkedin_router = APIRouter(tags=["career"])
cv_router = APIRouter(tags=["career"])
agent_router = APIRouter(tags=["career"])
MEDIA = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _flash(request: Request, message: str) -> None:
    request.session["flash"] = message[:300]


# ================================================================ profile optimizer
@linkedin_router.get("/profile/optimize", response_class=HTMLResponse)
async def optimize_page(request: Request, user: CurrentUser, db: DB):
    return templates.TemplateResponse(
        request,
        "career/optimize.html",
        {
            "user": user,
            "versions": await career_profile.list_versions(db, user),
            "llm_ready": llm.llm_configured(),
            "error": request.session.pop("flash", None),
        },
    )


@linkedin_router.post("/profile/optimize", dependencies=[Depends(rate_limit(5, 60))])
async def optimize_create(
    request: Request, user: CurrentUser, db: DB, focus: Annotated[str, Form()] = ""
):
    try:
        version = await career_profile.create_draft(db, user, focus.strip()[:200] or None)
    except ProfileError as exc:
        _flash(request, exc.message)
        return RedirectResponse("/profile/optimize", status_code=303)
    return RedirectResponse(f"/profile/drafts/{version.id}", status_code=303)


async def _version(db, user, version_id: str):
    version = await career_profile.get_version(db, user, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Profile draft not found")
    return version


async def _draft_page(request, db, user, version, error=None, status=200):
    current = await career_profile.current_values(db, user)
    shown = current if version.status != "applied" else (version.before or current)
    return templates.TemplateResponse(
        request,
        "career/draft.html",
        {
            "user": user,
            "v": version,
            "current": shown,
            "error": error or request.session.pop("flash", None),
        },
        status_code=status,
    )


@linkedin_router.get("/profile/drafts/{version_id}", response_class=HTMLResponse)
async def draft_page(version_id: str, request: Request, user: CurrentUser, db: DB):
    return await _draft_page(request, db, user, await _version(db, user, version_id))


@linkedin_router.post("/profile/drafts/{version_id}/apply", response_class=HTMLResponse)
async def draft_apply(version_id: str, request: Request, user: CurrentUser, db: DB):
    version = await _version(db, user, version_id)
    form = {k: str(v) for k, v in (await request.form()).items()}
    try:
        await career_profile.apply(db, user, version, form)
    except ProfileError as exc:
        if exc.status_code == 422:  # show the user's edits again with the problem
            version.content = {
                **version.content,
                "headline": form.get("headline", ""),
                "about": form.get("about", ""),
            }
            return await _draft_page(request, db, user, version, exc.message, 422)
        _flash(request, exc.message)
    return RedirectResponse(f"/profile/drafts/{version_id}", status_code=303)


@linkedin_router.post("/profile/drafts/{version_id}/restore")
async def draft_restore(version_id: str, request: Request, user: CurrentUser, db: DB):
    try:
        await career_profile.restore(db, user, await _version(db, user, version_id))
    except ProfileError as exc:
        _flash(request, exc.message)
    return RedirectResponse(f"/profile/drafts/{version_id}", status_code=303)


@linkedin_router.post("/profile/drafts/{version_id}/discard")
async def draft_discard(version_id: str, request: Request, user: CurrentUser, db: DB):
    try:
        await career_profile.discard(db, user, await _version(db, user, version_id))
    except ProfileError as exc:
        _flash(request, exc.message)
    return RedirectResponse("/profile/optimize", status_code=303)


# ================================================================ CV
async def _matches(db, user):
    return [m for m in await job_matching.list_matches(db, user)][:20]


@cv_router.get("/cv", response_class=HTMLResponse)
async def cv_page(request: Request, user: CurrentUser, db: DB):
    data, sig = await cv.live(db, user)
    return templates.TemplateResponse(
        request,
        "cv/index.html",
        {
            "user": user,
            "cv": data,
            "signature": sig,
            "versions": await cv.list_versions(db, user),
            "matches": await _matches(db, user),
            "error": request.session.pop("flash", None),
        },
    )


def _download(data: dict[str, Any], fmt: str) -> Response:
    if fmt not in MEDIA:
        raise HTTPException(status_code=404, detail="Unknown format")
    body = cv.to_pdf(data) if fmt == "pdf" else cv.to_docx(data)
    return Response(
        body,
        media_type=MEDIA[fmt],
        headers={"Content-Disposition": f'attachment; filename="{cv.filename(data, fmt)}"'},
    )


@cv_router.get("/cv/download.{fmt}")
async def cv_download_live(fmt: str, user: CurrentUser, db: DB, job: str | None = None):
    match = await cv.get_match(db, user, job) if job else None
    if job and match is None:
        raise HTTPException(status_code=404, detail="Job match not found")
    data, _ = await cv.live(db, user, match)
    return _download(data, fmt)


@cv_router.post("/cv/versions", dependencies=[Depends(rate_limit(10, 60))])
async def cv_save(
    request: Request,
    user: CurrentUser,
    db: DB,
    job_match_id: Annotated[str, Form()] = "",
    title: Annotated[str, Form()] = "",
):
    try:
        version = await cv.save_version(db, user, job_match_id or None, title.strip() or None)
    except CVError as exc:
        _flash(request, exc.message)
        return RedirectResponse("/cv", status_code=303)
    return RedirectResponse(f"/cv/{version.id}", status_code=303)


async def _cv_version(db, user, version_id: str):
    version = await cv.get_version(db, user, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="CV version not found")
    return version


@cv_router.get("/cv/{version_id}", response_class=HTMLResponse)
async def cv_version_page(version_id: str, request: Request, user: CurrentUser, db: DB):
    version = await _cv_version(db, user, version_id)
    _, sig = await cv.live(db, user)
    return templates.TemplateResponse(
        request,
        "cv/version.html",
        {
            "user": user,
            "v": version,
            "cv": version.content,
            "outdated": version.signature != sig,
            "saved": request.query_params.get("saved"),
        },
    )


@cv_router.post("/cv/{version_id}")
async def cv_version_edit(version_id: str, request: Request, user: CurrentUser, db: DB):
    version = await _cv_version(db, user, version_id)
    await cv.edit_version(db, user, version, {k: str(v) for k, v in (await request.form()).items()})
    return RedirectResponse(f"/cv/{version_id}?saved=1", status_code=303)


@cv_router.post("/cv/{version_id}/delete")
async def cv_version_delete(version_id: str, user: CurrentUser, db: DB):
    await cv.delete_version(db, await _cv_version(db, user, version_id))
    return RedirectResponse("/cv", status_code=303)


@cv_router.get("/cv/{version_id}/download.{fmt}")
async def cv_version_download(version_id: str, fmt: str, user: CurrentUser, db: DB):
    return _download((await _cv_version(db, user, version_id)).content, fmt)


# ================================================================ career agent
SUGGESTIONS = {  # example task -> the Career part it needs
    "Look at my profile and draft a better LinkedIn headline and About section.": "linkedin",
    "Make a CV tailored to my best saved job.": "cv",
    "What should I improve before applying for jobs?": "agent",
    "I applied to my top saved job; mark it as applied.": "applications",
    "Draft an email to the recruiter for my best saved job.": "outreach",
}


@agent_router.get("/agent", response_class=HTMLResponse)
async def agent_page(request: Request, user: CurrentUser, db: DB):
    open_parts = get_settings().career_parts_open
    return templates.TemplateResponse(
        request,
        "agent/index.html",
        {
            "user": user,
            "tasks": await career_agent.list_tasks(db, user),
            "llm_ready": llm.llm_configured(),
            "suggestions": [s for s, part in SUGGESTIONS.items() if part in open_parts],
            "error": request.session.pop("flash", None),
            "saved_jobs": [
                m for m in await _matches(db, user) if m.status != JobMatchStatus.SUGGESTED
            ][:5],
        },
    )


@agent_router.post("/agent/tasks", dependencies=[Depends(rate_limit(5, 60))])
async def agent_start(
    request: Request,
    background: BackgroundTasks,
    user: CurrentUser,
    db: DB,
    request_text: Annotated[str, Form(alias="request")] = "",
):
    try:
        task = await career_agent.create_task(db, user, request_text)
    except AgentError as exc:
        _flash(request, exc.message)
        return RedirectResponse("/agent", status_code=303)
    background.add_task(career_agent.run_task, task.id)
    return RedirectResponse(f"/agent/tasks/{task.id}", status_code=303)


async def _task(db, user, task_id: str):
    task = await career_agent.get_task(db, user, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@agent_router.get("/agent/tasks/{task_id}", response_class=HTMLResponse)
async def agent_task_page(task_id: str, request: Request, user: CurrentUser, db: DB):
    return templates.TemplateResponse(
        request, "agent/task.html", {"user": user, "t": await _task(db, user, task_id)}
    )


@agent_router.get("/agent/tasks/{task_id}/progress", response_class=HTMLResponse)
async def agent_task_progress(task_id: str, request: Request, user: CurrentUser, db: DB):
    return templates.TemplateResponse(
        request, "agent/_progress.html", {"t": await _task(db, user, task_id)}
    )


@agent_router.get("/api/v1/agent/tasks/{task_id}")
async def api_agent_task(task_id: str, user: CurrentUser, db: DB) -> dict[str, Any]:
    t = await _task(db, user, task_id)
    return {
        "id": t.id,
        "status": t.status,
        "request": t.request,
        "plan": t.plan,
        "result": t.result,
        "error": t.error,
        "approval_ids": t.approval_ids,
        "calls": [
            {
                "seq": c.seq,
                "tool": c.tool,
                "permission": c.permission,
                "ok": c.ok,
                "input": c.input,
                "output": c.output,
                "duration_ms": c.duration_ms,
            }
            for c in t.calls
        ],
    }
