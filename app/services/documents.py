"""Document upload, text extraction and CV -> profile import (with user confirmation).

Pipeline: validate bytes -> store under uploads/<user_id>/, or in the database with
UPLOAD_STORAGE=database -> extract text (PDF, DOCX, TXT, image OCR) -> structured extraction
(Claude, or keyword matching when no API key) -> the user reviews and picks what to save ->
`apply_extraction` writes the records.
Extracted text is treated as untrusted data throughout.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import re
import uuid
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import HttpUrl, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import llm
from app.core.config import get_settings
from app.models import (
    Document,
    DocumentFile,
    DocumentKind,
    ExtractionStatus,
    SkillLevel,
    SkillSource,
    User,
)
from app.schemas.cv import CVExtraction
from app.schemas.profile import CertificateIn, ExperienceIn, ProjectIn
from app.services import onboarding, profile_service, taxonomy_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

PROMPT_VERSION = "cv_extract.v1"
MAX_PDF_PAGES = 20
MAX_TEXT_CHARS = 60_000
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}
IN_DATABASE = "database:"  # `storage_path` prefix of files kept in `document_files`
_url = TypeAdapter(HttpUrl)


class DocumentError(Exception):
    """Upload or extraction problem; the message is shown to the user."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------- validation & storage
def validate_upload(filename: str, data: bytes) -> str:
    """Check size, extension and magic bytes. Returns the normalised extension."""
    if not data:
        raise DocumentError("The file is empty.")
    max_bytes = get_settings().max_upload_bytes
    if len(data) > max_bytes:
        raise DocumentError(f"The file is larger than {get_settings().max_upload_mb} MB.", 413)
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in CONTENT_TYPES:
        raise DocumentError("Upload a PDF, DOCX, TXT, PNG or JPG file.", 415)
    ok = {
        "pdf": data.startswith(b"%PDF-"),
        "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpg": data.startswith(b"\xff\xd8\xff"),
        "jpeg": data.startswith(b"\xff\xd8\xff"),
    }.get(ext)
    if ext == "docx":
        ok = _is_docx(data)
    elif ext == "txt":
        try:
            data.decode("utf-8")
            ok = b"\x00" not in data
        except UnicodeDecodeError:
            ok = False
    if not ok:
        raise DocumentError("The file content does not match its extension.", 415)
    return ext


def _is_docx(data: bytes) -> bool:
    if not data.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            total = sum(i.file_size for i in zf.infolist())
    except zipfile.BadZipFile:
        return False
    # Reject zip bombs: a CV never expands to more than 50 MB.
    return "word/document.xml" in names and total < 50 * 1024 * 1024


def _user_dir(user_id: str) -> Path:
    path = get_settings().upload_dir / user_id
    path.mkdir(parents=True, exist_ok=True)
    return path


