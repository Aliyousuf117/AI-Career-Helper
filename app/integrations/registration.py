"""Workshop registration with Playwright, only after the user confirms an exact preview.

Two steps, each opening the page fresh in a headless browser:
1. `inspect(url)`: find the registration form and list its fields (no typing, no clicking).
2. `submit(url, fingerprint, values)`: open the page again, check the form is still the one the
   user approved (same fields, same destination), fill exactly the approved values, submit, and
   read the result page.

Hard stops (we never do these for the user): CAPTCHAs, creating accounts / passwords, payments,
file uploads, multi-step or embedded third-party forms we can't see. Marketing boxes stay unticked.
Page content is read with fixed rules and is never sent to the AI, so a page can't instruct us.
Every request the browser makes must go to a public internet address (no localhost/intranet).
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.integrations.link_check import is_public_url

logger = logging.getLogger(__name__)

NAV_TIMEOUT_MS = 20_000
SUBMIT_WAIT_MS = 15_000


@dataclass
class FormField:
    key: str  # stable id we put on the element (data-ach-key)
    tag: str  # input/select/textarea
    type: str  # text/email/tel/checkbox/radio/select/textarea/...
    name: str
    label: str
    required: bool
    autocomplete: str = ""
    options: list[dict[str, str]] = field(default_factory=list)  # select/radio: {value, text}


@dataclass
class FormSnapshot:
    page_url: str
    action_host: str
    fields: list[FormField]
    blockers: list[str]  # reasons we must not auto-register
    fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "fields": [asdict(f) for f in self.fields]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FormSnapshot:
        fields = [FormField(**f) for f in data.get("fields", [])]
        return cls(
            data["page_url"],
            data["action_host"],
            fields,
            data.get("blockers", []),
            data.get("fingerprint", ""),
        )


@dataclass
class SubmitResult:
    ok: bool  # the form was submitted
    confirmed: bool  # the page said the registration worked
    final_url: str
    message: str


class RegistrationError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class RegistrationDriver(Protocol):
    async def inspect(self, url: str) -> FormSnapshot: ...

    async def submit(self, url: str, fingerprint: str, values: dict[str, str]) -> SubmitResult: ...


# ---------- Pure rules ----------
def fingerprint(fields: list[FormField], action_host: str) -> str:
    """A form's identity: if its fields or destination change, the approval no longer applies."""
    shape = sorted((f.name or f.key, f.type, f.required, f.label.strip().lower()) for f in fields)
    return hashlib.sha256(json.dumps([action_host, shape]).encode()).hexdigest()[:32]


_PAYMENT = re.compile(
    r"card.?number|credit.?card|\bcvv\b|\bcvc\b|security.?code|expir|\biban\b", re.I
)
_MARKETING = re.compile(
    r"newsletter|marketing|promotion|offers|updates from|partners|subscribe", re.I
)

# (profile key, autocomplete tokens, name/label pattern). Order matters: first match wins.
_RULES: list[tuple[str, set[str], re.Pattern[str]]] = [
    ("email", {"email"}, re.compile(r"e-?mail", re.I)),
    ("first_name", {"given-name"}, re.compile(r"first.?name|given.?name|fname|forename", re.I)),
    ("last_name", {"family-name"}, re.compile(r"last.?name|surname|family.?name|lname", re.I)),
    (
        "full_name",
        {"name"},
        re.compile(r"^(full.?)?name$|your.?name|full.?name|attendee.?name", re.I),
    ),
    ("phone", {"tel", "tel-national"}, re.compile(r"phone|mobile|\btel\b", re.I)),
    (
        "organization",
        {"organization"},
        re.compile(r"company|organi[sz]ation|employer|university|school|institution", re.I),
    ),
    (
        "job_title",
        {"organization-title"},
        re.compile(r"job.?title|position|\brole\b|occupation", re.I),
    ),
    ("city", {"address-level2"}, re.compile(r"\bcity\b|town", re.I)),
    ("country", {"country", "country-name"}, re.compile(r"country", re.I)),
]
# Filled even when optional; everything else optional stays empty unless the user types it.
_ALWAYS = {"email", "first_name", "last_name", "full_name"}


