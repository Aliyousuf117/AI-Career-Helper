"""OAuth 2.0 / OpenID Connect clients (LinkedIn, Google) via Authlib.

Providers are registered only when their credentials exist in settings, so the
app runs fine without them (the sign-in buttons render as "not configured").

Google scopes are *incremental*: sign-in asks only for identity. Calendar and
Gmail scopes are requested later (Phases 5 and 9) through `google_extra_scopes`.

LinkedIn's ID token carries only iss/sub/aud/iat/exp (no email or name), so its
identity always comes from the userinfo endpoint, matched to the ID token's `sub`.
"""

from __future__ import annotations

from typing import Any

from authlib.integrations.starlette_client import OAuth
from authlib.oidc.core import CodeIDToken
from starlette.requests import Request

from app.core.config import get_settings

LINKEDIN_METADATA = "https://www.linkedin.com/oauth/.well-known/openid-configuration"
GOOGLE_METADATA = "https://accounts.google.com/.well-known/openid-configuration"

GOOGLE_BASE_SCOPES = "openid email profile"
GOOGLE_CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
GOOGLE_GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"

oauth = OAuth()
_settings = get_settings()

if _settings.linkedin_enabled:
    oauth.register(
        name="linkedin",
        client_id=_settings.linkedin_client_id,
        client_secret=_settings.linkedin_client_secret,
        server_metadata_url=LINKEDIN_METADATA,
        client_kwargs={
            "scope": "openid profile email",
            # LinkedIn expects client credentials in the POST body, not Basic auth.
            "token_endpoint_auth_method": "client_secret_post",
        },
    )

if _settings.google_enabled:
    oauth.register(
        name="google",
        client_id=_settings.google_client_id,
        client_secret=_settings.google_client_secret,
        server_metadata_url=GOOGLE_METADATA,
        client_kwargs={"scope": GOOGLE_BASE_SCOPES},
    )

SUPPORTED_PROVIDERS = ("linkedin", "google")
PROVIDER_LABELS = {"linkedin": "LinkedIn", "google": "Google"}
# LinkedIn's discovery document says the first; its documentation says the second.
LINKEDIN_ISSUERS = ["https://www.linkedin.com/oauth", "https://www.linkedin.com"]


class IdentityError(Exception):
    """The provider's answer can't be trusted as a sign-in (shown as a failed sign-in)."""


class _LinkedInIDToken(CodeIDToken):
    """LinkedIn doesn't document a `nonce` claim in its ID token.

    OpenID Connect makes the nonce optional for the code flow, where the token comes
    straight from the token endpoint (with the client secret, after the `state` check).
    The signature, issuer, audience and expiry are still checked, and a nonce that is
    present must still match.
    """

    def validate_nonce(self) -> None:
        if "nonce" in self:
            super().validate_nonce()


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
    kwargs: dict[str, Any] = {}
    if provider == "linkedin":
        kwargs = {
            "claims_cls": _LinkedInIDToken,
            "claims_options": {"iss": {"values": LINKEDIN_ISSUERS}},
        }
    token = await client.authorize_access_token(request, **kwargs)
    claims = dict(token.get("userinfo") or {})
    if provider == "linkedin" or not claims.get("email"):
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
