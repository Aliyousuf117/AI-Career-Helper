"""Learning-chatbot conversation history."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDMixin, utcnow


class ChatMessage(Base, UUIDMixin):
    """One API-level message of the coach conversation.

    `content` holds the exact blocks sent to / received from Claude (text, thinking,
    tool_use, tool_result) so the history can be replayed unchanged; history is
    append-only. `text` is what the UI shows; rows with `visible=False` (tool results,
    profile snapshots) are hidden from the chat window.
    """

    __tablename__ = "chat_messages"
    __table_args__ = (UniqueConstraint("user_id", "seq", name="uq_chat_user_seq"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[Any] = mapped_column(JSON, nullable=False)
    text: Mapped[str | None] = mapped_column(Text)
    visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
