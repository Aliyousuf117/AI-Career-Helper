"""Career agent records: profile drafts (with history), CV versions, agent tasks and tool calls."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class ProfileVersion(Base, UUIDMixin, TimestampMixin):
    """A proposed profile rewrite (headline, about, bullets...) and what it replaced.

    status: draft -> applied (after the user approved it) | discarded; applied -> restored.
    `before` keeps the in-app values that were overwritten, so applying can be undone.
    """

    __tablename__ = "profile_versions"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    target_role: Mapped[str | None] = mapped_column(String(120))
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(20), default="template")  # ai | template
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    approval_id: Mapped[str | None] = mapped_column(
        ForeignKey("approval_requests.id", ondelete="SET NULL")
    )
    notes: Mapped[list[str] | None] = mapped_column(JSON)  # e.g. AI text replaced for grounding
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CVVersion(Base, UUIDMixin, TimestampMixin):
    """A saved CV (frozen snapshot the user can edit). The live base CV is built on the fly."""

    __tablename__ = "cv_versions"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), default="base")  # base | tailored
    job_match_id: Mapped[str | None] = mapped_column(
        ForeignKey("job_matches.id", ondelete="SET NULL")
    )
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Hash of the records it was built from (shows when a saved CV is out of date).
    signature: Mapped[str | None] = mapped_column(String(64))
    edited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AgentTask(Base, UUIDMixin, TimestampMixin):
    """One request to the career agent and everything it did."""

    __tablename__ = "agent_tasks"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    request: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="running", nullable=False)
    plan: Mapped[str | None] = mapped_column(Text)  # what the agent said it would do
    result: Mapped[str | None] = mapped_column(Text)  # final report to the user
    error: Mapped[str | None] = mapped_column(Text)
    rounds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    approval_ids: Mapped[list[str]] = mapped_column(JSON, default=list)  # waiting for the user
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    calls: Mapped[list[AgentToolCall]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="AgentToolCall.seq"
    )


class AgentToolCall(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "agent_tool_calls"

    task_id: Mapped[str] = mapped_column(
        ForeignKey("agent_tasks.id", ondelete="CASCADE"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    tool: Mapped[str] = mapped_column(String(60), nullable=False)
    permission: Mapped[str] = mapped_column(String(20), nullable=False)
    input: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ok: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    task: Mapped[AgentTask] = relationship(back_populates="calls")
