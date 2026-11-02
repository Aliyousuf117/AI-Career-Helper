"""Phase 5: workshop auto-registration rules and the confirm-before-submit flow."""

from __future__ import annotations

import os
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from sqlalchemy import select

from app.integrations import registration as reg_int
from app.integrations.registration import (
    FormField,
    FormSnapshot,
    RegistrationError,
    SubmitResult,
    blockers_for,
    check_values,
    fingerprint,
    looks_confirmed,
    plan_values,
)
from app.models import (
    ApprovalRequest,
    ApprovalStatus,
    Registration,
    RegistrationStatus,
    Resource,
    User,
)
from app.services import registration as reg_service


def F(key, type_="text", name="", label="", required=False, autocomplete="", options=None):
    return FormField(key, "input", type_, name, label, required, autocomplete, options or [])


FIELDS = [
    F("f0", "email", "email", "Email address", True),
    F("f1", "text", "fname", "First name", True),
    F("f2", "text", "lname", "Last name", False),
    F("f3", "tel", "phone", "Phone", False),
    F("f4", "text", "company", "Company", True),
    F("f5", "checkbox", "news", "Send me the newsletter"),
    F("f6", "checkbox", "terms", "I agree to the code of conduct", True),
]
PERSON = {
    "email": "sara@example.com",
    "full_name": "Sara Ali",
    "first_name": "Sara",
    "last_name": "Ali",
    "phone": "+968 9000 0000",
    "organization": "",
    "job_title": "",
    "city": "Muscat",
    "country": "Oman",
}


def snap(fields=FIELDS, host="events.example.org", blockers=None):
    s = FormSnapshot("https://events.example.org/python", host, fields, blockers or [])
    s.fingerprint = fingerprint(fields, host)
    return s


# ---------------------------------------------------------------- pure rules
def test_values_use_profile_only_where_needed():
    rows = {r["key"]: r for r in plan_values(snap(), PERSON)}
    assert rows["f0"]["value"] == "sara@example.com" and rows["f1"]["value"] == "Sara"
    assert rows["f2"]["value"] == "Ali"  # names are always filled
    assert rows["f3"]["value"] == ""  # optional phone is not shared by default
    assert rows["f4"]["value"] == "" and rows["f4"]["source"] == "you"  # unknown: the user types it
    assert rows["f5"]["source"].startswith("marketing")
    assert rows["f6"]["source"] == "needs your tick"


def test_blockers_stop_risky_forms():
    assert blockers_for(FIELDS, []) == []
    assert any(
        "password" in b for b in blockers_for(FIELDS + [F("p", "password", "pw", "Password")], [])
    )
    assert any(
        "payment" in b for b in blockers_for(FIELDS + [F("c", "text", "cc", "Card number")], [])
    )
    assert any("email" in b for b in blockers_for([F("x", "text", "q", "Search")], []))
    assert blockers_for(FIELDS, ["CAPTCHA"]) == ["CAPTCHA"]


def test_check_values_requires_explicit_ticks_and_valid_options():
    s = snap(
        FIELDS
        + [F("f7", "select", "track", "Track", True, options=[{"value": "py", "text": "Python"}])]
    )
    problems = check_values(s, {"f0": "a@b.c", "f1": "Sara", "f4": "", "f7": "java"}, set())
    text = " ".join(problems)
    assert "Company" in text and "code of conduct" in text and "listed options" in text
    assert check_values(s, {"f0": "a@b.c", "f1": "Sara", "f4": "ILT", "f7": "py"}, {"f6"}) == []


def test_fingerprint_changes_with_fields_or_destination():
    base = fingerprint(FIELDS, "events.example.org")
    assert fingerprint(list(reversed(FIELDS)), "events.example.org") == base
    assert fingerprint(FIELDS + [F("f9", "text", "extra", "Extra")], "events.example.org") != base
    assert fingerprint(FIELDS, "collector.evil.example") != base


def test_success_detection():
    assert looks_confirmed("Thank you! You're registered for the workshop.")
    assert looks_confirmed("Registration confirmed. Check your inbox.")
    assert not looks_confirmed("Please fill in all required fields.")


