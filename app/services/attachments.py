"""Files attached to certificates and projects (a scan of the certificate, a project report).

A file goes through the same checks and storage as any upload (`documents.store_document`:
PDF, DOCX, TXT, PNG or JPG, size limit, content matches the extension, one copy per user).
It then stays in My documents; removing it from an item only unlinks it.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Certificate, Document, DocumentKind, Project, User
from app.services import documents
from app.services.audit import log_action

Kind = Literal["certificate", "project"]
_MODELS: dict[Kind, type[Certificate] | type[Project]] = {
    "certificate": Certificate,
    "project": Project,
}


class AttachmentError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def _owned(db: AsyncSession, user: User, kind: Kind, obj_id: str) -> Certificate | Project:
    model = _MODELS[kind]
    obj = (
        await db.execute(select(model).where(model.id == obj_id, model.user_id == user.id))
    ).scalar_one_or_none()
    if not isinstance(obj, (Certificate, Project)):
        raise AttachmentError(f"That {kind} wasn't found.", 404)
    return obj


def _set(obj: Certificate | Project, doc_id: str | None) -> None:
    if isinstance(obj, Certificate):
        obj.source_document_id = doc_id
    else:
        obj.document_id = doc_id


def file_id(obj: Certificate | Project) -> str | None:
    return obj.source_document_id if isinstance(obj, Certificate) else obj.document_id


async def attach(
    db: AsyncSession, user: User, kind: Kind, obj_id: str, filename: str, data: bytes
) -> Document:
    """Store the file and link it to the item (replacing any earlier link)."""
    await _owned(db, user, kind, obj_id)  # only the owner can attach, and only to a real item
    try:
        doc, _ = await documents.store_document(
            db,
            user,
            filename,
            data,
            DocumentKind.CERTIFICATE if kind == "certificate" else DocumentKind.OTHER,
        )
    except documents.DocumentError as exc:
        raise AttachmentError(exc.message, exc.status_code) from exc
    obj = await _owned(db, user, kind, obj_id)  # storing committed, so load it again
    _set(obj, doc.id)
    await log_action(
        db, f"{kind}.file_attached", user_id=user.id, entity_type=kind, entity_id=obj_id
    )
    await db.commit()
    return doc


async def detach(db: AsyncSession, user: User, kind: Kind, obj_id: str) -> None:
    obj = await _owned(db, user, kind, obj_id)
    _set(obj, None)
    await log_action(
        db, f"{kind}.file_removed", user_id=user.id, entity_type=kind, entity_id=obj_id
    )
    await db.commit()