def person_from(user: Any, profile: Any) -> dict[str, str]:
    name = (user.full_name or "").strip()
    first, _, last = name.partition(" ")
    location = (profile.location or "") if profile else ""
    city, _, country = location.partition(",")
    return {
        "email": user.email or "",
        "full_name": name,
        "first_name": first,
        "last_name": last.strip(),
        "phone": (profile.phone or "") if profile else "",
        "organization": "",
        "job_title": (profile.target_role or "") if profile else "",
        "city": city.strip(),
        "country": country.strip(),
    }


def classify(f: FormField) -> str | None:
    tokens = set(f.autocomplete.lower().split())
    for key, auto, pattern in _RULES:
        if tokens & auto or pattern.search(f.name) or pattern.search(f.label):
            if key == "email" and f.type not in ("email", "text"):
                continue
            return key
    if f.type == "email":
        return "email"
    return None


def plan_values(snapshot: FormSnapshot, person: dict[str, str]) -> list[dict[str, Any]]:
    """What we propose to submit, field by field. The user can edit before confirming."""
    rows = []
    for f in snapshot.fields:
        key = classify(f) if f.type not in ("checkbox", "radio", "select") else None
        value = ""
        source = "you"
        if key and (f.required or key in _ALWAYS) and person.get(key):
            value, source = person[key], f"your profile ({key.replace('_', ' ')})"
        if f.type == "select" and key is None:
            want = person.get("country", "").lower()
            if want and "country" in f"{f.name} {f.label}".lower():
                match = next((o for o in f.options if o["text"].strip().lower() == want), None)
                if match:
                    value, source = match["value"], "your profile (country)"
        if f.type == "checkbox":
            source = (
                "marketing - left unticked" if _MARKETING.search(f.label) else "needs your tick"
            )
        rows.append({**asdict(f), "value": value, "source": source})
    return rows


def blockers_for(fields: list[FormField], extra: list[str]) -> list[str]:
    out = list(extra)
    if any(f.type == "password" for f in fields):
        out.append("It asks you to create an account or enter a password.")
    if any(_PAYMENT.search(f"{f.name} {f.label}") for f in fields):
        out.append("It asks for payment details.")
    if any(f.type == "file" and f.required for f in fields):
        out.append("It requires a file upload.")
    if not any(f.type == "email" or classify(f) == "email" for f in fields):
        out.append("No registration form with an email field was found on the page.")
    return out


def check_values(snapshot: FormSnapshot, values: dict[str, str], ticks: set[str]) -> list[str]:
    """Problems with what the user is about to approve (empty list = OK to submit)."""
    problems = []
    for f in snapshot.fields:
        if f.type == "checkbox":
            if f.required and f.key not in ticks:
                problems.append(f"Tick “{f.label or f.name}” yourself if you agree to it.")
            continue
        v = values.get(f.key, "").strip()
        if f.required and not v:
            problems.append(f"“{f.label or f.name}” is required.")
        if f.options and v and v not in {o["value"] for o in f.options}:
            problems.append(f"Choose one of the listed options for “{f.label or f.name}”.")
        if len(v) > 500:
            problems.append(f"“{f.label or f.name}” is too long.")
    return problems


_SUCCESS = re.compile(
    r"thank(s| you)|you('| a)re (registered|in|all set)"
    r"|registration (is )?(complete|confirmed|successful)|successfully registered"
    r"|check your (e-?mail|inbox)|see you (there|soon)|we('ve| have) received",
    re.I,
)


def looks_confirmed(text: str) -> bool:
    return bool(_SUCCESS.search(text or ""))


