"""Open educational resources (OER) library.

data/oer_catalog.json is the source of truth: every entry passed a link check and has its open
licence confirmed (see scripts/verify_oer.py). The catalog is copied into the database on first
use, so an empty database (tests, a fresh deploy) fills itself.

The library covers more than the site teaches: the taxonomy's skills (setup, level check, roadmap,
job matching) plus the catalog's own `skills`, which only the library knows. `fields` groups both
into career fields.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import PROJECT_ROOT
from app.models import OERFormat, OERResource, OERResourceSkill, SkillLevel

CATALOG_PATH = PROJECT_ROOT / "data" / "oer_catalog.json"
TAXONOMY_PATH = PROJECT_ROOT / "data" / "taxonomy.json"

LEVELS = (SkillLevel.BEGINNER, SkillLevel.INTERMEDIATE, SkillLevel.ADVANCED)
FORMAT_LABELS = {
    OERFormat.VIDEO: "Video",
    OERFormat.TEXT: "Text",
    OERFormat.INTERACTIVE: "Interactive",
    OERFormat.MIXED: "Mixed media",
}
LANGUAGE_LABELS = {"en": "English", "ar": "Arabic"}
LICENSE_LABELS = {
    "CC-BY-4.0": "CC BY 4.0",
    "CC-BY-3.0": "CC BY 3.0",
    "CC-BY-2.5": "CC BY 2.5",
    "CC-BY-SA-4.0": "CC BY-SA 4.0",
    "CC-BY-SA-3.0": "CC BY-SA 3.0",
    "CC-BY-SA-2.5": "CC BY-SA 2.5",
    "CC-BY-NC-4.0": "CC BY-NC 4.0",
    "CC-BY-NC-3.0": "CC BY-NC 3.0",
    "CC-BY-NC-SA-4.0": "CC BY-NC-SA 4.0",
    "CC-BY-NC-SA-3.0": "CC BY-NC-SA 3.0",
    "PSF-2.0": "PSF License 2.0",
    "BSD-3-Clause": "BSD 3-Clause",
    "MIT": "MIT License",
    "Apache-2.0": "Apache License 2.0",
    "PostgreSQL": "PostgreSQL License",
    "Matplotlib": "Matplotlib License",
    "CC0-1.0": "CC0 1.0",
    "public-domain": "Public domain",
}


def license_label(code: str) -> str:
    return LICENSE_LABELS.get(code, code)


def license_family(code: str) -> str:
    if code.startswith("CC-"):
        return "Creative Commons"
    return "Public domain" if code in ("public-domain", "CC0-1.0") else "Open-source licence"


def allows_commercial_use(code: str) -> bool:
    return "-NC" not in code


@lru_cache
def load_catalog() -> dict[str, Any]:
    return dict(json.loads(CATALOG_PATH.read_text(encoding="utf-8")))


@lru_cache
def skill_catalog() -> list[dict[str, str]]:
    """Every skill in the library, career field by career field: key, name and field."""
    taxonomy = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    names = {s["key"]: s["name"] for s in taxonomy["skills"] + load_catalog()["skills"]}
    return [
        {"key": key, "name": names[key], "field": field["name"]}
        for field in load_catalog()["fields"]
        for key in field["skills"]
    ]


@lru_cache
def career_fields() -> dict[str, str]:
    """Career fields in their defined order: the value used in links -> name."""
    names = [f["name"] for f in load_catalog()["fields"]]
    return {re.sub(r"[^a-z]+", "-", name.lower()): name for name in names}


def entry_fields(entry: dict[str, Any]) -> set[str]:
    """The career fields a catalog entry serves: its own field and those of its skills."""
    of_skill = {s["key"]: s["field"] for s in skill_catalog()}
    fields = {of_skill[k] for k in entry["skills"]}
    return fields | {entry["field"]} if entry.get("field") else fields


@lru_cache
def _places() -> dict[str, tuple[int, str]]:
    """Each entry's place in the catalog (the core resources come first) and its main skill."""
    return {e["key"]: (i, e["skills"][0]) for i, e in enumerate(load_catalog()["resources"])}


def place(key: str) -> int:
    return _places().get(key, (len(_places()), ""))[0]


def main_skill(key: str) -> str:
    """The skill a resource is mostly about: the first one its entry names."""
    return _places().get(key, (0, ""))[1]


@lru_cache
def _keys_by_field() -> dict[str, list[str]]:
    keys: dict[str, list[str]] = {name: [] for name in career_fields().values()}
    for entry in load_catalog()["resources"]:
        for name in entry_fields(entry):
            keys[name].append(entry["key"])
    return keys


