"""CV generator (career agent B): ATS-friendly CVs from the in-app profile, exported to PDF/DOCX.

- The base CV is built from the user's records every time it's opened, so it is always up to date
  (new skills, certificates and passed checks appear automatically).
- "Save as version" freezes a copy the user can edit; tailored versions reorder the same facts
  for a saved job (its skills that the user really has first, related projects first).
  Nothing is added that isn't in the records, and uploaded CV files are never changed.
- ATS-friendly: one column, standard headings, real text (no tables, images or text boxes).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models import CVVersion, JobMatch, User
from app.services import career_profile
from app.services.audit import log_action

MAX_VERSIONS = 30


class CVError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ================================================================ data
def signature(facts: dict[str, Any]) -> str:
    keys = (
        "name",
        "headline",
        "about",
        "education",
        "skills",
        "experiences",
        "projects",
        "certificates",
    )
    blob = json.dumps({k: facts.get(k) for k in keys}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:32]


def _period(start: str | None, end: str | None) -> str:
    def fmt(v: str | None) -> str:
        return date.fromisoformat(v).strftime("%b %Y") if v else ""

    if not start:
        return ""
    return f"{fmt(start)} – {fmt(end) if end else 'Present'}"


def build(facts: dict[str, Any], job: dict[str, Any] | None = None) -> dict[str, Any]:
    """CV content from facts. With `job`, the same facts are reordered for that job."""
    skills = list(facts["skills"])
    projects = list(facts["projects"])
    experiences = list(facts["experiences"])
    focus: list[str] = []
    if job:
        wanted = set(job.get("skills") or [])
        skills.sort(key=lambda s: s["key"] not in wanted)  # stable: keeps relevance order otherwise
        focus = [s["name"] for s in skills if s["key"] in wanted]
        terms = [n.lower() for n in focus] + [
            t.lower() for s in skills if s["key"] in wanted for t in [s["name"].split(" ")[0]]
        ]

        def mentions(text: str) -> int:
            return sum(1 for t in terms if t and t in text.lower())

        projects.sort(
            key=lambda p: -mentions(f"{p['name']} {p['description']} {' '.join(p['technologies'])}")
        )
        experiences.sort(key=lambda x: -mentions(f"{x['title']} {x['description']}"))
    summary = (facts.get("about") or career_profile.template_intro(facts)).strip()
    if job and job.get("title"):
        summary += (
            f"\n\nApplying for the {job['title']} role"
            + (f" at {job['company']}" if job.get("company") else "")
            + "."
        )
    contact = [v for v in (facts.get("email"), facts.get("phone"), facts.get("location")) if v]
    return {
        "name": facts["name"] or "Your name",
        "headline": facts.get("headline") or career_profile.template_headline(facts),
        "contact": contact,
        "links": [f"{k}: {v}" for k, v in (facts.get("links") or {}).items()],
        "summary": summary,
        "skills": [s["name"] for s in skills],
        "focus_skills": focus,
        "experience": [
            {
                "id": x["id"],
                "title": x["title"],
                "organization": x["organization"] or "",
                "period": _period(x["start"], x["end"]),
                "bullets": career_profile.bullets_from(x["description"]),
            }
            for x in experiences
        ],
        "projects": [
            {
                "id": p["id"],
                "name": p["name"],
                "description": p["description"],
                "technologies": p["technologies"],
                "url": p["url"] or "",
            }
            for p in projects
        ],
        "certificates": [
            {
                "name": c["name"],
                "issuer": c["issuer"] or "",
                "date": date.fromisoformat(c["issue_date"]).strftime("%b %Y")
                if c["issue_date"]
                else "",
                "credential": c["credential_url"] or c["credential_id"] or "",
            }
            for c in facts["certificates"]
        ],
        "checks": [
            f"{c['title']} – passed with {round(c['score'] or 0)}%" for c in facts["passed_checks"]
        ],
        "education": facts.get("education") or "",
    }


def _job_dict(match: JobMatch) -> dict[str, Any]:
    return {
        "title": match.job.title,
        "company": match.job.company,
        "skills": match.job.skills or [],
    }


async def live(
    db: AsyncSession, user: User, match: JobMatch | None = None
) -> tuple[dict[str, Any], str]:
    facts = await career_profile.gather_facts(db, user)
    return build(facts, _job_dict(match) if match else None), signature(facts)


async def get_match(db: AsyncSession, user: User, match_id: str) -> JobMatch | None:
    result = await db.execute(
        select(JobMatch)
        .options(selectinload(JobMatch.job))
        .where(JobMatch.id == match_id, JobMatch.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def save_version(
    db: AsyncSession, user: User, match_id: str | None = None, title: str | None = None
) -> CVVersion:
    match = None
    if match_id:
        match = await get_match(db, user, match_id)
        if match is None:
            raise CVError("That job isn't in your matches.", 404)
    count = len((await db.execute(select(CVVersion.id).where(CVVersion.user_id == user.id))).all())
    if count >= MAX_VERSIONS:
        raise CVError(f"You have {MAX_VERSIONS} saved CVs. Delete some old ones first.", 409)
    content, sig = await live(db, user, match)
    default = (
        f"CV for {match.job.title}" + (f" at {match.job.company}" if match.job.company else "")
        if match
        else f"CV {date.today():%d %b %Y}"
    )
    version = CVVersion(
        user_id=user.id,
        title=(title or default)[:200],
        kind="tailored" if match else "base",
        job_match_id=match.id if match else None,
        content=content,
        signature=sig,
    )
    db.add(version)
    await log_action(
        db,
        "cv.version_saved",
        user_id=user.id,
        entity_type="cv_version",
        details={"kind": version.kind},
    )
    await db.commit()
    return version


async def get_version(db: AsyncSession, user: User, version_id: str) -> CVVersion | None:
    result = await db.execute(
        select(CVVersion).where(CVVersion.id == version_id, CVVersion.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def list_versions(db: AsyncSession, user: User) -> list[CVVersion]:
    result = await db.execute(
        select(CVVersion).where(CVVersion.user_id == user.id).order_by(CVVersion.created_at.desc())
    )
    return list(result.scalars())


async def edit_version(
    db: AsyncSession, user: User, version: CVVersion, form: dict[str, str]
) -> CVVersion:
    """Users may reword their own CV; they can also drop skills, but not add unrecorded ones."""
    content = json.loads(json.dumps(version.content))
    if "title" in form and form["title"].strip():
        version.title = form["title"].strip()[:200]
    if "summary" in form:
        content["summary"] = form["summary"].strip()[:3000]
    if "skills" in form:
        held = {s.lower(): s for s in content["skills"]}
        chosen = [
            held[s.strip().lower()] for s in form["skills"].split(",") if s.strip().lower() in held
        ]
        content["skills"] = list(dict.fromkeys(chosen))
    for x in content["experience"]:
        key = f"exp-{x['id']}"
        if key in form:
            x["bullets"] = [b.strip(" -•\t") for b in form[key].splitlines() if b.strip(" -•\t")][
                :8
            ]
    for p in content["projects"]:
        key = f"proj-{p['id']}"
        if key in form:
            p["description"] = form[key].strip()[:1000]
    version.content = content
    version.edited = True
    await db.commit()
    return version


async def delete_version(db: AsyncSession, version: CVVersion) -> None:
    await db.delete(version)
    await db.commit()


# ================================================================ export
def _sections(cv: dict[str, Any]) -> list[tuple[str, list[tuple[str, str]]]]:
    """(heading, [(kind, text)]) where kind is 'p' paragraph, 'b' bullet, 'h' sub-heading."""
    out: list[tuple[str, list[tuple[str, str]]]] = []
    if cv["summary"]:
        out.append(
            ("Summary", [("p", para) for para in cv["summary"].split("\n\n") if para.strip()])
        )
    if cv["skills"]:
        out.append(("Skills", [("p", ", ".join(cv["skills"]))]))
    if cv["experience"]:
        items: list[tuple[str, str]] = []
        for x in cv["experience"]:
            items.append(
                (
                    "h",
                    " – ".join(v for v in (x["title"], x["organization"]) if v)
                    + (f" ({x['period']})" if x["period"] else ""),
                )
            )
            items += [("b", b) for b in x["bullets"]]
        out.append(("Experience", items))
    if cv["projects"]:
        items = []
        for p in cv["projects"]:
            items.append(("h", p["name"] + (f" – {p['url']}" if p["url"] else "")))
            if p["description"]:
                items.append(("p", p["description"]))
            if p["technologies"]:
                items.append(("p", "Technologies: " + ", ".join(p["technologies"])))
        out.append(("Projects", items))
    if cv["certificates"] or cv["checks"]:
        items = [
            (
                "b",
                " – ".join(v for v in (c["name"], c["issuer"], c["date"]) if v)
                + (f" ({c['credential']})" if c["credential"] else ""),
            )
            for c in cv["certificates"]
        ]
        items += [("b", c) for c in cv["checks"]]
        out.append(("Certifications", items))
    if cv["education"]:
        out.append(("Education", [("p", cv["education"])]))
    return out


def to_docx(cv: dict[str, Any]) -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.add_heading(cv["name"], level=0)
    if cv["headline"]:
        doc.add_paragraph(cv["headline"])
    if cv["contact"] or cv["links"]:
        doc.add_paragraph(" | ".join(cv["contact"] + cv["links"]))
    for heading, items in _sections(cv):
        doc.add_heading(heading, level=1)
        for kind, text in items:
            if kind == "b":
                doc.add_paragraph(text, style="List Bullet")
            elif kind == "h":
                doc.add_paragraph().add_run(text).bold = True
            else:
                doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


FONT_CANDIDATES = [
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ),
]


def _font() -> tuple[str, str] | None:
    custom = get_settings().cv_font_path
    if custom and Path(custom).exists():
        bold = custom.replace(".ttf", "-Bold.ttf")
        return custom, bold if Path(bold).exists() else custom
    for regular, bold in FONT_CANDIDATES:
        if Path(regular).exists():
            return regular, bold if Path(bold).exists() else regular
    return None


def to_pdf(cv: dict[str, Any]) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    pdf = FPDF(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, margin=16)
    pdf.set_title(f"CV - {cv['name']}")
    pdf.set_author(cv["name"])
    font = _font()
    if font:
        pdf.add_font("Body", "", font[0])
        pdf.add_font("Body", "B", font[1])
        family, bullet = "Body", "•"
        try:  # Arabic and other joined scripts need shaping (optional uharfbuzz package)
            import uharfbuzz  # noqa: F401

            pdf.set_text_shaping(True)
        except ImportError:
            pass

        def t(s: str) -> str:
            return s
    else:  # built-in font: Latin-1 only
        family, bullet = "Helvetica", "-"

        def t(s: str) -> str:
            return (
                s.replace("–", "-").replace("•", "-").encode("latin-1", "replace").decode("latin-1")
            )

    pdf.add_page()
    nl: dict[str, Any] = {"new_x": XPos.LMARGIN, "new_y": YPos.NEXT}
    pdf.set_font(family, "B", 18)
    pdf.multi_cell(0, 9, t(cv["name"]), **nl)
    pdf.set_font(family, "", 11)
    if cv["headline"]:
        pdf.multi_cell(0, 6, t(cv["headline"]), **nl)
    if cv["contact"] or cv["links"]:
        pdf.set_font(family, "", 9.5)
        pdf.multi_cell(0, 5, t(" | ".join(cv["contact"] + cv["links"])), **nl)
    for heading, items in _sections(cv):
        pdf.ln(3)
        pdf.set_font(family, "B", 12)
        pdf.multi_cell(0, 7, t(heading.upper()), **nl)
        y = pdf.get_y()
        pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
        pdf.ln(1.5)
        for kind, text in items:
            if kind == "h":
                pdf.set_font(family, "B", 10.5)
                pdf.multi_cell(0, 5.5, t(text), **nl)
            elif kind == "b":
                pdf.set_font(family, "", 10)
                pdf.set_x(pdf.l_margin + 3)
                pdf.multi_cell(0, 5, t(f"{bullet} {text}"), **nl)
            else:
                pdf.set_font(family, "", 10)
                pdf.multi_cell(0, 5, t(text), **nl)
    return bytes(pdf.output())


def filename(cv: dict[str, Any], ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "_", cv["name"]).strip("_") or "CV"
    return f"{base}_CV.{ext}"
