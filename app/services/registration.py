"""Workshop auto-registration: preview -> the user edits and confirms -> one submission.

The approval covers the exact values and the exact form (fingerprint). If the page's form has
changed by the time we submit, nothing is sent and the user gets a fresh preview.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations import registration as reg_int
from app.integrations.registration import FormSnapshot, RegistrationError
from app.models import (
    ApprovalStatus,
    Registration,
    RegistrationStatus,
    Resource,
    User,
)
from app.models.base import utcnow
from app.services import approvals, profile_service
from app.services.audit import log_action


class RegistrationFlowError(Exception):
    def __init__(
        self, message: str, status_code: int = 400, problems: list[str] | None = None
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.problems = problems or []


# Tests replace this with a fake driver.
driver_factory = reg_int.get_driver


async def get(db: AsyncSession, user: User, registration_id: str) -> Registration | None:
    result = await db.execute(
        select(Registration).where(
            Registration.id == registration_id, Registration.user_id == user.id
        )
    )
    return result.scalar_one_or_none()


async def latest_for(db: AsyncSession, user: User, resource_id: str) -> Registration | None:
    result = await db.execute(
        select(Registration)
        .where(Registration.user_id == user.id, Registration.resource_id == resource_id)
        .order_by(Registration.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def prepare(db: AsyncSession, user: User, resource: Resource) -> Registration:
    """Open the workshop page, read its form and build the preview. Nothing is typed or sent."""
    if resource.kind not in ("workshop", "event"):
        raise RegistrationFlowError("Only workshops and events can be registered for.")
    driver = driver_factory()
    if driver is None:
        raise RegistrationFlowError(
            "Automatic registration isn't available on this server (Playwright isn't installed "
            "or it's switched off). Open the event page to register yourself.",
            503,
        )
    try:
        snapshot = await driver.inspect(resource.url)
    except RegistrationError as exc:
        raise RegistrationFlowError(exc.message, 502) from exc

    # Earlier previews for this workshop are replaced.
    old = await db.execute(
        select(Registration).where(
            Registration.user_id == user.id,
            Registration.resource_id == resource.id,
            Registration.status == RegistrationStatus.PREVIEW,
        )
    )
    for prev in old.scalars():
        prev.status = RegistrationStatus.CANCELLED
        if prev.approval_id:
            approval = await approvals.get(db, user, prev.approval_id)
            if approval is not None and approval.status == ApprovalStatus.PENDING:
                await approvals.reject(db, user, approval.id, reason="replaced by a newer preview")

    profile = await profile_service.get_or_create_profile(db, user)
    rows = reg_int.plan_values(snapshot, reg_int.person_from(user, profile))
    reg = Registration(
        user_id=user.id,
        resource_id=resource.id,
        status=RegistrationStatus.PREVIEW,
        preview={"snapshot": snapshot.to_dict(), "rows": rows},
    )
    db.add(reg)
    await db.flush()
    if not snapshot.blockers:
        approval = await approvals.create(
            db,
            user,
            approvals.REGISTRATION,
            title=f"Register for “{resource.title[:120]}”",
            preview=f"Form on {snapshot.page_url}\nYour details go to: {snapshot.action_host}",
            payload={"registration_id": reg.id, "fingerprint": snapshot.fingerprint},
        )
        reg.approval_id = approval.id
    await log_action(
        db,
        "registration.previewed",
        user_id=user.id,
        entity_type="registration",
        entity_id=reg.id,
        details={"blocked": bool(snapshot.blockers), "fields": len(snapshot.fields)},
    )
    await db.commit()
    return reg


def snapshot_of(reg: Registration) -> FormSnapshot:
    return FormSnapshot.from_dict((reg.preview or {})["snapshot"])


async def confirm(
    db: AsyncSession, user: User, reg: Registration, form: dict[str, Any], ticks: set[str]
) -> Registration:
    """The user's explicit confirmation of the exact values; then one submission attempt."""
    if reg.status != RegistrationStatus.PREVIEW or not reg.approval_id:
        raise RegistrationFlowError("This registration can't be submitted (already handled).", 409)
    snapshot = snapshot_of(reg)
    values: dict[str, str] = {}
    for f in snapshot.fields:
        if f.type == "checkbox":
            values[f.key] = "on" if f.key in ticks else ""
        else:
            values[f.key] = str(form.get(f.key, "")).strip()
    problems = reg_int.check_values(snapshot, values, ticks)
    if problems:
        raise RegistrationFlowError("Please fix the highlighted fields.", 422, problems)

    driver = driver_factory()
    if driver is None:
        raise RegistrationFlowError("Automatic registration isn't available right now.", 503)
    approval = await approvals.get(db, user, reg.approval_id)
    if approval is None:
        raise RegistrationFlowError("Approval request not found.", 404)
    approval.payload = {**approval.payload, "values": values}  # what exactly was approved
    try:
        approval = await approvals.claim(db, user, approval.id)
    except approvals.ApprovalError as exc:
        raise RegistrationFlowError(exc.message, exc.status_code) from exc
    reg.status = RegistrationStatus.CONFIRMED
    await db.commit()

    resource = await db.get(Resource, reg.resource_id)
    url = resource.url if resource else snapshot.page_url
    try:
        result = await driver.submit(url, snapshot.fingerprint, values)
    except RegistrationError as exc:
        reg.status, reg.error = RegistrationStatus.FAILED, exc.message
        await log_action(
            db, "registration.failed", user_id=user.id, entity_type="registration", entity_id=reg.id
        )
        await approvals.finish(db, approval, ok=False, error=exc.message)
        return reg
    reg.result = {
        "confirmed": result.confirmed,
        "final_url": result.final_url,
        "message": result.message,
    }
    if result.ok:
        reg.status, reg.submitted_at, reg.error = RegistrationStatus.SUBMITTED, utcnow(), None
    else:
        reg.status, reg.error = RegistrationStatus.FAILED, result.message
    await log_action(
        db,
        "registration.submitted" if result.ok else "registration.failed",
        user_id=user.id,
        entity_type="registration",
        entity_id=reg.id,
        details={"confirmed": result.confirmed},
    )
    await approvals.finish(db, approval, ok=result.ok, result=reg.result, error=reg.error)
    return reg


async def cancel(db: AsyncSession, user: User, reg: Registration) -> None:
    if reg.status != RegistrationStatus.PREVIEW:
        raise RegistrationFlowError("Only a preview can be cancelled.", 409)
    reg.status = RegistrationStatus.CANCELLED
    if reg.approval_id:
        approval = await approvals.get(db, user, reg.approval_id)
        if approval is not None and approval.status == ApprovalStatus.PENDING:
            await approvals.reject(db, user, approval.id)
    await db.commit()
