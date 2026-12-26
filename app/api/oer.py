"""Open educational resources library: browse page + JSON API, filtered by career field, skill,
format, level and language."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.deps import DB, CurrentUser
from app.core.i18n import request_lang
from app.core.templating import templates
from app.models import OERFormat, SkillLevel
from app.schemas.resources import OEROut
from app.services import oer as oer_service

router = APIRouter(tags=["oer"])

PER_PAGE = 30


def _filters(
    field: str | None, skill: str | None, fmt: str | None, level: str | None, language: str | None
) -> dict[str, Any]:
    """Unknown values are ignored, so a stale or hand-edited link still shows something. So is a
    skill from another career field: the person has just switched fields."""
    field_name = oer_service.career_fields().get(field or "")
    of_skill = {s["key"]: s["field"] for s in oer_service.skill_catalog()}
    known = skill in of_skill and field_name in (None, of_skill[skill])
    return {
        "field": field_name,
        "skill": skill if known else None,
        "fmt": OERFormat(fmt) if fmt in {f.value for f in OERFormat} else None,
        "level": SkillLevel(level) if level in {lv.value for lv in oer_service.LEVELS} else None,
        "languages": (language,) if language in oer_service.LANGUAGE_LABELS else None,
    }


@router.get("/library", response_class=HTMLResponse)
async def library_page(
    request: Request,
    user: CurrentUser,
    db: DB,
    field: str | None = None,
    skill: str | None = None,
    format: str | None = None,
    level: str | None = None,
    language: str | None = None,
    page: str = "1",
):
    chosen = _filters(field, skill, format, level, language)
    selected = {
        "field": field if chosen["field"] else None,
        "skill": chosen["skill"],
        "format": format if chosen["fmt"] else None,
        "level": level if chosen["level"] else None,
        "language": language if chosen["languages"] else None,
    }
    # Every language is listed, the page's own first.
    everything = ("ar", "en") if request_lang(request) == "ar" else ("en", "ar")
    rows = await oer_service.list_resources(
        db, **{**chosen, "languages": chosen["languages"] or everything}
    )
    pages = max(1, -(-len(rows) // PER_PAGE))
    number = min(max(int(page), 1), pages) if page.isdecimal() else 1
    skills: dict[str, list[dict[str, str]]] = {}
    for s in oer_service.skill_catalog():
        if chosen["field"] in (None, s["field"]):
            skills.setdefault(s["field"], []).append(s)
    return templates.TemplateResponse(
        request,
        "library/index.html",
        {
            "user": user,
            "rows": rows[(number - 1) * PER_PAGE : number * PER_PAGE],
            "total": len(rows),
            "page": number,
            "pages": pages,
            "query": urlencode({k: v for k, v in selected.items() if v}),
            "stats": oer_service.crosstab(rows),
            "fields": oer_service.career_fields(),
            "skills": skills,
            "skill_names": oer_service.skill_names(),
            "selected": selected,
            "formats": oer_service.FORMAT_LABELS,
            "levels": oer_service.LEVELS,
            "languages": oer_service.LANGUAGE_LABELS,
            "license_label": oer_service.license_label,
        },
    )


@router.get("/api/v1/oer", response_model=list[OEROut])
async def list_oer(
    user: CurrentUser,
    db: DB,
    field: str | None = None,
    skill: str | None = None,
    format: str | None = None,
    level: str | None = None,
    language: str | None = None,
):
    rows = await oer_service.list_resources(db, **_filters(field, skill, format, level, language))
    return [r.as_dict() for r in rows]
