"""Files attached to certificates and projects, and serving them to their owner only."""

from __future__ import annotations

import re

from sqlalchemy import select

from app.models import Certificate, Document, Project
from tests.conftest import register

HX = {"HX-Request": "true"}
PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def _one(db, model):
    db.expire_all()
    return (await db.execute(select(model))).scalar_one()


async def test_certificate_with_its_file(auth_client, db):
    resp = await auth_client.post(
        "/profile/certificates",
        data={"name": "Google Data Analytics", "issuer": "Coursera"},
        files={"file": ("certificate.pdf", PDF, "application/pdf")},
        headers=HX,
    )
    assert resp.status_code == 200 and "certificate.pdf" in resp.text
    linked = (await _one(db, Certificate)).source_document_id  # read before the next expire
    doc = await _one(db, Document)
    assert linked == doc.id and doc.kind.value == "certificate"
    link = f"/documents/{doc.id}/file"
    assert f'href="{link}"' in resp.text

    file = await auth_client.get(link)
    assert file.status_code == 200 and file.content == PDF
    assert file.headers["content-type"] == "application/pdf"
    assert file.headers["content-disposition"].startswith("inline")
    assert file.headers["cache-control"] == "private, no-store"


async def test_attach_replace_and_remove_a_project_file(auth_client, db):
    await auth_client.post("/profile/projects", data={"name": "Expense tracker"}, headers=HX)
    proj = await _one(db, Project)
    assert proj.document_id is None
    page = (await auth_client.get("/profile")).text
    assert f'hx-post="/profile/projects/{proj.id}/file"' in page and "Attach a file" in page

    resp = await auth_client.post(
        f"/profile/projects/{proj.id}/file",
        files={"file": ("screenshot.png", PNG, "image/png")},
        headers=HX,
    )
    assert resp.status_code == 200 and "screenshot.png" in resp.text
    proj = await _one(db, Project)
    image = await auth_client.get(f"/documents/{proj.document_id}/file")
    assert image.headers["content-type"] == "image/png"
    assert "sandbox" in image.headers["content-security-policy"]

    resp = await auth_client.delete(f"/profile/projects/{proj.id}/file", headers=HX)
    assert resp.status_code == 200 and "screenshot.png" not in resp.text
    assert (await _one(db, Project)).document_id is None
    assert (await _one(db, Document)).original_filename == "screenshot.png"  # kept in documents


async def test_bad_files_are_refused_with_a_reason(auth_client, db):
    await auth_client.post("/profile/certificates", data={"name": "AWS"}, headers=HX)
    cert = await _one(db, Certificate)
    fake = await auth_client.post(
        f"/profile/certificates/{cert.id}/file",
        files={"file": ("virus.pdf", b"MZ\x90\x00 not a pdf", "application/pdf")},
        headers=HX,
    )
    assert fake.status_code == 422 and "does not match its extension" in fake.text
    exe = await auth_client.post(
        f"/profile/certificates/{cert.id}/file",
        files={"file": ("tool.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=HX,
    )
    assert exe.status_code == 422 and "Upload a PDF, DOCX, TXT, PNG or JPG" in exe.text
    none = await auth_client.post(f"/profile/certificates/{cert.id}/file", headers=HX)
    assert none.status_code == 422 and "Choose a file" in none.text
    assert (await _one(db, Certificate)).source_document_id is None


async def test_a_bad_file_still_saves_the_certificate(auth_client, db):
    resp = await auth_client.post(
        "/profile/certificates",
        data={"name": "Scrum Master"},
        files={"file": ("scan.png", b"not an image", "image/png")},
        headers=HX,
    )
    assert resp.status_code == 422 and "Scrum Master" in resp.text and "file:" in resp.text
    assert (await _one(db, Certificate)).source_document_id is None


async def test_files_are_private(client, db):
    await register(client, email="owner@example.com")
    await client.post(
        "/profile/certificates",
        data={"name": "Owner cert"},
        files={"file": ("mine.pdf", PDF, "application/pdf")},
        headers=HX,
    )
    page = (await client.get("/profile")).text
    link = re.search(r'href="(/documents/[0-9a-f-]+/file)"', page).group(1)
    cert_id = (await _one(db, Certificate)).id

    client.cookies.clear()
    await register(client, email="other@example.com")
    assert (await client.get(link)).status_code == 404
    resp = await client.post(
        f"/profile/certificates/{cert_id}/file",
        files={"file": ("x.pdf", PDF, "application/pdf")},
        headers=HX,
    )
    assert resp.status_code == 404
    assert (
        await client.delete(f"/profile/certificates/{cert_id}/file", headers=HX)
    ).status_code == 404
    client.cookies.clear()
    assert (await client.get(link)).status_code == 302  # login first