async def store_document(
    db: AsyncSession, user: User, filename: str, data: bytes, kind: DocumentKind
) -> tuple[Document, bool]:
    """Save the file (deduplicated per user by SHA-256). Returns (document, is_new)."""
    ext = validate_upload(filename, data)
    digest = hashlib.sha256(data).hexdigest()
    existing = (
        await db.execute(
            select(Document).where(Document.user_id == user.id, Document.sha256 == digest)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False
    name = f"{uuid.uuid4().hex}.{ext}"
    in_database = get_settings().upload_storage == "database"
    if in_database:
        storage_path = IN_DATABASE + name
    else:
        path = _user_dir(user.id) / name
        await asyncio.to_thread(path.write_bytes, data)
        storage_path = str(path)
    doc = Document(
        user_id=user.id,
        kind=kind,
        original_filename=Path(filename).name[:255] or f"upload.{ext}",
        content_type=CONTENT_TYPES[ext],
        size_bytes=len(data),
        storage_path=storage_path,
        sha256=digest,
    )
    db.add(doc)
    if in_database:
        await db.flush()  # gives the document its id
        db.add(DocumentFile(document_id=doc.id, content=data))
    await log_action(
        db, "document.uploaded", user_id=user.id, entity_type="document", details={"ext": ext}
    )
    await db.commit()
    await db.refresh(doc)
    return doc, True


async def read_file(db: AsyncSession, doc: Document) -> bytes | None:
    """The stored file, or None when it's gone. On disk, only from inside the upload folder."""
    if doc.storage_path.startswith(IN_DATABASE):
        content: bytes | None = await db.scalar(
            select(DocumentFile.content).where(DocumentFile.document_id == doc.id)
        )
        return content

    def _from_disk() -> bytes | None:
        path = Path(doc.storage_path).resolve()
        inside = path.is_relative_to(get_settings().upload_dir.resolve())
        return path.read_bytes() if inside and path.is_file() else None

    return await asyncio.to_thread(_from_disk)


async def list_documents(db: AsyncSession, user: User) -> list[Document]:
    result = await db.execute(
        select(Document).where(Document.user_id == user.id).order_by(Document.created_at.desc())
    )
    return list(result.scalars())


async def get_document(db: AsyncSession, user: User, doc_id: str) -> Document | None:
    result = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def delete_document(db: AsyncSession, user: User, doc_id: str) -> bool:
    doc = await get_document(db, user, doc_id)
    if doc is None:
        return False
    if not doc.storage_path.startswith(IN_DATABASE):  # that copy goes with the document row
        await asyncio.to_thread(Path(doc.storage_path).unlink, missing_ok=True)
    await db.delete(doc)
    await log_action(db, "document.deleted", user_id=user.id, entity_type="document")
    await db.commit()
    return True


# ---------------------------------------------------------------- text extraction
def extract_text(data: bytes, ext: str) -> str:
    """Plain text from a document's bytes (blocking; run in a thread)."""
    if ext == "pdf":
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PDF_PAGES:
                raise DocumentError(f"PDFs longer than {MAX_PDF_PAGES} pages aren't supported.")
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    elif ext == "docx":
        import docx

        document = docx.Document(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        text = "\n".join(parts)
    elif ext == "txt":
        text = data.decode("utf-8")
    else:
        text = _ocr(data)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise DocumentError(
            "No text was found. If this is a scanned PDF, "
            "upload a DOCX or a photo (PNG/JPG) instead."
        )
    if len(text) > MAX_TEXT_CHARS:
        raise DocumentError("This document is too long to analyse. Upload a CV of a few pages.")
    return text


def _ocr(data: bytes) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - packages are in requirements
        raise DocumentError("Image OCR is not installed on this server.") from exc
    try:
        with Image.open(io.BytesIO(data)) as img:
            return str(pytesseract.image_to_string(img))
    except pytesseract.TesseractNotFoundError as exc:
        raise DocumentError(
            "Reading images needs the Tesseract OCR program, which isn't installed here. "
            "Upload a PDF or DOCX instead."
        ) from exc


# ---------------------------------------------------------------- structured extraction
def _wrap_document(text: str) -> str:
    safe = text.replace("<cv_document>", "").replace("</cv_document>", "")
    return f"<cv_document>\n{safe}\n</cv_document>"


async def _llm_extract(db: AsyncSession, text: str) -> CVExtraction:
    skills = await taxonomy_service.all_skills(db)
    taxonomy = "\n".join(f"- {s.key}: {s.name} (also: {s.aliases})" for s in skills)
    content = (
        f"Today's date: {date.today().isoformat()}\n\nSkill taxonomy:\n{taxonomy}\n\n"
        f"Extract the information from this document:\n{_wrap_document(text)}"
    )
    return await llm.parse_structured(
        CVExtraction, system=llm.load_prompt(PROMPT_VERSION), content=content, effort="medium"
    )


async def _postprocess(db: AsyncSession, extraction: CVExtraction, text: str) -> dict[str, Any]:
    """Keep only taxonomy keys, dedupe, and add skills found by deterministic matching."""
    skills = await taxonomy_service.all_skills(db)
    names = {s.key: s.name for s in skills}
    rank = {"beginner": 1, "intermediate": 2, "advanced": 3}
    merged: dict[str, dict[str, Any]] = {}
    other = list(extraction.other_skills)
    for item in extraction.skills:
        if item.skill_key not in names:
            other.append(item.evidence)
            continue
        prev = merged.get(item.skill_key)
        if prev is None or rank[item.level] > rank[prev["level"]]:
            merged[item.skill_key] = {
                "skill_key": item.skill_key,
                "name": names[item.skill_key],
                "level": item.level,
                "evidence": item.evidence[:300],
            }
    for key, alias in taxonomy_service.find_skills_in_text(text, skills).items():
        merged.setdefault(
            key,
            {
                "skill_key": key,
                "name": names[key],
                "level": "beginner",
                "evidence": f'Mentioned in the document ("{alias}"); level not stated',
            },
        )
    data = extraction.model_dump()
    data["skills"] = sorted(merged.values(), key=lambda s: s["name"])
    data["other_skills"] = sorted({o.strip() for o in other if o.strip()})[:30]
    return data


async def run_extraction(db: AsyncSession, user: User, doc: Document) -> Document:
    """Extract text + structure and store the proposal on the document (nothing applied yet)."""
    try:
        content = await read_file(db, doc)
        if content is None:
            raise DocumentError("This file is no longer stored here. Upload it again.")
        ext = Path(doc.storage_path).suffix.lstrip(".")
        text = await asyncio.to_thread(extract_text, content, ext)
        doc.extracted_text = text
        if llm.llm_configured():
            extraction = await _llm_extract(db, text)
            method = "ai"
        else:
            extraction = CVExtraction(
                headline=None,
                education=None,
                location=None,
                skills=[],
                other_skills=[],
                certificates=[],
                experiences=[],
                projects=[],
                needs_confirmation=[],
            )
            method = "keywords"
        data = await _postprocess(db, extraction, text)
        data.update(
            method=method,
            prompt_version=PROMPT_VERSION if method == "ai" else None,
            extracted_at=datetime.now(UTC).isoformat(),
        )
        doc.extracted_json = data
        doc.extraction_status = ExtractionStatus.DONE
        doc.error = None
    except (DocumentError, llm.LLMError) as exc:
        doc.extraction_status = ExtractionStatus.FAILED
        doc.error = getattr(exc, "message", None) or str(exc)
    except Exception:
        logger.exception("Extraction crashed for document %s", doc.id)
        doc.extraction_status = ExtractionStatus.FAILED
        doc.error = "Something went wrong while reading this file. Try another format."
    await log_action(
        db,
        "document.extracted",
        user_id=user.id,
        entity_type="document",
        entity_id=doc.id,
        details={"status": doc.extraction_status.value},
    )
    await db.commit()
    await db.refresh(doc)
    return doc


# ---------------------------------------------------------------- apply (after review)
def _to_date(value: str | None) -> date | None:
    if not value:
        return None
    for fmt, size in (("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)):
        try:
            return datetime.strptime(value.strip()[:size], fmt).date()
        except ValueError:
            continue
    return None


def _to_url(value: str | None) -> str | None:
    if not value:
        return None
    candidate = value if "://" in value else f"https://{value}"
    try:
        return str(_url.validate_python(candidate))
    except ValidationError:
        return None


def _pick(items: list[Any], indices: list[int]) -> list[Any]:
    return [items[i] for i in sorted(set(indices)) if 0 <= i < len(items)]


async def apply_extraction(
    db: AsyncSession,
    user: User,
    doc: Document,
    *,
    skills: list[int],
    certificates: list[int],
    experiences: list[int],
    projects: list[int],
    fill_profile: bool,
) -> dict[str, int]:
    """Save the items the user ticked. Never overwrites existing profile values."""
    data = doc.extracted_json or {}
    counts = {"skills": 0, "certificates": 0, "experiences": 0, "projects": 0, "profile": 0}
    by_key = await taxonomy_service.skill_map(db)

    for item in _pick(data.get("skills", []), skills):
        skill = by_key.get(item["skill_key"])
        if skill is None:
            continue
        _, changed = await taxonomy_service.upsert_user_skill(
            db,
            user.id,
            skill,
            SkillLevel(item["level"]),
            SkillSource.CV,
            evidence=f"CV: {item.get('evidence', '')}"[:300],
            confidence=0.6,
        )
        counts["skills"] += int(changed)

    have_certs = {
        (c.name.lower(), (c.issuer or "").lower())
        for c in await profile_service.list_certificates(db, user)
    }
    for c in _pick(data.get("certificates", []), certificates):
        if (c["name"].lower(), (c.get("issuer") or "").lower()) in have_certs:
            continue
        cert = CertificateIn(
            name=c["name"][:255],
            issuer=(c.get("issuer") or None),
            issue_date=_to_date(c.get("issue_date")),
            credential_url=_to_url(c.get("credential_url")),
        )
        created = await profile_service.add_certificate(db, user, cert)
        created.source_document_id = doc.id
        counts["certificates"] += 1

    have_exps = {
        (e.title.lower(), (e.organization or "").lower())
        for e in await profile_service.list_experiences(db, user)
    }
    for e in _pick(data.get("experiences", []), experiences):
        if (e["title"].lower(), (e.get("organization") or "").lower()) in have_exps:
            continue
        exp = ExperienceIn(
            kind=e.get("kind") or "work",
            title=e["title"][:255],
            organization=e.get("organization"),
            start_date=_to_date(e.get("start_date")),
            end_date=_to_date(e.get("end_date")),
            description=(e.get("description") or None),
        )
        await profile_service.add_experience(db, user, exp)
        counts["experiences"] += 1

    have_projects = {p.name.lower() for p in await profile_service.list_projects(db, user)}
    for p in _pick(data.get("projects", []), projects):
        if p["name"].lower() in have_projects:
            continue
        proj = ProjectIn(
            name=p["name"][:255],
            description=p.get("description"),
            url=_to_url(p.get("url")),
            technologies=p.get("technologies") or [],
        )
        await profile_service.add_project(db, user, proj)
        counts["projects"] += 1

    profile = await profile_service.get_or_create_profile(db, user)
    if fill_profile:
        for field, limit in (("headline", 220), ("education", 255), ("location", 120)):
            value = data.get(field)
            if value and not getattr(profile, field):
                setattr(profile, field, str(value)[:limit])
                counts["profile"] += 1

    data = {**data, "applied_at": datetime.now(UTC).isoformat(), "applied_counts": counts}
    doc.extracted_json = data
    if doc.kind == DocumentKind.OTHER:
        doc.kind = DocumentKind.CV
    await onboarding.refresh_onboarding(db, user, profile)
    await log_action(
        db, "cv.applied", user_id=user.id, entity_type="document", entity_id=doc.id, details=counts
    )
    await db.commit()
    return counts
