"""Phase 6 pages: take a stage check, run code examples, submit, see feedback."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import templates
from app.services import resources as resources_service
from app.services import stage_check
from app.services.stage_check import CheckError

router = APIRouter(tags=["stage-checks"])


def _err(exc: CheckError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


async def _stage(db, user, stage_id: str):
    stage = await resources_service.get_stage(db, user, stage_id)
    if stage is None:
        raise HTTPException(status_code=404, detail="Stage not found")
    return stage


async def _attempt(db, user, attempt_id: str):
    attempt = await stage_check.get_attempt(db, user, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Check not found")
    return attempt


def _answers(form) -> dict[str, str]:
    return {k: str(v) for k, v in form.items() if k.startswith("q") and k[1:].isdigit()}


@router.get("/roadmap/stages/{stage_id}/check", response_class=HTMLResponse)
async def check_intro(stage_id: str, request: Request, user: CurrentUser, db: DB):
    stage = await _stage(db, user, stage_id)
    active = await stage_check.active_attempt(db, user, stage)
    if active is not None:
        return RedirectResponse(f"/checks/{active.id}", status_code=303)
    return templates.TemplateResponse(
        request,
        "check/intro.html",
        {
            "user": user,
            "stage": stage,
            "targets": stage_check.tested_targets(stage),
            "last": await stage_check.last_result(db, user, stage.id),
            "left": max(
                0, stage_check.ATTEMPTS_PER_DAY - await stage_check.attempts_today(db, user, stage)
            ),
            "pass_score": stage_check.PASS_SCORE,
            "skill_min": stage_check.SKILL_MIN,
            "error": request.session.pop("flash", None),
        },
    )


@router.post("/roadmap/stages/{stage_id}/check", dependencies=[Depends(rate_limit(5, 60))])
async def check_start(stage_id: str, request: Request, user: CurrentUser, db: DB):
    stage = await _stage(db, user, stage_id)
    try:
        attempt = await stage_check.start(db, user, stage)
    except CheckError as exc:
        request.session["flash"] = exc.message
        return RedirectResponse(f"/roadmap/stages/{stage_id}/check", status_code=303)
    return RedirectResponse(f"/checks/{attempt.id}", status_code=303)


@router.get("/checks/{attempt_id}", response_class=HTMLResponse)
async def check_take(attempt_id: str, request: Request, user: CurrentUser, db: DB):
    attempt = await _attempt(db, user, attempt_id)
    if attempt.completed_at:
        return RedirectResponse(f"/checks/{attempt.id}/result", status_code=303)
    return templates.TemplateResponse(
        request,
        "check/take.html",
        {
            "user": user,
            "attempt": attempt,
            "questions": [stage_check.public(q) for q in attempt.quiz.questions],
            "answers": attempt.answers or {},
            "untested": (attempt.feedback or {}).get("untested", []),
            "saved": request.query_params.get("saved"),
        },
    )


@router.post(
    "/checks/{attempt_id}/run/{qid}",
    response_class=HTMLResponse,
    dependencies=[Depends(rate_limit(20, 60))],
)
async def check_run(attempt_id: str, qid: str, request: Request, user: CurrentUser, db: DB):
    attempt = await _attempt(db, user, attempt_id)
    form = await request.form()
    try:
        result = await stage_check.run_examples(db, user, attempt, qid, str(form.get(qid, "")))
    except CheckError as exc:
        raise _err(exc) from exc
    return templates.TemplateResponse(request, "check/_run.html", {"qid": qid, "run": result})


@router.post("/checks/{attempt_id}/save")
async def check_save(attempt_id: str, request: Request, user: CurrentUser, db: DB):
    attempt = await _attempt(db, user, attempt_id)
    if attempt.completed_at:
        return RedirectResponse(f"/checks/{attempt.id}/result", status_code=303)
    await stage_check.save_drafts(db, attempt, _answers(await request.form()))
    return RedirectResponse(f"/checks/{attempt.id}?saved=1", status_code=303)


@router.post("/checks/{attempt_id}/submit", dependencies=[Depends(rate_limit(5, 60))])
async def check_submit(attempt_id: str, request: Request, user: CurrentUser, db: DB):
    attempt = await _attempt(db, user, attempt_id)
    try:
        await stage_check.submit(db, user, attempt, _answers(await request.form()))
    except CheckError as exc:
        raise _err(exc) from exc
    return RedirectResponse(f"/checks/{attempt.id}/result", status_code=303)


@router.get("/checks/{attempt_id}/result", response_class=HTMLResponse)
async def check_result(attempt_id: str, request: Request, user: CurrentUser, db: DB):
    attempt = await _attempt(db, user, attempt_id)
    if not attempt.completed_at:
        return RedirectResponse(f"/checks/{attempt.id}", status_code=303)
    questions = {q["id"]: q for q in attempt.quiz.questions}
    stage = await resources_service.get_stage(db, user, attempt.quiz.stage_id or "")
    return templates.TemplateResponse(
        request,
        "check/result.html",
        {
            "user": user,
            "attempt": attempt,
            "questions": questions,
            "results": attempt.per_question,
            "fb": attempt.feedback or {},
            "stage": stage,
            "pass_score": stage_check.PASS_SCORE,
        },
    )


@router.get("/api/v1/checks/{attempt_id}")
async def api_check(attempt_id: str, user: CurrentUser, db: DB) -> dict[str, Any]:
    attempt = await _attempt(db, user, attempt_id)
    out: dict[str, Any] = {
        "id": attempt.id,
        "title": attempt.quiz.title,
        "completed": attempt.completed_at is not None,
    }
    if attempt.completed_at:
        out.update(
            score=attempt.score,
            passed=attempt.passed,
            skills=(attempt.feedback or {}).get("skills"),
        )
    else:
        out["questions"] = [stage_check.public(q) for q in attempt.quiz.questions]
    return out
