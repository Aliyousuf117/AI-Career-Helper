"""HTML pages: landing, dashboard, profile, settings (Jinja2 + HTMX)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile  # what request.form() returns

from app.api.auth import clear_auth_cookies
from app.core.config import CAREER_PARTS, get_settings
from app.core.deps import DB, CurrentUser, OptionalUser
from app.core.i18n import LANG_COOKIE, LANGUAGES, request_lang
from app.core.templating import is_htmx, templates
from app.integrations import oauth as oauth_mod
from app.models import Budget, ExperienceKind, UserStatus
from app.schemas.profile import CertificateIn, ExperienceIn, ProfileUpdate, ProjectIn
from app.services import (
    attachments,
    auth_service,
    documents,
    profile_service,
    setup,
    taxonomy_service,
)
from app.services import dashboard as dashboard_service
from app.services.auth_service import AuthError

router = APIRouter(tags=["pages"])


def _errors(exc: ValidationError) -> list[str]:
    out = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err.get("loc", ())) or "form"
        out.append(f"{field}: {err.get('msg', 'invalid').removeprefix('Value error, ')}")
    return out


# ---------- Public ----------
@router.get("/", response_class=HTMLResponse)
async def landing(request: Request, user: OptionalUser):
    return templates.TemplateResponse(request, "index.html", {"user": user})


@router.get("/career")
async def career_page(_: CurrentUser):
    """The section's first page: Jobs (which leads to its message if that part is closed)."""
    return RedirectResponse(CAREER_PARTS["jobs"][0], status_code=303)


@router.get("/career/{part}", response_class=HTMLResponse)
async def career_part_page(part: str, request: Request, user: CurrentUser):
    """While a part of the Career section is in development, its message is all there is to see."""
    if part not in get_settings().career_parts_listed:
        raise HTTPException(status_code=404, detail="Page not found")
    page, label = CAREER_PARTS[part]
    if part in get_settings().career_parts_open:
        return RedirectResponse(page, status_code=303)
    return templates.TemplateResponse(request, "career/closed.html", {"user": user, "part": label})


@router.get("/lang/{code}")
async def set_language(code: str, next_path: Annotated[str, Query(alias="next")] = "/"):
    # Only same-site paths: "//host" and "/\host" are treated as external by browsers.
    safe = next_path.startswith("/") and not next_path.startswith(("//", "/\\"))
    response = RedirectResponse(next_path if safe else "/", status_code=303)
    if code in LANGUAGES:
        response.set_cookie(
            LANG_COOKIE,
            code,
            max_age=365 * 86400,
            httponly=True,
            samesite="lax",
            secure=get_settings().cookies_secure,
            path="/",
        )
    return response


# ---------- Dashboard ----------
class LayoutOrder(BaseModel):
    order: list[str] = Field(max_length=len(dashboard_service.WIDGETS))


async def _dashboard_context(
    request: Request, db, user, *, edit: bool, show: str | None = None
) -> dict[str, Any]:
    profile = await profile_service.get_or_create_profile(db, user)
    items = dashboard_service.layout_of(profile)
    # /chat (and links like it) ask for a widget the person has hidden: show it, unsaved.
    if show in dashboard_service.available() and all(i["key"] != show for i in items):
        items = [{"key": show, "size": dashboard_service.WIDGETS[show].size}, *items]
    return {
        "user": user,
        "profile": profile,
        "items": items,
        "widgets": dashboard_service.WIDGETS,
        "hidden_widgets": dashboard_service.hidden(items),
        "edit": edit,
        "coach_on": any(i["key"] == "coach" for i in items),
        "initials": setup.initials(user),
        **await dashboard_service.context(
            db, user, profile, {i["key"] for i in items}, request_lang(request)
        ),
    }


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request, user: CurrentUser, db: DB, edit: bool = False, show: str | None = None
):
    """Setup comes first: its next step opens until it is finished or skipped to the end."""
    profile = await profile_service.get_or_create_profile(db, user)
    if step := setup.next_step(profile):
        return RedirectResponse(f"/welcome/{step}", status_code=303)
    ctx = await _dashboard_context(request, db, user, edit=edit, show=show)
    ctx["welcome_done"] = request.query_params.get("welcome") == "done"
    ctx["welcome_skipped"] = request.query_params.get("welcome") == "skipped"
    return templates.TemplateResponse(request, "dashboard.html", ctx)


@router.post("/dashboard/layout", response_class=HTMLResponse)
async def dashboard_layout(
    request: Request,
    user: CurrentUser,
    db: DB,
    action: Annotated[str, Form()],
    key: Annotated[str, Form()] = "",
):
    """One edit: up, down, top, hide, show, resize or reset. HTMX gets the widgets back."""
    profile = await profile_service.get_or_create_profile(db, user)
    try:
        items = dashboard_service.apply(dashboard_service.layout_of(profile), action, key)
    except dashboard_service.LayoutError as exc:
        return Response(exc.message, status_code=exc.status_code)
    await dashboard_service.save(db, user, items)
    if not is_htmx(request):
        return RedirectResponse("/dashboard?edit=1", status_code=303)
    ctx = await _dashboard_context(request, db, user, edit=True)
    return templates.TemplateResponse(request, "dashboard/_widgets.html", ctx)


