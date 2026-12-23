"""Google / LinkedIn sign-in, and every new account starting from zero."""

from __future__ import annotations

import json
from base64 import b64encode

import pytest
from itsdangerous import TimestampSigner
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.templating import templates
from app.integrations import oauth as oauth_mod
from app.models import (
    Certificate,
    Experience,
    JobMatch,
    OAuthAccount,
    Project,
    Roadmap,
    User,
    UserSkill,
)
from tests.conftest import register


async def _count(db, model) -> int:
    return int((await db.execute(select(func.count()).select_from(model))).scalar_one())


async def _assert_zero_state(client, db) -> None:
    """A new account has nothing but its name and email."""
    for model in (UserSkill, Certificate, Experience, Project, Roadmap, JobMatch):
        assert await _count(db, model) == 0, model.__name__
    page = await client.get("/dashboard")
    assert page.status_code == 200
    text = page.text
    assert "Status not set" in text
    assert ">0%<" in text  # profile completeness
    assert "0/4" in text  # coach onboarding steps
    assert "Start with the coach" in text
    assert "Build my roadmap" in text  # no roadmap yet


def _session_cookie(data: dict) -> str:
    """A signed session cookie, as Starlette's SessionMiddleware writes it."""
    payload = b64encode(json.dumps(data).encode())
    return TimestampSigner(get_settings().secret_key).sign(payload).decode()


# ---------------------------------------------------------------- zero start
async def test_email_signup_starts_from_zero(client, db):
    resp = await register(client)
    assert resp.status_code == 201
    await _assert_zero_state(client, db)


async def test_second_account_does_not_see_the_first(client, db):
    await register(client, email="first@example.com")
    profile = await client.post(
        "/profile/edit",
        data={"status": "job_seeker", "target_role": "Data analyst", "weekly_hours": "6"},
    )
    assert profile.status_code in (200, 303)
    await client.post("/api/v1/auth/logout")
    client.cookies.clear()

    await register(client, email="second@example.com")
    await _assert_zero_state(client, db)
    assert "Data analyst" not in (await client.get("/dashboard")).text


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/auth/login", "form"),
        ("post", "/api/v1/auth/login", "json"),
        ("post", "/auth/logout", None),
    ],
)
async def test_session_is_emptied_on_sign_in_and_out(client, method, path, body):
    await register(client, email="next@example.com")
    client.cookies.clear()
    # Page state left in the browser by the previous person.
    state = _session_cookie({"jobs_summary": {"kept": 9}, "flash": "x"})
    client.cookies.set("ach_session", state, domain="test.local")
    creds = {"email": "next@example.com", "password": "s3cret-pass"}
    kwargs = {"data": creds} if body == "form" else {"json": creds} if body == "json" else {}
    resp = await getattr(client, method)(path, **kwargs)
    assert resp.status_code in (200, 303)
    assert client.cookies.get("ach_session") is None


# ---------------------------------------------------------------- OAuth sign-in
@pytest.fixture
def fake_provider(monkeypatch):
    """Google/LinkedIn as configured, answering with `identity`."""
    identity: dict = {
        "provider_user_id": "g-123",
        "email": "lina@example.com",
        "email_verified": True,
        "display_name": "Lina Saleh",
        "picture_url": "https://example.com/p.png",
    }

    async def fetch(provider, request):
        return {"access_token": "at", "expires_at": 4_000_000_000, "scope": "openid"}, dict(
            identity
        )

    monkeypatch.setattr(oauth_mod, "provider_enabled", lambda name: True)
    monkeypatch.setattr(oauth_mod, "fetch_identity", fetch)
    return identity


async def _callback(client, provider="google"):
    return await client.get(f"/auth/{provider}/callback?code=c&state=s")


async def test_oauth_signup_starts_from_zero(client, db, fake_provider):
    resp = await _callback(client)
    assert resp.status_code == 303 and resp.headers["location"] == "/dashboard"
    user = (await db.execute(select(User))).scalar_one()
    assert (user.email, user.full_name, user.password_hash) == (
        "lina@example.com",
        "Lina Saleh",
        None,
    )
    await _assert_zero_state(client, db)

    # Signing in again finds the same account.
    client.cookies.clear()
    assert (await _callback(client)).status_code == 303
    assert await _count(db, User) == 1
    assert await _count(db, OAuthAccount) == 1


@pytest.mark.parametrize("provider", ["google", "linkedin"])
async def test_unverified_email_is_refused(client, db, fake_provider, provider):
    fake_provider["email_verified"] = False
    resp = await _callback(client, provider)
    assert resp.status_code == 400
    assert "did not share a verified email" in resp.text
    assert await _count(db, User) == 0


async def test_unverified_email_never_takes_over_an_account(client, db, fake_provider):
    await register(client, email="lina@example.com")
    client.cookies.clear()
    fake_provider["email_verified"] = False
    assert (await _callback(client)).status_code == 400
    assert await _count(db, OAuthAccount) == 0


