"""OAuth 2.0 / OpenID Connect sign-in with Google, via Authlib.

The provider is registered only when its credentials exist in settings, so the app runs
fine without them (the sign-in button is hidden in production, greyed out in development).

Google scopes are *incremental*: sign-in asks only for identity. Calendar and Gmail scopes
are requested later (Phases 5 and 9) through `google_extra_scopes`.
"""

from __future__ import annotations

from typing import Any

from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request

from app.core.config import get_settings

GOOGLE_METADATA = "https://accounts.google.com/.well-known/openid-configuration"

GOOGLE_BASE_SCOPES = "openid email profile"
GOOGLE_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
GOOGLE_GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"

oauth = OAuth()
_settings = get_settings()

if _settings.google_enabled:
    oauth.register(
        name="google",
        client_id=_settings.google_client_id,
        client_secret=_settings.google_client_secret,
        server_metadata_url=GOOGLE_METADATA,
        client_kwargs={"scope": GOOGLE_BASE_SCOPES},
    )

SUPPORTED_PROVIDERS = ("google",)
PROVIDER_LABELS = {"google": "Google"}


class IdentityError(Exception):
    """The provider's answer can't be trusted as a sign-in (shown as a failed sign-in)."""


def provider_enabled(name: str) -> bool:
    return name in SUPPORTED_PROVIDERS and getattr(oauth, name, None) is not None


def google_extra_scopes(calendar: bool = False, gmail: bool = False) -> str:
    """Build the scope string for an incremental Google authorisation."""
    scopes = [GOOGLE_BASE_SCOPES]
    if calendar:
        scopes.append(GOOGLE_CALENDAR_SCOPE)
    if gmail:
        scopes.append(GOOGLE_GMAIL_SEND_SCOPE)
    return " ".join(scopes)


def provider_label(name: str) -> str:
    return PROVIDER_LABELS.get(name, name.title())


async def fetch_identity(provider: str, request: Request) -> tuple[dict, dict[str, Any]]:
    """Finish the callback: exchange the code, check the ID token, read the identity."""
    client = getattr(oauth, provider)
    token = await client.authorize_access_token(request)
    claims = dict(token.get("userinfo") or {})
    if not claims.get("email"):  # the ID token normally carries it; ask userinfo if not
        info = dict(await client.userinfo(token=token))
        if claims.get("sub") and str(info.get("sub")) != str(claims["sub"]):
            raise IdentityError("userinfo belongs to a different user than the ID token")
        claims = {**claims, **info}
    return dict(token), extract_identity(provider, {"userinfo": claims})


def extract_identity(provider: str, token: dict) -> dict[str, Any]:
    """Normalise the OIDC `userinfo` claims into a provider-agnostic dict."""
    info = token.get("userinfo") or {}
    name = info.get("name") or " ".join(
        p for p in (info.get("given_name"), info.get("family_name")) if p
    )
    verified = info.get("email_verified")
    return {
        "provider_user_id": str(info.get("sub") or ""),
        "email": (info.get("email") or "").lower() or None,
        # Some providers send the flag as the string "true".
        "email_verified": verified is True or str(verified).lower() == "true",
        "display_name": name or None,
        "picture_url": info.get("picture"),
    }
