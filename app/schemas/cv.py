"""Structured output of CV / certificate extraction (validated before anything is saved)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class CVSkill(BaseModel):
    skill_key: str
    level: Literal["beginner", "intermediate", "advanced"]
    evidence: str


class CVCertificate(BaseModel):
    name: str
    issuer: str | None
    issue_date: str | None
    credential_url: str | None


class CVExperience(BaseModel):
    kind: Literal["work", "internship", "volunteer", "freelance"]
    title: str
    organization: str | None
    start_date: str | None
    end_date: str | None
    description: str | None


class CVProject(BaseModel):
    name: str
    description: str | None
    url: str | None
    technologies: list[str]


class CVExtraction(BaseModel):
    headline: str | None
    education: str | None
    location: str | None
    skills: list[CVSkill]
    other_skills: list[str]
    certificates: list[CVCertificate]
    experiences: list[CVExperience]
    projects: list[CVProject]
    needs_confirmation: list[str]