# ---------------------------------------------------------------- flow with a fake browser
class FakeDriver:
    def __init__(self, snapshot=None, result=None, error=None):
        self.snapshot = snapshot or snap()
        self.result = result or SubmitResult(
            True, True, "https://events.example.org/thanks", "The site confirmed your registration."
        )
        self.error = error
        self.submitted = []

    async def inspect(self, url):
        return self.snapshot

    async def submit(self, url, fp, values):
        if self.error:
            raise RegistrationError(self.error)
        self.submitted.append((url, fp, values))
        return self.result


@pytest.fixture
def driver(monkeypatch):
    d = FakeDriver()
    monkeypatch.setattr(reg_service, "driver_factory", lambda: d)
    return d


async def add_workshop(db):
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    r = Resource(
        user_id=user.id,
        kind="workshop",
        title="Python workshop",
        url="https://events.example.org/python",
        status="selected",
        event_start=datetime.now(UTC) + timedelta(days=5),
        raw={},
    )
    db.add(r)
    await db.commit()
    return r.id


async def preview(client, rid):
    resp = await client.post(f"/schedule/workshops/{rid}/register")
    assert resp.status_code == 303 and resp.headers["location"].startswith("/registrations/"), (
        resp.headers
    )
    return resp.headers["location"].rsplit("/", 1)[1]


GOOD = {
    "f0": "sara@example.com",
    "f1": "Sara",
    "f2": "Ali",
    "f3": "",
    "f4": "ILT",
    "tick": "f6",
    "confirm": "yes",
}


async def test_preview_then_confirm_submits_exactly_once(auth_client, db, driver):
    rid = await add_workshop(db)
    reg_id = await preview(auth_client, rid)
    page = await auth_client.get(f"/registrations/{reg_id}")
    assert "Your details will be sent to" in page.text and "events.example.org" in page.text
    assert not driver.submitted

    # Without the final confirmation box nothing is sent.
    resp = await auth_client.post(f"/registrations/{reg_id}/confirm", data={**GOOD, "confirm": ""})
    assert resp.status_code == 422 and not driver.submitted
    # Missing required value: shown, nothing sent.
    resp = await auth_client.post(f"/registrations/{reg_id}/confirm", data={**GOOD, "f4": ""})
    assert resp.status_code == 422 and "Company" in resp.text and not driver.submitted

    resp = await auth_client.post(f"/registrations/{reg_id}/confirm", data=GOOD)
    assert resp.status_code == 303
    assert len(driver.submitted) == 1
    _, fp, values = driver.submitted[0]
    assert fp == driver.snapshot.fingerprint
    assert values == {
        "f0": "sara@example.com",
        "f1": "Sara",
        "f2": "Ali",
        "f3": "",
        "f4": "ILT",
        "f5": "",
        "f6": "on",
    }

    db.expire_all()
    reg = await db.get(Registration, reg_id)
    assert reg.status == RegistrationStatus.SUBMITTED and reg.result["confirmed"] is True
    approval = await db.get(ApprovalRequest, reg.approval_id)
    assert approval.status == ApprovalStatus.EXECUTED and approval.payload["values"]["f4"] == "ILT"
    assert "confirmed your registration" in (await auth_client.get(f"/registrations/{reg_id}")).text

    # A second confirm can't submit again.
    again = await auth_client.post(f"/registrations/{reg_id}/confirm", data=GOOD)
    assert again.status_code == 409 and len(driver.submitted) == 1


async def test_changed_form_fails_safely(auth_client, db, driver):
    driver.error = "The registration form changed since you approved it, so nothing was sent."
    rid = await add_workshop(db)
    reg_id = await preview(auth_client, rid)
    await auth_client.post(f"/registrations/{reg_id}/confirm", data=GOOD)
    db.expire_all()
    reg = await db.get(Registration, reg_id)
    assert reg.status == RegistrationStatus.FAILED and "nothing was sent" in reg.error
    assert (await db.get(ApprovalRequest, reg.approval_id)).status == ApprovalStatus.FAILED
    assert (
        "Register on the event page yourself"
        in (await auth_client.get(f"/registrations/{reg_id}")).text
    )


