"""Document upload, extraction review and confirmed import into the profile."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response

from app.agents import llm
from app.core.config import get_settings
from app.core.deps import DB, CurrentUser
from app.core.rate_limit import rate_limit
from app.core.templating import is_htmx, templates
from app.models import DocumentKind, ExtractionStatus
from app.services import documents as doc_service
from app.services.documents import DocumentError

router = APIRouter(tags=["documents"])


async def _list_page(request: Request, user, db, error: str | None = None, status: int = 200):
    return templates.TemplateResponse(
        request,
        "documents/index.html",
        {
            "user": user,
            "documents": await doc_service.list_documents(db, user),
            "error": error,
            "llm_ready": llm.llm_configured(),
            "max_mb": get_settings().max_upload_mb,
        },
        status_code=status,
    )


@router.get("/documents", response_class=HTMLResponse)
async def documents_page(request: Request, user: CurrentUser, db: DB):
    return await _list_page(request, user, db)


@router.post("/documents", response_class=HTMLResponse, dependencies=[Depends(rate_limit(10, 60))])
async def upload_document(
    request: Request,
    user: CurrentUser,
    db: DB,
    file: UploadFile = File(...),
    kind: DocumentKind = Form(DocumentKind.CV),
):
    data = await file.read(get_settings().max_upload_bytes + 1)
    try:
        doc, is_new = await doc_service.store_document(db, user, file.filename or "", data, kind)
    except DocumentError as exc:
        return await _list_page(request, user, db, exc.message, exc.status_code)
    if is_new or doc.extraction_status != ExtractionStatus.DONE:
        doc = await doc_service.run_extraction(db, user, doc)
    return RedirectResponse(f"/documents/{doc.id}", status_code=303)


@router.get("/documents/{doc_id}", response_class=HTMLResponse)
async def review_document(doc_id: str, request: Request, user: CurrentUser, db: DB):
    doc = await doc_service.get_document(db, user, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return templates.TemplateResponse(
        request,
        "documents/review.html",
        {
            "user": user,
            "doc": doc,
            "data": doc.extracted_json or {},
            "saved": request.query_params.get("saved"),
        },
    )


@router.post("/documents/{doc_id}/extract", dependencies=[Depends(rate_limit(10, 60))])
async def retry_extraction(doc_id: str, user: CurrentUser, db: DB):
    doc = await doc_service.get_document(db, user, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    await doc_service.run_extraction(db, user, doc)
    return RedirectResponse(f"/documents/{doc.id}", status_code=303)


def _indices(values: list[Any]) -> list[int]:
    return [int(v) for v in values if isinstance(v, str) and v.isdigit()]


@router.post("/documents/{doc_id}/apply")
async def apply_document(doc_id: str, request: Request, user: CurrentUser, db: DB):
    doc = await doc_service.get_document(db, user, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.extraction_status != ExtractionStatus.DONE:
        raise HTTPException(status_code=409, detail="This document has no extracted data yet")
    form = await request.form()
    counts = await doc_service.apply_extraction(
        db,
        user,
        doc,
        skills=_indices(form.getlist("skills")),
        certificates=_indices(form.getlist("certificates")),
        experiences=_indices(form.getlist("experiences")),
        projects=_indices(form.getlist("projects")),
        fill_profile=form.get("fill_profile") == "1",
    )
    return RedirectResponse(f"/documents/{doc.id}?saved={sum(counts.values())}", status_code=303)


# PDFs and images open in the browser; anything else downloads. Active content is sandboxed.
INLINE_TYPES = {"application/pdf", "image/png", "image/jpeg"}


def _stored_file(storage_path: str) -> Path | None:
    """The file on disk, only if it exists inside the upload folder."""
    root = get_settings().upload_dir.resolve()
    path = Path(storage_path).resolve()
    return path if path.is_relative_to(root) and path.is_file() else None


@router.get("/documents/{doc_id}/file")
async def document_file(doc_id: str, user: CurrentUser, db: DB) -> FileResponse:
    doc = await doc_service.get_document(db, user, doc_id)
    path = await asyncio.to_thread(_stored_file, doc.storage_path) if doc else None
    if doc is None or path is None:
        raise HTTPException(status_code=404, detail="File not found")
    inline = doc.content_type in INLINE_TYPES
    headers = {"Cache-Control": "private, no-store"}
    if doc.content_type != "application/pdf":  # the browser's PDF viewer won't run sandboxed
        headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; sandbox"
    return FileResponse(
        path,
        media_type=doc.content_type,
        filename=doc.original_filename,
        content_disposition_type="inline" if inline else "attachment",
        headers=headers,
    )


@router.delete("/documents/{doc_id}")
async def remove_document(doc_id: str, request: Request, user: CurrentUser, db: DB):
    if not await doc_service.delete_document(db, user, doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    if is_htmx(request):
        return Response(status_code=200, headers={"HX-Redirect": "/documents"})
    return RedirectResponse("/documents", status_code=303)
