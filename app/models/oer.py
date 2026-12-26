"""Open educational resources: a shared, curated library (not per user), loaded from
data/oer_catalog.json. Each resource maps to one or more skills: the taxonomy's or the
library's own."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, OERFormat, SkillLevel, TimestampMixin, UUIDMixin


class OERResource(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "oer_resources"

    key: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    provider: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    level: Mapped[SkillLevel] = mapped_column(
        Enum(SkillLevel, native_enum=False, length=20), nullable=False, index=True
    )
    format: Mapped[OERFormat] = mapped_column(
        Enum(OERFormat, native_enum=False, length=20), nullable=False, index=True
    )
    media: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(30), nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    cost: Mapped[str] = mapped_column(String(40), default="Free", nullable=False)
    license: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    license_url: Mapped[str] = mapped_column(String(1000), nullable=False)  # where it is stated
    license_note: Mapped[str | None] = mapped_column(Text)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False)
    link_method: Mapped[str] = mapped_column(String(20), nullable=False)
    page_title: Mapped[str | None] = mapped_column(String(300))
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    skills: Mapped[list[OERResourceSkill]] = relationship(
        back_populates="resource", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def skill_keys(self) -> list[str]:
        return sorted(s.skill_key for s in self.skills)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "url": self.url,
            "provider": self.provider,
            "description": self.description,
            "skills": self.skill_keys,
            "level": self.level.value,
            "format": self.format.value,
            "media": list(self.media),
            "resource_type": self.resource_type,
            "language": self.language,
            "cost": self.cost,
            "license": self.license,
            "license_url": self.license_url,
            "license_note": self.license_note,
            "link_method": self.link_method,
            "verified_at": self.verified_at.isoformat(),
        }


class OERResourceSkill(Base, UUIDMixin):
    """Which library skill a resource teaches (by skill key, so the library loads on its own)."""

    __tablename__ = "oer_resource_skills"
    __table_args__ = (UniqueConstraint("resource_id", "skill_key", name="uq_oer_skill"),)

    resource_id: Mapped[str] = mapped_column(
        ForeignKey("oer_resources.id", ondelete="CASCADE"), index=True, nullable=False
    )
    skill_key: Mapped[str] = mapped_column(String(100), index=True, nullable=False)

    resource: Mapped[OERResource] = relationship(back_populates="skills")