async def test_unconfirmed_submission_is_reported_honestly(auth_client, db, driver):
    driver.result = SubmitResult(
        True,
        False,
        "https://events.example.org/python",
        "The form was sent, but the page didn't clearly confirm it.",
    )
    rid = await add_workshop(db)
    reg_id = await preview(auth_client, rid)
    await auth_client.post(f"/registrations/{reg_id}/confirm", data=GOOD)
    page = await auth_client.get(f"/registrations/{reg_id}")
    assert "clearly confirm it" in page.text


async def test_blocked_forms_get_no_approval(auth_client, db, driver):
    driver.snapshot = snap(blockers=["The page uses a CAPTCHA, which only a person should solve."])
    rid = await add_workshop(db)
    reg_id = await preview(auth_client, rid)
    page = await auth_client.get(f"/registrations/{reg_id}")
    assert "We can't register you automatically" in page.text and "CAPTCHA" in page.text
    assert (await db.get(Registration, reg_id)).approval_id is None
    resp = await auth_client.post(f"/registrations/{reg_id}/confirm", data=GOOD)
    assert resp.status_code == 409 and not driver.submitted


async def test_no_browser_means_manual_registration(auth_client, db, monkeypatch):
    monkeypatch.setattr(reg_service, "driver_factory", lambda: None)
    rid = await add_workshop(db)
    page = await auth_client.get(f"/schedule/workshops/{rid}")
    assert "Register on the event page" in page.text
    resp = await auth_client.post(f"/schedule/workshops/{rid}/register")
    assert "isn't available" in (await auth_client.get(resp.headers["location"])).text


async def test_new_preview_replaces_old_and_cancel_works(auth_client, db, driver):
    rid = await add_workshop(db)
    first = await preview(auth_client, rid)
    second = await preview(auth_client, rid)
    assert (await db.get(Registration, first)).status == RegistrationStatus.CANCELLED
    await auth_client.post(f"/registrations/{second}/cancel")
    db.expire_all()
    reg = await db.get(Registration, second)
    assert reg.status == RegistrationStatus.CANCELLED
    assert (await db.get(ApprovalRequest, reg.approval_id)).status == ApprovalStatus.REJECTED


# ---------------------------------------------------------------- real browser (opt-in)
FORM_PAGE = b"""<!doctype html><html><body>
<h1>Python workshop</h1>
<form action="/register" method="post">
  <label for="e">Email</label><input id="e" name="email" type="email" required>
  <label for="n">First name</label><input id="n" name="first_name" required>
  <label for="o">Organisation</label><input id="o" name="org" required>
  <label><input type="checkbox" name="news"> Newsletter</label>
  <label><input type="checkbox" name="coc" required> I agree to the code of conduct</label>
  <button type="submit">Register</button>
</form></body></html>"""


@pytest.mark.skipif(
    not os.environ.get("ACH_BROWSER_TESTS"), reason="set ACH_BROWSER_TESTS=1 (needs a browser)"
)
async def test_real_browser_fills_and_submits_a_form():
    received = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(FORM_PAGE)

        def do_POST(self):
            received["body"] = self.rfile.read(int(self.headers["Content-Length"])).decode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<p>Thank you! You're registered.</p>")

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/workshop"
    driver = reg_int.PlaywrightDriver(
        channel=os.environ.get("PLAYWRIGHT_CHANNEL", ""), allow_private=True
    )
    try:
        s = await driver.inspect(url)
        assert not s.blockers and s.action_host == "127.0.0.1"
        rows = {r["label"]: r for r in plan_values(s, PERSON)}
        values = {r["key"]: r["value"] for r in rows.values()}
        values[rows["Organisation"]["key"]] = "ILT"
        values[rows["I agree to the code of conduct"]["key"]] = "on"
        result = await driver.submit(url, s.fingerprint, values)
    finally:
        server.shutdown()
    assert result.ok and result.confirmed
    assert "email=sara%40example.com" in received["body"] and "org=ILT" in received["body"]
    assert "coc=on" in received["body"] and "news" not in received["body"]


async def test_driver_refuses_private_addresses():
    driver = reg_int.PlaywrightDriver()
    with pytest.raises(RegistrationError, match="public"):
        await driver.inspect("http://127.0.0.1:8000/admin")
