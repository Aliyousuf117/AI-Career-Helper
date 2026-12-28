"""FastAPI dependencies: database session and current-user resolution.

Two flavours of "who is logged in":
- `current_user_optional` -> User | None (used by public pages to show nav state)
- `current_user_required` -> User, or 401 for `/api/...` paths, or a redirect to
  `/login?next=...` for HTML pages.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import ACCESS_COOKIE, REFRESH_COOKIE, decode_token
from app.models import User
from app.services.auth_service import get_user_by_id

DB = Annotated[AsyncSession, Depends(get_db)]


class LoginRedirect(Exception):
    """Raised for HTML routes; converted to a 302 by the handler in `main.py`."""

    def __init__(self, next_path: str) -> None:
        self.next_path = next_path

    def response(self) -> RedirectResponse:
        return RedirectResponse(url=f"/login?next={self.next_path}", status_code=302)


RENEW_STATE = "renew_login_for"


async def current_user_optional(request: Request, db: DB) -> User | None:
    """The logged-in user, from the access cookie or, once it has expired, the refresh cookie.

    Signing in with the refresh cookie marks the request so the middleware in `main.py`
    issues a fresh pair of cookies: active people stay logged in without seeing a login page.
    """
    access = request.cookies.get(ACCESS_COOKIE)
    payload = decode_token(access, "access") if access else None
    renewed = False
    if payload is None:
        refresh = request.cookies.get(REFRESH_COOKIE)
        payload = decode_token(refresh, "refresh") if refresh else None
        renewed = payload is not None
    if payload is None:
        return None
    user = await get_user_by_id(db, payload["sub"])
    if user is None or not user.is_active:
        return None
    if renewed:
        setattr(request.state, RENEW_STATE, user.id)
    return user


async def current_user_required(
    request: Request, user: Annotated[User | None, Depends(current_user_optional)]
) -> User:
    if user is not None:
        return user
    if request.url.path.startswith("/api/"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    # HTMX requests can't follow a 302 to a full page nicely; tell HTMX to redirect.
    if request.headers.get("HX-Request") == "true":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
            headers={"HX-Redirect": "/login"},
        )
    raise LoginRedirect(request.url.path)


CurrentUser = Annotated[User, Depends(current_user_required)]


CAREER_CLOSED = "This part of the Career section is in future development."


class CareerClosed(Exception):
    """A closed Career page was opened; `main.py` shows the message for its part instead."""

    def __init__(self, part: str) -> None:
        super().__init__(part)
        self.part = part


def career_part(part: str) -> Callable[..., Awaitable[None]]:
    """Router-level guard: nothing in a Career part runs while that part is in development."""

    async def guard(request: Request, _: CurrentUser) -> None:
        settings = get_settings()
        if part in settings.career_parts_open:
            return
        if part not in settings.career_parts_listed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
        if request.url.path.startswith("/api/"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=CAREER_CLOSED)
        raise CareerClosed(part)

    return guard


async def coach_open(_: CurrentUser) -> None:
    if not get_settings().coach_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


OptionalUser = Annotated[User | None, Depends(current_user_optional)]
