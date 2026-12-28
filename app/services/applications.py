"""Application tracker: the user's saved jobs with status, notes, contact, CV and follow-up date,
linked to the outreach messages written for them. Built on JobMatch (Phase 7)."""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import JobMatch, JobMatchStatus, OutreachMessage, User
from app.models.base import OutreachStatus
from app.services import cv, job_matching, outreach
from app.services.audit import log_action

PIPELINE = [
    JobMatchStatus.SAVED,
    JobMatchStatus.CONTACTED,
    JobMatchStatus.APPLIED,
    JobMatchStatus.INTERVIEW,
    JobMatchStatus.OFFER,
    JobMatchStatus.REJECTED,
    JobMatchStatus.WITHDRAWN,
]
LABELS = {
    "saved": "Saved",
    "contacted": "Recruiter contacted",
    "applied": "Applied",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
    "withdrawn": "Withdrawn",
}
CLOSED = {JobMatchStatus.OFFER, JobMatchStatus.REJECTED, JobMatchStatus.WITHDRAWN}


class TrackerError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def detect_contact(match: JobMatch) -> bool:
    """Fill the contact from the job post itself (its apply email or an address in its text)."""
    if match.contact_email:
        return False
    email = match.job.apply_email or outreach.find_contact_email(match.job.description)
    if not email:
        return False
    match.contact_email, match.contact_source = email, "job_post"
    match.job.apply_email = match.job.apply_email or email
    return True


async def tracked(db: AsyncSession, user: User) -> list[JobMatch]:
    result = await db.execute(
        select(JobMatch)
        .options(selectinload(JobMatch.job))
        .where(JobMatch.user_id == user.id, JobMatch.status.in_(PIPELINE))
        .order_by(JobMatch.updated_at.desc())
    )
    matches = list(result.scalars())
    if any([detect_contact(m) for m in matches]):
        await db.commit()
    return matches


async def message_summary(db: AsyncSession, user: User) -> dict[str, dict[str, Any]]:
    """Per job match: number of messages, latest status, and whether one awaits approval."""
    result = await db.execute(
        select(OutreachMessage)
        .where(
            OutreachMessage.user_id == user.id,
            OutreachMessage.job_match_id.is_not(None),
            OutreachMessage.status != OutreachStatus.DISCARDED,
        )
        .order_by(OutreachMessage.created_at)
    )
    out: dict[str, dict[str, Any]] = {}
    for m in result.scalars():
        row = out.setdefault(m.job_match_id or "", {"count": 0, "last": None, "awaiting": False})
        row["count"] += 1
        row["last"] = m
        row["awaiting"] = row["awaiting"] or bool(
            m.approval_id and m.status == OutreachStatus.DRAFTED
        )
    return out


def counts(matches: list[JobMatch]) -> dict[str, int]:
    c = Counter(m.status.value for m in matches)
    return {s.value: c.get(s.value, 0) for s in PIPELINE}


def due_follow_ups(matches: list[JobMatch], today: date | None = None) -> list[JobMatch]:
    today = today or date.today()
    return [
        m for m in matches if m.follow_up_at and m.follow_up_at <= today and m.status not in CLOSED
    ]


async def update(db: AsyncSession, user: User, match: JobMatch, form: dict[str, Any]) -> None:
    status_raw = str(form.get("status") or match.status.value)
    try:
        status = JobMatchStatus(status_raw)
    except ValueError as exc:
        raise TrackerError("Unknown status.") from exc
    if status not in PIPELINE:
        raise TrackerError("Unknown status.")

    notes = str(form.get("notes", "")).strip()
    if len(notes) > 5000:
        raise TrackerError("Notes can be up to 5,000 characters.")
    follow_raw = str(form.get("follow_up_at", "")).strip()
    try:
        follow_up = date.fromisoformat(follow_raw) if follow_raw else None
    except ValueError as exc:
        raise TrackerError("The follow-up date isn't valid.") from exc

    # Left as it is when the form has no CV choice (that part of the site may be closed).
    cv_version_id = str(form.get("cv_version_id", match.cv_version_id) or "") or None
    if cv_version_id and await cv.get_version(db, user, cv_version_id) is None:
        raise TrackerError("That CV version doesn't exist.")

    email_raw = str(form.get("contact_email", "")).strip()
    email = None
    if email_raw:
        try:
            email = outreach.normalize_email(email_raw)
        except outreach.OutreachError as exc:
            raise TrackerError(exc.message) from exc
    if email != match.contact_email:
        from_post = email is not None and email in outreach.emails_in_post(match.job)
        if email and not from_post and not form.get("contact_confirm"):
            raise TrackerError(
                "Tick the box to confirm you found this address in the job post or on the "
                "company's own site, and that it's for hiring."
            )
        match.contact_email = email
        match.contact_source = None if email is None else ("job_post" if from_post else "user")
    match.contact_name = str(form.get("contact_name", "")).strip()[:255] or None
    match.notes = notes or None
    match.follow_up_at = follow_up
    match.cv_version_id = cv_version_id
    if status != match.status:
        await job_matching.set_status(db, user, match, status)  # logs and commits
    await log_action(
        db, "applications.updated", user_id=user.id, entity_type="job_match", entity_id=match.id
    )
    await db.commit()