@router.post("/dashboard/layout/order", status_code=204)
async def dashboard_order(user: CurrentUser, db: DB, body: LayoutOrder) -> Response:
    """Drag and drop: save the new order of the shown widgets."""
    profile = await profile_service.get_or_create_profile(db, user)
    items = dashboard_service.reorder(dashboard_service.layout_of(profile), body.order)
    await dashboard_service.save(db, user, items)
    return Response(status_code=204)


# ---------- Profile ----------
async def _profile_context(request: Request, user, db) -> dict:
    return {
        "user": user,
        "docs": {d.id: d for d in await documents.list_documents(db, user)},
        "profile": await profile_service.get_or_create_profile(db, user),
        "certificates": await profile_service.list_certificates(db, user),
        "experiences": await profile_service.list_experiences(db, user),
        "projects": await profile_service.list_projects(db, user),
        "statuses": list(UserStatus),
        "budgets": list(Budget),
        "experience_kinds": list(ExperienceKind),
        "roles": await taxonomy_service.all_roles(db),
    }


@router.get("/profile", response_class=HTMLResponse)
async def profile_view(request: Request, user: CurrentUser, db: DB):
    ctx = await _profile_context(request, user, db)
    return templates.TemplateResponse(request, "profile/view.html", ctx)


@router.get("/profile/edit", response_class=HTMLResponse)
async def profile_edit(request: Request, user: CurrentUser, db: DB):
    ctx = await _profile_context(request, user, db)
    ctx["errors"] = []
    return templates.TemplateResponse(request, "profile/edit.html", ctx)


@router.post("/profile/edit", response_class=HTMLResponse)
async def profile_edit_submit(request: Request, user: CurrentUser, db: DB):
    form = dict(await request.form())
    try:
        data = ProfileUpdate(**form)
    except ValidationError as exc:
        ctx = await _profile_context(request, user, db)
        ctx["errors"] = _errors(exc)
        ctx["form"] = form
        template = "profile/_edit_form.html" if is_htmx(request) else "profile/edit.html"
        return templates.TemplateResponse(request, template, ctx, status_code=422)
    await profile_service.update_profile(db, user, data)
    if is_htmx(request):
        return Response(status_code=204, headers={"HX-Redirect": "/profile"})
    return RedirectResponse("/profile", status_code=303)


# ----- Background items: each POST/DELETE returns the refreshed list partial -----
def _split_upload(form: Any) -> tuple[dict[str, Any], UploadFile | None]:
    """Form fields without the file, and the uploaded file if one was chosen."""
    upload = form.get("file")
    fields = {k: v for k, v in form.items() if k != "file"}
    return fields, upload if isinstance(upload, UploadFile) and upload.filename else None


async def _attach_upload(
    db, user, kind: attachments.Kind, obj_id: str, upload: UploadFile | None
) -> list[str]:
    if upload is None:
        return []
    try:
        await attachments.attach(db, user, kind, obj_id, upload.filename or "", await upload.read())
    except attachments.AttachmentError as exc:
        return [f"file: {exc.message}"]
    return []


@router.post("/profile/certificates", response_class=HTMLResponse)
async def add_certificate(request: Request, user: CurrentUser, db: DB):
    fields, upload = _split_upload(await request.form())
    errors: list[str] = []
    try:
        cert = await profile_service.add_certificate(db, user, CertificateIn(**fields))
        errors = await _attach_upload(db, user, "certificate", cert.id, upload)
    except ValidationError as exc:
        errors = _errors(exc)
    return await _list_partial(request, user, db, "certificates", errors)


async def _file_edit(
    request: Request, user, db, kind: attachments.Kind, obj_id: str, remove: bool = False
):
    block = f"{kind}s"
    if remove:
        try:
            await attachments.detach(db, user, kind, obj_id)
        except attachments.AttachmentError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
        return await _list_partial(request, user, db, block)
    _, upload = _split_upload(await request.form())
    if upload is None:
        return await _list_partial(request, user, db, block, ["file: Choose a file to upload."])
    try:
        await attachments.attach(db, user, kind, obj_id, upload.filename or "", await upload.read())
    except attachments.AttachmentError as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=404, detail=exc.message) from exc
        return await _list_partial(request, user, db, block, [f"file: {exc.message}"])
    return await _list_partial(request, user, db, block)


@router.post("/profile/certificates/{cert_id}/file", response_class=HTMLResponse)
async def certificate_file(cert_id: str, request: Request, user: CurrentUser, db: DB):
    return await _file_edit(request, user, db, "certificate", cert_id)


