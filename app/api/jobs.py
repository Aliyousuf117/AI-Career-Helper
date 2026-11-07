"""Phase 7 pages: job matches from legal providers, with reasons, gaps and LinkedIn search links."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import is_htmx, templates
from app.integrations import jobs as jobs_int
from app.models import JobMatchStatus
from app.services import job_matching, profile_service
from app.services.job_matching import JobsError

router = APIRouter(tags=["jobs"])

# Statuses the user can move a saved job through (the full tracker comes in Phase 9).
TRACK_STATUSES = [
    s for s in JobMatchStatus if s not in (JobMatchStatus.SUGGESTED, JobMatchStatus.DISMISSED)
]


def _attributions() -> dict[str, jobs_int.Attribution]:
    return {p.name: p.attribution for p in jobs_int.get_job_providers()} | {
        "arbeitnow": jobs_int.ArbeitnowProvider.attribution,
        "remotive": jobs_int.RemotiveProvider.attribution,
        "jsearch": jobs_int.JSearchProvider.attribution,
    }


@router.get("/jobs", response_class=HTMLResponse)
async def jobs_page(request: Request, user: CurrentUser, db: DB):
    profile = await profile_service.get_or_create_profile(db, user)
    ready = await job_matching.readiness(db, user)
    matches = await job_matching.list_matches(db, user)
    role = ready["role"]
    return templates.TemplateResponse(
        request,
        "jobs/index.html",
        {
            "user": user,
            "profile": profile,
            "ready": ready,
            "threshold": job_matching.READY_THRESHOLD,
            "providers": jobs_int.get_job_providers(),
            "attributions": _attributions(),
            "suggested": [m for m in matches if m.status == JobMatchStatus.SUGGESTED],
            "tracked": [m for m in matches if m.status != JobMatchStatus.SUGGESTED],
            "summary": request.session.pop("jobs_summary", None),
            "error": request.session.pop("flash", None),
            "linkedin_role": job_matching.linkedin_search_url(role.name, profile.location)
            if role
            else None,
            "statuses": TRACK_STATUSES,
        },
    )


@router.post("/jobs/search", dependencies=[Depends(rate_limit(5, 60))])
async def jobs_search(
    request: Request,
    user: CurrentUser,
    db: DB,
    keywords: Annotated[str, Form()] = "",
    location: Annotated[str, Form()] = "",
    remote_only: Annotated[bool, Form()] = False,
):
    try:
        summary = await job_matching.search(
            db, user, keywords=keywords, location=location, remote_only=remote_only
        )
    except JobsError as exc:
        request.session["flash"] = exc.message
    else:
        request.session["jobs_summary"] = summary
    return RedirectResponse("/jobs", status_code=303)


@router.post("/jobs/{match_id}/status", response_class=HTMLResponse)
async def jobs_status(match_id: str, request: Request, user: CurrentUser, db: DB):
    match = await job_matching.get_match(db, user, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Job match not found")
    form = await request.form()
    try:
        status = JobMatchStatus(str(form.get("status")))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Unknown status") from exc
    await job_matching.set_status(db, user, match, status)
    if not is_htmx(request):
        return RedirectResponse("/jobs", status_code=303)
    if status == JobMatchStatus.DISMISSED:
        return Response(status_code=200)  # HTMX removes the card
    return templates.TemplateResponse(
        request,
        "jobs/_card.html",
        {
            "m": match,
            "attributions": _attributions(),
            "statuses": TRACK_STATUSES,
        },
    )


# ---------- JSON API ----------
def _out(m) -> dict[str, Any]:
    return {
        "id": m.id,
        "score": m.score,
        "status": m.status.value,
        "title": m.job.title,
        "company": m.job.company,
        "location": m.job.location,
        "remote": m.job.is_remote,
        "url": m.job.url,
        "source": m.job.provider,
        "matched_skills": m.matched_skills,
        "missing_skills": m.missing_skills,
        "explanation": m.explanation,
        "linkedin_search_url": m.linkedin_search_url,
    }


@router.get("/api/v1/jobs/matches")
async def api_matches(user: CurrentUser, db: DB):
    return [_out(m) for m in await job_matching.list_matches(db, user)]


@router.post("/api/v1/jobs/search", dependencies=[Depends(rate_limit(5, 60))])
async def api_search(user: CurrentUser, db: DB, data: dict[str, Any] | None = None):
    data = data or {}
    try:
        summary = await job_matching.search(
            db,
            user,
            keywords=str(data.get("keywords") or ""),
            location=str(data.get("location") or ""),
            remote_only=bool(data.get("remote_only")),
        )
    except JobsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return summary