async def test_verified_email_links_the_existing_account(client, db, fake_provider):
    await register(client, email="lina@example.com")
    client.cookies.clear()
    assert (await _callback(client, "linkedin")).status_code == 303
    assert await _count(db, User) == 1
    account = (await db.execute(select(OAuthAccount))).scalar_one()
    assert account.provider == "linkedin"


async def test_identity_of_another_user_cannot_be_linked(client, db, fake_provider):
    assert (await _callback(client)).status_code == 303  # Lina's Google account
    client.cookies.clear()
    await register(client, email="omar@example.com")  # Omar is logged in
    resp = await _callback(client)
    assert resp.status_code == 409
    assert "already linked to another user" in resp.text
    me = await client.get("/api/v1/auth/me")
    assert me.json()["email"] == "omar@example.com"  # still Omar, not switched to Lina


async def test_failed_provider_exchange_shows_error(client, db, monkeypatch):
    async def broken(provider, request):
        raise oauth_mod.IdentityError("bad")

    monkeypatch.setattr(oauth_mod, "provider_enabled", lambda name: True)
    monkeypatch.setattr(oauth_mod, "fetch_identity", broken)
    resp = await _callback(client, "linkedin")
    assert resp.status_code == 400 and "LinkedIn sign-in failed." in resp.text
    assert await _count(db, User) == 0


# ---------------------------------------------------------------- provider details
class _FakeClient:
    def __init__(self, id_claims: dict, userinfo: dict) -> None:
        self.id_claims, self.info, self.kwargs = id_claims, userinfo, {}

    async def authorize_access_token(self, request, **kwargs):
        self.kwargs = kwargs
        return {"access_token": "at", "userinfo": dict(self.id_claims)}

    async def userinfo(self, token):
        return dict(self.info)


async def test_linkedin_identity_comes_from_userinfo(monkeypatch):
    fake = _FakeClient(
        {"sub": "li-9", "iss": "https://www.linkedin.com/oauth"},
        {"sub": "li-9", "email": "Ali@Example.com", "email_verified": True, "name": "Ali"},
    )
    monkeypatch.setattr(oauth_mod.oauth, "linkedin", fake, raising=False)
    token, identity = await oauth_mod.fetch_identity("linkedin", request=None)
    assert fake.kwargs["claims_cls"] is oauth_mod._LinkedInIDToken
    assert fake.kwargs["claims_options"]["iss"]["values"] == oauth_mod.LINKEDIN_ISSUERS
    assert identity == {
        "provider_user_id": "li-9",
        "email": "ali@example.com",
        "email_verified": True,
        "display_name": "Ali",
        "picture_url": None,
    }
    assert token["access_token"] == "at"


async def test_userinfo_for_another_subject_is_rejected(monkeypatch):
    fake = _FakeClient({"sub": "li-9"}, {"sub": "someone-else", "email": "x@example.com"})
    monkeypatch.setattr(oauth_mod.oauth, "linkedin", fake, raising=False)
    with pytest.raises(oauth_mod.IdentityError):
        await oauth_mod.fetch_identity("linkedin", request=None)


async def test_google_uses_its_id_token_claims(monkeypatch):
    claims = {"sub": "g-1", "email": "a@example.com", "email_verified": "true", "name": "A"}
    fake = _FakeClient(claims, {"sub": "WRONG"})
    monkeypatch.setattr(oauth_mod.oauth, "google", fake, raising=False)
    _, identity = await oauth_mod.fetch_identity("google", request=None)
    assert fake.kwargs == {}  # Google keeps the default nonce check
    assert identity["email_verified"] is True and identity["provider_user_id"] == "g-1"


def test_linkedin_nonce_optional_but_must_match_when_present():
    params = {"nonce": "n-1", "client_id": "cid"}
    oauth_mod._LinkedInIDToken({"sub": "x"}, {}, None, params).validate_nonce()
    oauth_mod._LinkedInIDToken({"nonce": "n-1"}, {}, None, params).validate_nonce()
    with pytest.raises(Exception, match="nonce"):
        oauth_mod._LinkedInIDToken({"nonce": "other"}, {}, None, params).validate_nonce()


# ---------------------------------------------------------------- buttons
def _with_settings(monkeypatch, **changes):
    monkeypatch.setitem(
        templates.env.globals, "settings", get_settings().model_copy(update=changes)
    )


async def test_buttons_link_to_configured_providers(client, monkeypatch):
    _with_settings(
        monkeypatch,
        app_env="production",
        google_client_id="id",
        google_client_secret="secret",
    )
    page = (await client.get("/login")).text
    assert 'href="/auth/google/login"' in page and "Continue with Google" in page
    assert "LinkedIn" not in page  # not configured: left out in production


async def test_no_buttons_in_production_without_keys(client, monkeypatch):
    _with_settings(monkeypatch, app_env="production")
    page = (await client.get("/register")).text
    assert "or continue with" not in page and "not configured" not in page


async def test_development_shows_what_to_configure(client):
    page = (await client.get("/login")).text
    assert "Google (not configured)" in page and "LinkedIn (not configured)" in page
