"""Learning-resource API schemas and the structured output Claude fills in."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.base import ResourceStatus, SkillLevel


class ResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    stage_id: str | None
    skill_key: str | None
    title: str
    platform: str | None
    url: str
    kind: str
    cost: str | None
    is_free: bool | None
    duration: str | None
    level: SkillLevel | None
    rating: float | None
    event_start: datetime | None
    why_chosen: str | None
    score: float
    status: ResourceStatus
    url_verified_at: datetime | None
    link_status: str
    source: str
    is_primary: bool
    license: str | None = None
    license_url: str | None = None


class ResourceStatusUpdate(BaseModel):
    status: Literal["suggested", "selected", "completed", "dismissed"]


class ResourceSearchOut(BaseModel):
    found: int
    links_dropped: int
    open_resources: int = 0
    used_starter_list: bool
    search_failed: bool
    resources: list[ResourceOut]


# ---- Structured output from Claude. There is no URL field: Claude can only comment on
# ---- results the search returned, referring to them by id, so it cannot add a link.
class ResourceAnnotation(BaseModel):
    id: int
    relevant: bool
    level: Literal["beginner", "intermediate", "advanced"] | None = None
    cost: str | None = None
    is_free: bool | None = None
    duration: str | None = None
    why_chosen: str


class ResourceAnnotations(BaseModel):
    items: list[ResourceAnnotation]


class OEROut(BaseModel):
    key: str
    title: str
    url: str
    provider: str
    description: str
    skills: list[str]
    level: SkillLevel
    format: str
    media: list[str]
    resource_type: str
    language: str
    cost: str
    license: str
    license_url: str
    license_note: str | None
    link_method: str
    verified_at: datetime