# ---------- Playwright driver ----------
_DISCOVER_JS = r"""
() => {
  const visible = (el) => {
    const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const labelOf = (el) => {
    if (el.labels && el.labels.length) return el.labels[0].innerText.trim();
    const by = el.getAttribute('aria-labelledby');
    if (by) { const t = document.getElementById(by); if (t) return t.innerText.trim(); }
    return (el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim();
  };
  const groupLabel = (el) => {
    const legend = el.closest('fieldset') && el.closest('fieldset').querySelector('legend');
    return legend ? legend.innerText.trim() : (el.name || '');
  };
  const captcha = !!document.querySelector([
    'iframe[src*="recaptcha"]', 'iframe[src*="hcaptcha"]', 'iframe[src*="turnstile"]',
    '.g-recaptcha', '.h-captcha', '.cf-turnstile', '[data-sitekey]'].join(','));
  const controls = (form) => Array.from(form.querySelectorAll('input, select, textarea'));
  let best = null, bestScore = -1;
  Array.from(document.querySelectorAll('form')).filter(visible).forEach((form) => {
    const hasEmail = form.querySelector('input[type=email], input[name*=mail i]') ? 100 : 0;
    const score = controls(form).filter(visible).length + hasEmail;
    if (score > bestScore) { best = form; bestScore = score; }
  });
  if (!best) return {captcha, action: '', fields: []};
  const fields = []; const radios = {};
  controls(best).forEach((el, i) => {
    const tag = el.tagName.toLowerCase();
    const type = tag === 'select' ? 'select' : tag === 'textarea' ? 'textarea'
      : (el.type || 'text').toLowerCase();
    if (['hidden', 'submit', 'button', 'reset', 'image'].includes(type) || !visible(el)) return;
    if (type === 'radio') {
      const n = el.name || ('radio' + i);
      if (!radios[n]) {
        radios[n] = {key: 'r-' + n, tag: 'input', type: 'radio', name: n, label: groupLabel(el),
                     required: false, autocomplete: '', options: []};
        fields.push(radios[n]);
      }
      radios[n].options.push({value: el.value, text: labelOf(el)});
      radios[n].required = radios[n].required || el.required;
      el.setAttribute('data-ach-key', 'r-' + n + '::' + el.value);
      return;
    }
    const key = 'f' + i;
    el.setAttribute('data-ach-key', key);
    const options = type === 'select'
      ? Array.from(el.options).filter((o) => o.value)
          .map((o) => ({value: o.value, text: o.text.trim()}))
      : [];
    fields.push({
      key, tag, type, name: el.name || el.id || '', label: labelOf(el),
      required: el.required || el.getAttribute('aria-required') === 'true',
      autocomplete: el.getAttribute('autocomplete') || '', options,
    });
  });
  best.setAttribute('data-ach-form', '1');
  return {captcha, action: best.action || location.href, fields};
}
"""


def _sel(key: str) -> str:
    """CSS selector for an element we tagged; json.dumps quotes and escapes the value safely."""
    return f"[data-ach-key={json.dumps(key)}]"


