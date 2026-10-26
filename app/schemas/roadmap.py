"""Roadmap API schemas and the structured output Claude fills in."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.base import SkillLevel, StageStatus


class RoadmapRequest(BaseModel):
    role_key: str | None = Field(default=None, description="Taxonomy role; default: profile match")
    weekly_hours: int | None = Field(default=None, ge=1, le=80)


class StageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order: int
    name: str
    level: SkillLevel
    status: StageStatus
    description: str | None
    skill_targets: list[dict[str, Any]]
    goals: list[str]
    projects: list[dict[str, Any]]
    milestones: list[dict[str, Any]]
    weekly_plan: list[dict[str, Any]]
    estimated_hours: int
    estimated_weeks: int


class RoadmapOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    target_role: str
    role_key: str | None
    weekly_hours: int
    total_weeks: int
    summary: str | None
    gap_report: dict[str, Any] | None
    prompt_version: str | None
    created_at: datetime
    stages: list[StageOut]


# ---- Structured output from Claude (narrative only; structure stays deterministic) ----
class StageNarrative(BaseModel):
    title: str
    description: str
    objectives: list[str]
    project_title: str
    project_description: str
    deliverables: list[str]
    milestones: list[str]


class RoadmapNarrative(BaseModel):
    summary: str
    stages: list[StageNarrative]
