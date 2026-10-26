"""Learning-coach chat: page, SSE message stream, progress partial, reset."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from app.agents import chatbot, llm
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import templates
from app.services import onboarding, profile_service

router = APIRouter(tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message is empty")
        return v


async def _progress(db, user) -> dict:
    profile = await profile_service.get_or_create_profile(db, user)
    return await onboarding.compute_progress(db, user, profile)


@router.get("/chat", response_class=HTMLResponse)
async def chat_page(request: Request, user: CurrentUser, db: DB):
    history = await chatbot.load_history(db, user.id)
    return templates.TemplateResponse(
        request,
        "chat/index.html",
        {
            "user": user,
            "messages": chatbot.display_messages(history),
            "progress": await _progress(db, user),
            "llm_ready": llm.llm_configured(),
        },
    )


@router.get("/chat/progress", response_class=HTMLResponse)
async def chat_progress(request: Request, user: CurrentUser, db: DB):
    return templates.TemplateResponse(
        request, "chat/_progress.html", {"user": user, "progress": await _progress(db, user)}
    )


@router.post("/chat/reset")
async def chat_reset(user: CurrentUser, db: DB):
    await chatbot.clear_history(db, user.id)
    return Response(status_code=204, headers={"HX-Redirect": "/chat"})


@router.post(
    "/api/v1/chat/messages",
    dependencies=[Depends(rate_limit(20, 60))],
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def post_message(data: ChatIn, user: CurrentUser) -> StreamingResponse:
    """Send a message to the coach; the reply streams back as Server-Sent Events.

    Each event is `data: {"type": "text"|"tool"|"done"|"error", ...}`.
    """
    if not llm.llm_configured():
        raise HTTPException(
            status_code=503,
            detail="The AI coach needs ANTHROPIC_API_KEY in the .env file. "
            "You can still edit your profile, upload a CV and take the level check.",
        )

    async def events() -> AsyncIterator[str]:
        async for event in chatbot.run_turn(user.id, data.message):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
