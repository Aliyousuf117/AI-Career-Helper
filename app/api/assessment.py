"""Adaptive level check: start page, one-question-at-a-time flow, results."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.agents import llm
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import is_htmx, templates
from app.services import assessment, profile_service, taxonomy_service

router = APIRouter(tags=["assessment"])


def _question_ctx(attempt) -> dict:
    q = assessment.current_question(attempt)
    return {
        "attempt": attempt,
        "question": assessment.public_question(q) if q else None,
        "number": len(attempt.per_question) + 1,
        "total": assessment.total_questions(attempt.quiz),
    }


@router.get("/assessment", response_class=HTMLResponse)
async def assessment_page(request: Request, user: CurrentUser, db: DB):
    profile = await profile_service.get_or_create_profile(db, user)
    role, keys = await assessment.choose_skills(db, user, profile)
    names = {s.key: s.name for s in await taxonomy_service.all_skills(db)}
    if not llm.llm_configured():
        keys = [k for k in keys if k in assessment.bank_skills()]
    preview = [names.get(k, k) for k in keys[: assessment.MAX_SKILLS]]
    attempt = await assessment.active_attempt(db, user)
    return templates.TemplateResponse(
        request,
        "assessment/index.html",
        {
            "user": user,
            "profile": profile,
            "role": role,
            "preview_skills": preview,
            "active": attempt,
            "latest": await assessment.latest_result(db, user),
            "llm_ready": llm.llm_configured(),
            **(_question_ctx(attempt) if attempt else {}),
        },
    )


@router.post(
    "/assessment/start", response_class=HTMLResponse, dependencies=[Depends(rate_limit(5, 60))]
)
async def start_assessment(request: Request, user: CurrentUser, db: DB):
    started = await assessment.start(db, user)
    attempt = await assessment.get_attempt(db, user, started.id)
    if attempt is None:
        raise HTTPException(status_code=500, detail="Could not start the level check")
    if is_htmx(request):
        return templates.TemplateResponse(
            request, "assessment/_question.html", {"user": user, **_question_ctx(attempt)}
        )
    return RedirectResponse("/assessment", status_code=303)


@router.post("/assessment/{attempt_id}/answer", response_class=HTMLResponse)
async def answer_question(
    attempt_id: str,
    request: Request,
    user: CurrentUser,
    db: DB,
    qid: str = Form(...),
    choice: int = Form(...),
):
    attempt = await assessment.get_attempt(db, user, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Level check not found")
    if attempt.completed_at is None:
        attempt = await assessment.answer(db, user, attempt, qid, choice)
    if attempt.completed_at is not None:
        url = f"/assessment/{attempt.id}/result"
        if is_htmx(request):
            return Response(status_code=204, headers={"HX-Redirect": url})
        return RedirectResponse(url, status_code=303)
    if is_htmx(request):
        return templates.TemplateResponse(
            request, "assessment/_question.html", {"user": user, **_question_ctx(attempt)}
        )
    return RedirectResponse("/assessment", status_code=303)


@router.get("/assessment/{attempt_id}/result", response_class=HTMLResponse)
async def assessment_result(attempt_id: str, request: Request, user: CurrentUser, db: DB):
    attempt = await assessment.get_attempt(db, user, attempt_id)
    if attempt is None or attempt.completed_at is None:
        raise HTTPException(status_code=404, detail="Result not found")
    by_id = {q["id"]: q for q in attempt.quiz.questions}
    review = [{**by_id[s["qid"]], **s} for s in attempt.per_question if s["qid"] in by_id]
    return templates.TemplateResponse(
        request,
        "assessment/result.html",
        {"user": user, "attempt": attempt, "feedback": attempt.feedback or {}, "review": review},
    )
