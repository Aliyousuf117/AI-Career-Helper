"""Career agent: a Claude tool-use loop over the registry in `tools.py`.

A task runs in the background and records everything as it goes (plan, each tool call with its
input/output/permission/duration, approvals it created, the final report), so the page can show
progress and a task interrupted by a restart is visible as such. The agent can draft and prepare;
only the user can approve profile changes or anything external.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import timedelta
from typing import Any

import anthropic
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import llm, tools
from app.agents.chatbot import _echo_blocks, _text_of
from app.core.database import SessionLocal
from app.models import AgentTask, AgentToolCall, User
from app.models.base import utcnow
from app.services.audit import log_action

logger = logging.getLogger(__name__)

PROMPT_VERSION = "agent.v2"
MAX_ROUNDS = 6
STALE_AFTER = timedelta(minutes=15)


class AgentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def create_task(db: AsyncSession, user: User, request: str) -> AgentTask:
    request = request.strip()
    if not request:
        raise AgentError("Tell the agent what you'd like it to do.")
    if not llm.llm_configured():
        raise AgentError(
            "The career agent needs ANTHROPIC_API_KEY. You can still use the buttons below.", 503
        )
    running = await db.execute(
        select(AgentTask.id).where(AgentTask.user_id == user.id, AgentTask.status == "running")
    )
    if running.first():
        raise AgentError(
            "The agent is still working on your last request. Wait for it to finish.", 409
        )
    task = AgentTask(user_id=user.id, request=request[:2000], status="running", approval_ids=[])
    db.add(task)
    await log_action(db, "agent.task_started", user_id=user.id, entity_type="agent_task")
    await db.commit()
    return task


async def get_task(db: AsyncSession, user: User, task_id: str) -> AgentTask | None:
    task = (
        await db.execute(
            select(AgentTask).where(AgentTask.id == task_id, AgentTask.user_id == user.id)
        )
    ).scalar_one_or_none()
    if task is not None:
        await db.refresh(task, ["calls"])
        updated = (
            task.updated_at
            if task.updated_at.tzinfo
            else task.updated_at.replace(tzinfo=utcnow().tzinfo)
        )
        if task.status == "running" and utcnow() - updated > STALE_AFTER:
            task.status = "interrupted"
            task.error = "The task stopped before finishing (the server restarted). Start it again."
            await db.commit()
    return task


async def list_tasks(db: AsyncSession, user: User, limit: int = 15) -> list[AgentTask]:
    result = await db.execute(
        select(AgentTask)
        .where(AgentTask.user_id == user.id)
        .order_by(AgentTask.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars())


async def run_task(task_id: str) -> None:
    """Background entry point (own DB session)."""
    async with SessionLocal() as db:
        task = await db.get(AgentTask, task_id)
        if task is None:
            return
        user = await db.get(User, task.user_id)
        if user is None:
            return
        try:
            await _loop(db, user, task)
        except Exception:  # never leave a task "running" forever
            logger.exception("agent task %s crashed", task_id)
            await db.rollback()
            task = await db.get(AgentTask, task_id)
            if task is not None:
                task.status, task.error = (
                    "failed",
                    "Something went wrong inside the agent. Please try again.",
                )
                task.finished_at = utcnow()
                await db.commit()


async def _loop(db: AsyncSession, user: User, task: AgentTask) -> None:
    safe_request = task.request.replace("<", "\\u003c")
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": f"<user_request>\n{safe_request}\n</user_request>"}
    ]
    system = llm.load_prompt(PROMPT_VERSION)
    specs = tools.specs()
    seq = 0
    for round_no in range(1, MAX_ROUNDS + 1):
        task.rounds = round_no
        await db.commit()
        try:
            async with llm.open_stream(
                max_tokens=4000,
                system=system,
                messages=messages,
                tools=specs,
                output_config={"effort": "medium"},
            ) as stream:
                final = await stream.get_final_message()
        except anthropic.APIError as exc:
            await _finish(db, task, "failed", error=llm.friendly_error(exc))
            return
        except llm.LLMError as exc:
            await _finish(db, task, "failed", error=str(exc))
            return
        if final.stop_reason == "refusal":
            await _finish(db, task, "failed", error="The agent can't help with that request.")
            return
        content = _echo_blocks(final.content)
        messages.append({"role": "assistant", "content": content})
        text = _text_of(content)
        uses = [b for b in content if b.get("type") == "tool_use"]
        if text and task.plan is None and uses:
            task.plan = text[:4000]
        if not uses:
            await _finish(
                db,
                task,
                "waiting_approval" if task.approval_ids else "done",
                result=text or "Done.",
            )
            return
        results = []
        for block in uses:
            seq += 1
            started = time.monotonic()
            if final.stop_reason == "max_tokens":
                ok, output, perm = False, {"error": "Input was cut off; not run."}, "none"
            else:
                ok, output, perm = await tools.execute(db, user, block["name"], block.get("input"))
            db.add(
                AgentToolCall(
                    task_id=task.id,
                    seq=seq,
                    tool=block["name"],
                    permission=perm,
                    input=block.get("input"),
                    output=output,
                    ok=ok,
                    error=output.get("error") if not ok else None,
                    duration_ms=int(1000 * (time.monotonic() - started)),
                )
            )
            if ok and output.get("approval_id"):
                task.approval_ids = [*task.approval_ids, output["approval_id"]]
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": json.dumps(output, ensure_ascii=False, default=str),
                    "is_error": not ok,
                }
            )
            await db.commit()  # progress is visible while the task runs
        messages.append({"role": "user", "content": results})
    await _finish(
        db,
        task,
        "waiting_approval" if task.approval_ids else "done",
        result=(
            f"Stopped after {MAX_ROUNDS} steps. Here is what was done so far; "
            "ask again to continue."
        ),
    )


async def _finish(
    db: AsyncSession,
    task: AgentTask,
    status: str,
    *,
    result: str | None = None,
    error: str | None = None,
) -> None:
    task.status, task.result, task.error, task.finished_at = status, result, error, utcnow()
    await log_action(
        db,
        "agent.task_finished",
        user_id=task.user_id,
        entity_type="agent_task",
        entity_id=task.id,
        details={"status": status, "rounds": task.rounds},
    )
    await db.commit()