@router.delete("/profile/certificates/{cert_id}/file", response_class=HTMLResponse)
async def certificate_file_remove(cert_id: str, request: Request, user: CurrentUser, db: DB):
    return await _file_edit(request, user, db, "certificate", cert_id, remove=True)


@router.post("/profile/projects/{project_id}/file", response_class=HTMLResponse)
async def project_file(project_id: str, request: Request, user: CurrentUser, db: DB):
    return await _file_edit(request, user, db, "project", project_id)


@router.delete("/profile/projects/{project_id}/file", response_class=HTMLResponse)
async def project_file_remove(project_id: str, request: Request, user: CurrentUser, db: DB):
    return await _file_edit(request, user, db, "project", project_id, remove=True)


@router.delete("/profile/certificates/{cert_id}", response_class=HTMLResponse)
async def remove_certificate(cert_id: str, request: Request, user: CurrentUser, db: DB):
    await profile_service.delete_certificate(db, user, cert_id)
    return await _list_partial(request, user, db, "certificates")


@router.post("/profile/experiences", response_class=HTMLResponse)
async def add_experience(request: Request, user: CurrentUser, db: DB):
    form = dict(await request.form())
    errors: list[str] = []
    try:
        await profile_service.add_experience(db, user, ExperienceIn(**form))
    except ValidationError as exc:
        errors = _errors(exc)
    return await _list_partial(request, user, db, "experiences", errors)


@router.delete("/profile/experiences/{exp_id}", response_class=HTMLResponse)
async def remove_experience(exp_id: str, request: Request, user: CurrentUser, db: DB):
    await profile_service.delete_experience(db, user, exp_id)
    return await _list_partial(request, user, db, "experiences")


@router.post("/profile/projects", response_class=HTMLResponse)
async def add_project(request: Request, user: CurrentUser, db: DB):
    fields, upload = _split_upload(await request.form())
    errors: list[str] = []
    try:
        proj = await profile_service.add_project(db, user, ProjectIn(**fields))
        errors = await _attach_upload(db, user, "project", proj.id, upload)
    except ValidationError as exc:
        errors = _errors(exc)
    return await _list_partial(request, user, db, "projects", errors)


@router.delete("/profile/projects/{project_id}", response_class=HTMLResponse)
async def remove_project(project_id: str, request: Request, user: CurrentUser, db: DB):
    await profile_service.delete_project(db, user, project_id)
    return await _list_partial(request, user, db, "projects")


async def _list_partial(request, user, db, kind: str, errors: list[str] | None = None):
    ctx = await _profile_context(request, user, db)
    ctx["errors"] = errors or []
    status = 422 if errors else 200
    if is_htmx(request):
        return templates.TemplateResponse(request, f"profile/_{kind}.html", ctx, status_code=status)
    return RedirectResponse("/profile", status_code=303)


# ---------- Settings ----------
@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, user: CurrentUser, db: DB):
    await db.refresh(user, ["oauth_accounts"])
    return templates.TemplateResponse(
        request,
        "settings/index.html",
        {
            "user": user,
            "linked": {a.provider: a for a in user.oauth_accounts},
            "providers": {p: oauth_mod.provider_enabled(p) for p in oauth_mod.SUPPORTED_PROVIDERS},
            "message": None,
            "error": None,
        },
    )


@router.post("/settings/password", response_class=HTMLResponse)
async def settings_password(
    request: Request,
    user: CurrentUser,
    db: DB,
    new_password: Annotated[str, Form()],
    current_password: Annotated[str | None, Form()] = None,
):
    message = error = None
    if len(new_password) < 8:
        error = "New password must be at least 8 characters."
    else:
        try:
            await auth_service.change_password(db, user, current_password, new_password)
            message = "Password updated."
        except AuthError as exc:
            error = exc.message
    return templates.TemplateResponse(
        request,
        "settings/_password_form.html",
        {"user": user, "message": message, "error": error},
        status_code=200 if message else 400,
    )


@router.delete("/settings/oauth/{provider}", response_class=HTMLResponse)
async def settings_unlink(provider: str, request: Request, user: CurrentUser, db: DB):
    try:
        await auth_service.unlink_oauth_account(db, user, provider)
        error = None
    except AuthError as exc:
        error = exc.message
    await db.refresh(user, ["oauth_accounts"])
    return templates.TemplateResponse(
        request,
        "settings/_connected.html",
        {
            "user": user,
            "linked": {a.provider: a for a in user.oauth_accounts},
            "providers": {p: oauth_mod.provider_enabled(p) for p in oauth_mod.SUPPORTED_PROVIDERS},
            "error": error,
        },
    )


@router.delete("/settings/account")
async def settings_delete_account(request: Request, user: CurrentUser, db: DB):
    await auth_service.delete_user_data(db, user, request)
    response = Response(status_code=204, headers={"HX-Redirect": "/?deleted=1"})
    clear_auth_cookies(response)
    return response