def offered_languages(preferred: str | None, page_lang: str) -> tuple[str, ...]:
    """Languages to suggest resources in, best first. The library page lists every language."""
    arabic = page_lang == "ar" or (preferred or "").strip().lower() in ("ar", "arabic", "العربية")
    return ("ar", "en") if arabic else ("en",)


def skill_names() -> dict[str, str]:
    return {s["key"]: s["name"] for s in skill_catalog()}


# ---------------------------------------------------------------- loading
async def sync_catalog(db: AsyncSession, data: dict[str, Any] | None = None) -> int:
    """Upsert every catalog entry by key; entries no longer listed are deactivated."""
    data = data or load_catalog()
    existing = {r.key: r for r in (await db.execute(select(OERResource))).scalars()}
    listed = set()
    for item in data["resources"]:
        listed.add(item["key"])
        row = existing.get(item["key"]) or OERResource(key=item["key"])
        check = item["verification"]
        row.title = item["title"]
        row.url = item["url"]
        row.provider = item["provider"]
        row.description = item["description"]
        row.level = SkillLevel(item["level"])
        row.format = OERFormat(item["format"])
        row.media = list(item["media"])
        row.resource_type = item["resource_type"]
        row.language = item["language"]
        row.cost = item["cost"]
        row.license = item["license"]
        row.license_url = item["license_url"]
        row.license_note = item.get("license_note")
        row.http_status = check["http_status"]
        row.link_method = check["link_method"]
        row.page_title = (check.get("page_title") or "")[:300] or None
        row.verified_at = datetime.fromisoformat(check["checked_at"])
        row.is_active = True
        wanted = set(item["skills"])
        row.skills = [s for s in row.skills if s.skill_key in wanted]
        have = {s.skill_key for s in row.skills}
        row.skills += [OERResourceSkill(skill_key=k) for k in sorted(wanted - have)]
        db.add(row)
    for key, row in existing.items():
        if key not in listed:
            row.is_active = False
    await db.commit()
    return len(listed)


async def ensure_catalog(db: AsyncSession) -> None:
    """Load the catalog into an empty table (first run, fresh deploy, tests)."""
    count = await db.scalar(select(func.count()).select_from(OERResource))
    if not count:
        await sync_catalog(db)


# ---------------------------------------------------------------- queries
async def list_resources(
    db: AsyncSession,
    *,
    skill: str | None = None,
    skills: list[str] | None = None,
    field: str | None = None,
    fmt: OERFormat | None = None,
    level: SkillLevel | None = None,
    languages: tuple[str, ...] | None = None,
) -> list[OERResource]:
    """Matching entries, easiest first. `languages` limits them and puts its first one on top.
    With `skills`, the ones mostly about those skills come first within each level."""
    await ensure_catalog(db)
    query = select(OERResource).where(OERResource.is_active.is_(True))
    wanted = [skill] if skill else skills
    if wanted:
        query = query.where(
            OERResource.id.in_(
                select(OERResourceSkill.resource_id).where(OERResourceSkill.skill_key.in_(wanted))
            )
        )
    if field:
        query = query.where(OERResource.key.in_(_keys_by_field()[field]))
    if languages:
        query = query.where(OERResource.language.in_(languages))
    if fmt:
        query = query.where(OERResource.format == fmt)
    if level:
        query = query.where(OERResource.level == level)
    rows = list((await db.execute(query)).scalars())
    rank = {lv: i for i, lv in enumerate(LEVELS)}
    if skills and not skill:
        rows.sort(
            key=lambda r: (rank.get(r.level, 9), main_skill(r.key) not in skills, place(r.key))
        )
    else:
        rows.sort(key=lambda r: (rank.get(r.level, 9), r.title.lower()))
    if languages:
        rows.sort(key=lambda r: languages.index(r.language))
    return rows


async def by_skill(
    db: AsyncSession, skill_keys: list[str], languages: tuple[str, ...] | None = None
) -> dict[str, list[OERResource]]:
    rows = await list_resources(db, skills=skill_keys, languages=languages)
    out: dict[str, list[OERResource]] = {k: [] for k in skill_keys}
    for row in rows:
        for key in row.skill_keys:
            if key in out:
                out[key].append(row)
    return out


def crosstab(rows: list[OERResource]) -> dict[str, Any]:
    """Counts by format, by level, and format x level, for the rows given."""
    by_format = Counter(r.format for r in rows)
    by_level = Counter(r.level for r in rows)
    grid = Counter((r.format, r.level) for r in rows)
    return {
        "formats": [(FORMAT_LABELS[f], by_format.get(f, 0)) for f in OERFormat],
        "levels": [(lv.value.title(), by_level.get(lv, 0)) for lv in LEVELS],
        "grid": [(FORMAT_LABELS[f], [grid.get((f, lv), 0) for lv in LEVELS]) for f in OERFormat],
    }
