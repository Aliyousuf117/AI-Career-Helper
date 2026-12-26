"""The complete user journey from the requirements (Master Prompt section 25), through HTTP:

register -> career goal -> roadmap -> level check -> projects and certificates -> CV ->
matching jobs -> recruiter message -> approve the send -> track the outcome.

External services are fakes: the job source (FakeProvider) and Gmail (the `gmail` fixture).
Claude is not configured, so every step uses its deterministic, non-AI path.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.integrations import jobs as jobs_int
from app.models import (
    ApprovalRequest,
    ApprovalStatus,
    AuditLog,
    JobMatch,
    JobMatchStatus,
    OutreachMessage,
    UserSkill,
)
from app.models.base import OutreachStatus
from tests.conftest import register
from tests.test_assessment import _answer_all
from tests.test_jobs import FakeProvider, hit
from tests.test_outreach import approve, gmail, new_draft  # noqa: F401  (gmail is a fixture)

pytestmark = pytest.mark.usefixtures("career_on", "coach_on")  # off by default for now

SYNTHETIC_JOBS = [  # fictional listings, never shown as real vacancies
    hit(
        "Junior Python Developer",
        company="Example Labs",
        location="Muscat, Oman",
        description="Python, SQL and Git. Send your CV to hiring@example.com.",
        posted_at=datetime(2026, 11, 1, tzinfo=UTC),
    ),
    hit("Customer Service Advocate", company="Gamma", description="Talk to customers"),
]


async def test_complete_journey(client, seeded, db, gmail, monkeypatch):  # noqa: F811
    # 1. A new user registers (with consent) and defines a career goal.
    assert (await register(client, "e2e@example.com")).status_code == 201
    resp = await client.patch(
        "/api/v1/me/profile",
        json={
            "target_role": "Python developer",
            "status": "job_seeker",
            "location": "Muscat, Oman",
            "weekly_hours": 8,
        },
    )
    assert resp.status_code == 200

    # 2. Completes the level check; verified skills are recorded as evidence.
    result_url = await _answer_all(client, db, correct=True)
    assert "100%" in (await client.get(result_url)).text
    db.expire_all()
    skills = (await db.execute(select(UserSkill))).scalars().all()
    assert skills and all(s.verified for s in skills)

    # 3. Receives a learning roadmap built on the assessed levels.
    resp = await client.post("/roadmap", data={"role_key": "python_developer", "weekly_hours": "8"})
    assert resp.status_code == 303
    roadmap = (await client.get("/api/v1/roadmap")).json()
    assert roadmap["target_role"] == "Python Developer" and len(roadmap["stages"]) == 3
    assert roadmap["gap_report"]["readiness"] > 0  # assessed skills count toward the goal

    # 4. Records a project and a certificate.
    project = {"name": "Expense tracker CLI", "description": "Python + SQLite", "technologies": []}
    assert (await client.post("/api/v1/me/projects", json=project)).status_code == 201
    cert = {"name": "SQL Basics", "issuer": "Example Academy", "issue_date": "2026-03-01"}
    assert (await client.post("/api/v1/me/certificates", json=cert)).status_code == 201

    # 5. Creates a professional CV that includes them.
    page = await client.get("/cv")
    assert "Expense tracker CLI" in page.text and "SQL Basics" in page.text
    pdf = await client.get("/cv/download.pdf")
    assert pdf.content.startswith(b"%PDF")

    # 6. Discovers matching jobs (fake source) and saves the best one.
    monkeypatch.setattr(jobs_int, "get_job_providers", lambda: [FakeProvider("t", SYNTHETIC_JOBS)])
    assert (await client.post("/jobs/search", data={"keywords": "Python"})).status_code == 303
    matches = (await client.get("/api/v1/jobs/matches")).json()
    assert matches[0]["title"] == "Junior Python Developer"
    assert all(m["title"] != "Customer Service Advocate" for m in matches)
    match_id = matches[0]["id"]
    await client.post(f"/jobs/{match_id}/status", data={"status": "saved"})
    tracker = await client.get(f"/applications/{match_id}")
    assert "hiring@example.com" in tracker.text  # contact read from the post itself

    # 7. Reviews a personalised recruiter message grounded in verified records.
    mid = await new_draft(client, match_id, to_email="hiring@example.com")
    draft = await db.get(OutreachMessage, mid)
    assert "Junior Python Developer" in draft.subject + draft.body
    assert not gmail.sent

    # 8. Approves the authorised action; it runs exactly once.
    approval_id = await approve(client, db, mid)
    await client.post(f"/outreach/{mid}/send", data={"approval_id": approval_id})
    await client.post(f"/outreach/{mid}/send", data={"approval_id": approval_id})
    assert len(gmail.sent) == 1
    db.expire_all()
    assert (await db.get(ApprovalRequest, approval_id)).status == ApprovalStatus.EXECUTED
    assert (await db.get(OutreachMessage, mid)).status == OutreachStatus.SENT

    # 9. Tracks the outcome.
    assert (await db.get(JobMatch, match_id)).status == JobMatchStatus.CONTACTED
    await client.post(f"/outreach/{mid}/replied", data={})
    resp = await client.post(
        f"/applications/{match_id}",
        data={"status": "interview", "notes": "Interview on Monday", "contact_email": ""},
    )
    assert resp.status_code == 303
    db.expire_all()
    assert (await db.get(JobMatch, match_id)).status == JobMatchStatus.INTERVIEW
    assert (await db.get(OutreachMessage, mid)).status == OutreachStatus.REPLIED
    actions = set((await db.execute(select(AuditLog.action))).scalars())
    assert {"auth.register", "approval.created", "outreach.send_attempt"} <= actions, actions
