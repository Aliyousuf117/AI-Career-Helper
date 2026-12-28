"""Approval Queue: every action that changes something outside the app waits here for the user.

Life cycle: pending -> approved (claimed, running) -> executed | failed; or pending -> rejected.
- The payload is fixed when the request is created. Changing anything means a new request.
- `claim` moves pending -> approved in one UPDATE, so a double click or a second tab can't run
  the same action twice. Failed calendar requests can be claimed again to retry (event ids are
  idempotent, so nothing already created is duplicated).
- Requests expire: calendar after 3 days, registrations after 24 hours (forms change).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import ApprovalRequest, ApprovalStatus, User
from app.models.base import utcnow
from app.services.audit import log_action

CALENDAR = "calendar.create_events"
REGISTRATION = "registration.submit"
# Prepared in a part of the Career section, so they can't be seen or approved while it is closed.
CAREER_ACTIONS = {"profile.apply": "linkedin", "gmail.send": "outreach"}
EXPIRY = {CALENDAR: timedelta(days=3), REGISTRATION: timedelta(hours=24)}


class ApprovalError(Exception):
    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def is_expired(approval: ApprovalRequest) -> bool:
    limit = EXPIRY.get(approval.action_type, timedelta(days=3))
    created = approval.created_at
    if created.tzinfo is None:  # SQLite returns naive datetimes
        created = created.replace(tzinfo=utcnow().tzinfo)
    return utcnow() - created > limit


def _visible(user: User) -> ColumnElement[bool]:
    mine = ApprovalRequest.user_id == user.id
    is_open = get_settings().career_parts_open
    closed = [action for action, part in CAREER_ACTIONS.items() if part not in is_open]
    return and_(mine, ApprovalRequest.action_type.not_in(closed)) if closed else mine


async def create(
    db: AsyncSession,
    user: User,
    action_type: str,
    title: str,
    preview: str,
    payload: dict[str, Any],
) -> ApprovalRequest:
    approval = ApprovalRequest(
        user_id=user.id,
        action_type=action_type,
        title=title[:300],
        preview=preview,
        payload=payload,
    )
    db.add(approval)
    await db.flush()
    await log_action(
        db,
        "approval.created",
        user_id=user.id,
        entity_type="approval",
        entity_id=approval.id,
        details={"action": action_type},
    )
    return approval


async def get(db: AsyncSession, user: User, approval_id: str) -> ApprovalRequest | None:
    result = await db.execute(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id, _visible(user))
    )
    return result.scalar_one_or_none()


async def list_for_user(db: AsyncSession, user: User, limit: int = 30) -> list[ApprovalRequest]:
    pending_first = case((ApprovalRequest.status == ApprovalStatus.PENDING, 0), else_=1)
    result = await db.execute(
        select(ApprovalRequest)
        .where(_visible(user))
        .order_by(pending_first, ApprovalRequest.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars())


async def pending_count(db: AsyncSession, user: User) -> int:
    result = await db.execute(
        select(ApprovalRequest.id).where(
            _visible(user), ApprovalRequest.status == ApprovalStatus.PENDING
        )
    )
    return len(result.all())


async def claim(
    db: AsyncSession, user: User, approval_id: str, *, allow_retry: bool = False
) -> ApprovalRequest:
    """The user's explicit approval. Atomic: only one caller can move it on."""
    approval = await get(db, user, approval_id)
    if approval is None:
        raise ApprovalError("Approval request not found.", 404)
    if approval.status == ApprovalStatus.PENDING and is_expired(approval):
        approval.status = ApprovalStatus.REJECTED
        approval.result = {"expired": True}
        await db.commit()
        raise ApprovalError("This request has expired. Please prepare it again.", 410)
    allowed = [ApprovalStatus.PENDING] + ([ApprovalStatus.FAILED] if allow_retry else [])
    result = await db.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.user_id == user.id,
            ApprovalRequest.status.in_(allowed),
        )
        .values(status=ApprovalStatus.APPROVED, decided_at=utcnow(), error=None)
    )
    if getattr(result, "rowcount", 0) != 1:
        raise ApprovalError("This request was already handled.")
    await log_action(
        db,
        "approval.approved",
        user_id=user.id,
        entity_type="approval",
        entity_id=approval_id,
        details={"action": approval.action_type},
    )
    await db.commit()
    await db.refresh(approval)
    return approval


async def finish(
    db: AsyncSession,
    approval: ApprovalRequest,
    *,
    ok: bool,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    approval.status = ApprovalStatus.EXECUTED if ok else ApprovalStatus.FAILED
    approval.executed_at = utcnow() if ok else None
    approval.result = result
    approval.error = error
    await log_action(
        db,
        "approval.executed" if ok else "approval.failed",
        user_id=approval.user_id,
        entity_type="approval",
        entity_id=approval.id,
        details={"action": approval.action_type},
    )
    await db.commit()


async def reject(
    db: AsyncSession, user: User, approval_id: str, reason: str = "user"
) -> ApprovalRequest:
    approval = await get(db, user, approval_id)
    if approval is None:
        raise ApprovalError("Approval request not found.", 404)
    if approval.status != ApprovalStatus.PENDING:
        raise ApprovalError("Only waiting requests can be declined.")
    approval.status = ApprovalStatus.REJECTED
    approval.decided_at = utcnow()
    approval.result = {"reason": reason}
    await log_action(
        db,
        "approval.rejected",
        user_id=user.id,
        entity_type="approval",
        entity_id=approval.id,
        details={"action": approval.action_type, "reason": reason},
    )
    await db.flush()
    return approval
