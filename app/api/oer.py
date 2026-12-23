"""Open educational resources library: browse page + JSON API, filtered by skill, format, level."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.deps import DB, CurrentUser
from app.core.templating import templates
from app.models import OERFormat, SkillLevel
from app.schemas.resources import OEROut
from app.services import oer as oer_service

router = APIRouter(tags=["oer"])


def _filters(skill: str | None, fmt: str | None, level: str | None):
    """Unknown values are ignored, so a stale or hand-edited link still shows something."""
    known = {s["key"] for s in oer_service.skill_catalog()}
    return (
        skill if skill in known else None,
        OERFormat(fmt) if fmt in {f.value for f in OERFormat} else None,
        SkillLevel(level) if level in {lv.value for lv in oer_service.LEVELS} else None,
    )


@router.get("/library", response_class=HTMLResponse)
async def library_page(
    request: Request,
    user: CurrentUser,
    db: DB,
    skill: str | None = None,
    format: str | None = None,
    level: str | None = None,
):
    skill_key, fmt, lv = _filters(skill, format, level)
    rows = await oer_service.list_resources(db, skill=skill_key, fmt=fmt, level=lv)
    categories: dict[str, list[dict[str, str]]] = {}
    for s in oer_service.skill_catalog():
        categories.setdefault(s["category"], []).append(s)
    return templates.TemplateResponse(
        request,
        "library/index.html",
        {
            "user": user,
            "rows": rows,
            "stats": oer_service.crosstab(rows),
            "categories": categories,
            "skill_names": oer_service.skill_names(),
            "selected": {
                "skill": skill_key,
                "format": fmt.value if fmt else None,
                "level": lv.value if lv else None,
            },
            "formats": oer_service.FORMAT_LABELS,
            "levels": oer_service.LEVELS,
            "license_label": oer_service.license_label,
            "verified_on": oer_service.load_catalog()["verified_on"],
        },
    )


@router.get("/api/v1/oer", response_model=list[OEROut])
async def list_oer(
    user: CurrentUser,
    db: DB,
    skill: str | None = None,
    format: str | None = None,
    level: str | None = None,
):
    skill_key, fmt, lv = _filters(skill, format, level)
    rows = await oer_service.list_resources(db, skill=skill_key, fmt=fmt, level=lv)
    return [r.as_dict() for r in rows]
