"""Password hashing and JWT helpers.

- Passwords: bcrypt (cost 12).
- Tokens: HS256 JWTs with a `typ` claim ("access" | "refresh") and a `jti`.
  Tokens live in httpOnly cookies (`set_auth_cookies`). The access cookie is short-lived; when
  it has expired, a valid refresh cookie quietly signs the person back in and both cookies are
  renewed (see `app/core/deps.py` and the renewal middleware in `app/main.py`), so someone who
  visits at least once every REFRESH_TOKEN_DAYS stays logged in.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt
from starlette.responses import Response

from app.core.config import get_settings

TokenType = Literal["access", "refresh"]

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"


# ---------- Passwords ----------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# ---------- JWT ----------
def create_token(
    subject: str, token_type: TokenType, expires_delta: timedelta | None = None
) -> str:
    settings = get_settings()
    if expires_delta is None:
        expires_delta = (
            timedelta(minutes=settings.access_token_minutes)
            if token_type == "access"
            else timedelta(days=settings.refresh_token_days)
        )
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "typ": token_type,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def decode_token(token: str, expected_type: TokenType) -> dict[str, Any] | None:
    """Return the payload if the token is valid and of the expected type, else None."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != expected_type or not payload.get("sub"):
        return None
    return payload


# ---------- Cookies ----------
def set_auth_cookies(response: Response, user_id: str) -> None:
    """Issue a fresh access + refresh pair (httpOnly, SameSite=Lax, Secure in production)."""
    settings = get_settings()
    common: dict[str, Any] = {
        "httponly": True,
        "samesite": "lax",
        "secure": settings.cookies_secure,
        "path": "/",
    }
    response.set_cookie(
        ACCESS_COOKIE,
        create_token(user_id, "access"),
        max_age=settings.access_token_minutes * 60,
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        create_token(user_id, "refresh"),
        max_age=settings.refresh_token_days * 86400,
        **common,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")


def sets_auth_cookie(response: Response) -> bool:
    """Whether the response already sets or deletes the access cookie (login, logout, delete)."""
    prefix = f"{ACCESS_COOKIE}=".encode()
    return any(k == b"set-cookie" and v.startswith(prefix) for k, v in response.raw_headers)
