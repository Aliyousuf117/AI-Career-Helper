"""Gmail API client (REST via httpx): send one message from the user's own account.

Only the `gmail.send` scope is used, so the app can send but can never read the mailbox.
Sending is not idempotent (Gmail has no request key), so a send is retried only when it
certainly did not reach Gmail: the connection failed, or Gmail answered 429/"rate limited".
A timeout or server error after the request left is reported as *uncertain*: the message may
have been delivered, so the caller must not resend automatically.
Tokens are refreshed with the stored refresh token and never appear in errors or logs.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Any

import httpx

SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
TOKEN_URL = "https://oauth2.googleapis.com/token"
MAX_ATTEMPTS = 3
UNREACHABLE = "Couldn't reach Gmail. Nothing was sent; please try again later."
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024


class GmailError(Exception):
    """A send failed.

    `reconnect`: the user must connect Google again. `uncertain`: the request may have been
    delivered (timeout / server error after sending), so it must not be retried blindly.
    """

    def __init__(self, message: str, *, reconnect: bool = False, uncertain: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.reconnect = reconnect
        self.uncertain = uncertain


@dataclass
class Attachment:
    filename: str
    content: bytes
    mime: str = "application/pdf"


def _clean_header(value: str) -> str:
    """Header values can't carry line breaks (that would allow header injection)."""
    if "\r" in value or "\n" in value:
        raise GmailError("A header contains a line break.")
    return value.strip()


def build_message(
    *,
    sender_name: str | None,
    sender_email: str | None,
    to_email: str,
    to_name: str | None,
    subject: str,
    body: str,
    attachment: Attachment | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["To"] = formataddr((_clean_header(to_name or ""), _clean_header(to_email)))
    if sender_email:
        msg["From"] = formataddr((_clean_header(sender_name or ""), _clean_header(sender_email)))
    msg["Subject"] = _clean_header(subject)
    msg["Message-ID"] = make_msgid(domain="ai-career-helper.local")
    msg.set_content(body)
    if attachment is not None:
        if len(attachment.content) > MAX_ATTACHMENT_BYTES:
            raise GmailError("The CV file is too large to attach.")
        maintype, _, subtype = attachment.mime.partition("/")
        msg.add_attachment(
            attachment.content, maintype=maintype, subtype=subtype, filename=attachment.filename
        )
    return msg


def raw_message(msg: EmailMessage) -> str:
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


class Gmail:
    def __init__(
        self,
        *,
        access_token: str | None,
        refresh_token: str | None,
        expires_at: datetime | None,
        client_id: str,
        client_secret: str,
        on_refresh: Callable[[str, datetime | None], Awaitable[None]] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._access = access_token
        self._refresh = refresh_token
        self._expires = expires_at
        self._client_id = client_id
        self._client_secret = client_secret
        self._on_refresh = on_refresh
        self._transport = transport  # tests pass httpx.MockTransport

    async def send(self, msg: EmailMessage) -> str:
        """Send and return Gmail's message id (Gmail confirmed it)."""
        data = await self._post(SEND_URL, {"raw": raw_message(msg)})
        message_id = data.get("id")
        if not message_id:
            raise GmailError("Gmail didn't confirm the message.", uncertain=True)
        return str(message_id)

    # ---------- internals ----------
    async def _refresh_token(self, client: httpx.AsyncClient) -> None:
        if not self._refresh:
            raise GmailError("Google access has expired. Connect Gmail again.", reconnect=True)
        try:
            resp = await client.post(
                TOKEN_URL,
                data={
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "refresh_token": self._refresh,
                    "grant_type": "refresh_token",
                },
            )
        except httpx.HTTPError as exc:  # no message has been sent at this point
            raise GmailError(UNREACHABLE) from exc
        if resp.status_code != 200:
            raise GmailError(
                "Google didn't accept the saved permission. Connect Gmail again.", reconnect=True
            )
        data = resp.json()
        self._access = data.get("access_token")
        expires_in = data.get("expires_in")
        self._expires = (
            datetime.now(UTC) + timedelta(seconds=int(expires_in)) if expires_in else None
        )
        if self._on_refresh and self._access:
            await self._on_refresh(self._access, self._expires)

    async def _post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        timeout = httpx.Timeout(30.0, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            if not self._access or (
                self._expires and self._expires < datetime.now(UTC) + timedelta(seconds=60)
            ):
                await self._refresh_token(client)
            refreshed = False
            for attempt in range(MAX_ATTEMPTS):
                headers = {"Authorization": f"Bearer {self._access}"}
                try:
                    resp = await client.post(url, headers=headers, json=body)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    pass  # never reached Gmail: safe to try again
                except httpx.HTTPError as exc:
                    raise GmailError(
                        "The connection to Gmail broke while sending, so the message may or may "
                        "not have been sent. Check your Gmail Sent folder before trying again.",
                        uncertain=True,
                    ) from exc
                else:
                    if resp.status_code == 200:
                        return dict(resp.json())
                    if resp.status_code == 401 and not refreshed:
                        refreshed = True
                        await self._refresh_token(client)
                        continue
                    if resp.status_code == 401:
                        raise GmailError(
                            "Gmail permission is missing. Connect Gmail again.", reconnect=True
                        )
                    if resp.status_code == 403:
                        if _reason(resp) in ("dailyLimitExceeded", "userRateLimitExceeded"):
                            raise GmailError("Gmail's own sending limit was reached. Try later.")
                        raise GmailError(
                            "Gmail permission is missing. Allow sending again.", reconnect=True
                        )
                    if resp.status_code == 400:
                        raise GmailError(
                            "Gmail rejected the message (check the address). Nothing was sent."
                        )
                    if resp.status_code != 429:
                        raise GmailError(
                            f"Gmail answered with an error (HTTP {resp.status_code}). The message "
                            "may or may not have been sent: check your Sent folder.",
                            uncertain=True,
                        )
                if attempt < MAX_ATTEMPTS - 1:
                    await asyncio.sleep(0.5 * 3**attempt)
        raise GmailError(UNREACHABLE)


def _reason(resp: httpx.Response) -> str:
    try:
        errors = resp.json().get("error", {}).get("errors", [])
        return str(errors[0].get("reason", "")) if errors else ""
    except ValueError:
        return ""