class PlaywrightDriver:
    def __init__(self, channel: str = "", allow_private: bool = False) -> None:
        self._channel = channel or None
        self._allow_private = allow_private  # tests only
        self._public: dict[str, bool] = {}

    async def _guard(self, route: Any) -> None:
        url = route.request.url
        parts = urlsplit(url)
        if parts.scheme in ("data", "blob", "about"):
            await route.continue_()
            return
        host = parts.hostname or ""
        if host not in self._public:
            self._public[host] = self._allow_private or (
                parts.scheme in ("http", "https") and await is_public_url(url)
            )
        if self._public[host]:
            await route.continue_()
        else:
            await route.abort()

    async def _open(self, pw: Any, url: str) -> tuple[Any, Any]:
        browser = await pw.chromium.launch(channel=self._channel, headless=True)
        context = await browser.new_context(accept_downloads=False, locale="en-US")
        await context.route("**/*", self._guard)
        page = await context.new_page()
        page.set_default_timeout(NAV_TIMEOUT_MS)
        await page.goto(url, wait_until="domcontentloaded")
        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:  # noqa: BLE001 - slow pages are fine; we use what has loaded
            pass
        return browser, page

    async def _snapshot(self, page: Any) -> FormSnapshot:
        data = await page.evaluate(_DISCOVER_JS)
        fields = [FormField(**f) for f in data["fields"]]
        action = data.get("action") or page.url
        action_host = urlsplit(action).hostname or ""
        extra = (
            ["The page uses a CAPTCHA, which only a person should solve."]
            if data["captcha"]
            else []
        )
        snap = FormSnapshot(page.url, action_host, fields, blockers_for(fields, extra))
        snap.fingerprint = fingerprint(fields, action_host)
        return snap

    async def inspect(self, url: str) -> FormSnapshot:
        if not (self._allow_private or await is_public_url(url)):
            raise RegistrationError("That address isn't a public web page.")
        from playwright.async_api import Error as PwError
        from playwright.async_api import async_playwright

        try:
            async with async_playwright() as pw:
                browser, page = await self._open(pw, url)
                try:
                    return await self._snapshot(page)
                finally:
                    await browser.close()
        except PwError as exc:
            logger.info("registration inspect failed: %s", type(exc).__name__)
            raise RegistrationError(
                "The workshop page couldn't be opened. Try again later."
            ) from exc

    async def submit(self, url: str, fingerprint_: str, values: dict[str, str]) -> SubmitResult:
        if not (self._allow_private or await is_public_url(url)):
            raise RegistrationError("That address isn't a public web page.")
        from playwright.async_api import Error as PwError
        from playwright.async_api import async_playwright

        try:
            async with async_playwright() as pw:
                browser, page = await self._open(pw, url)
                try:
                    snap = await self._snapshot(page)
                    if snap.fingerprint != fingerprint_ or snap.blockers:
                        raise RegistrationError(
                            "The registration form changed since you approved it, so nothing was "
                            "sent. Please review the new preview."
                        )
                    for f in snap.fields:
                        v = values.get(f.key, "")
                        if f.type == "checkbox":
                            if v == "on":
                                await page.locator(_sel(f.key)).check()
                        elif f.type == "radio":
                            if v:
                                await page.locator(_sel(f"{f.key}::{v}")).check()
                        elif f.type == "select":
                            if v:
                                await page.locator(_sel(f.key)).select_option(v)
                        elif v:
                            await page.locator(_sel(f.key)).fill(v)
                    before = page.url
                    form = page.locator("form[data-ach-form]")
                    button = form.locator(
                        "button[type=submit], input[type=submit], button:not([type])"
                    ).first
                    if await button.count():
                        await button.click()
                    else:
                        await form.evaluate("f => f.requestSubmit()")
                    try:
                        await page.wait_for_load_state("networkidle", timeout=SUBMIT_WAIT_MS)
                    except Exception:  # noqa: BLE001
                        pass
                    text = (await page.inner_text("body"))[:3000]
                    invalid = await page.locator(
                        "form[data-ach-form] :invalid, form[data-ach-form] [aria-invalid=true]"
                    ).count()
                    if invalid and page.url == before and not looks_confirmed(text):
                        return SubmitResult(
                            False,
                            False,
                            page.url,
                            "The site didn't accept the form. "
                            "Please register on the page yourself.",
                        )
                    confirmed = looks_confirmed(text)
                    msg = (
                        "The site confirmed your registration."
                        if confirmed
                        else "The form was sent, but the page didn't clearly confirm it. "
                        "Check your email or the event page."
                    )
                    return SubmitResult(True, confirmed, page.url, msg)
                finally:
                    await browser.close()
        except PwError as exc:
            logger.info("registration submit failed: %s", type(exc).__name__)
            raise RegistrationError(
                "The browser couldn't finish the registration. Nothing was confirmed."
            ) from exc


def playwright_available() -> bool:
    try:
        import playwright.async_api  # noqa: F401
    except ImportError:
        return False
    return True


def get_driver() -> RegistrationDriver | None:
    settings = get_settings()
    if not settings.registration_enabled or not playwright_available():
        return None
    return PlaywrightDriver(channel=settings.playwright_channel)
