"""Check that a link from search results really exists before it is shown.

URLs come from the web, so every hop is checked first: only http(s) on the standard ports,
and only hosts that resolve to public addresses (no localhost or internal network targets).
"""

from __future__ import annotations

import asyncio
import enum
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 5
# The server answered but refuses automated checks: the page may well exist.
BLOCKED_STATUS = {401, 403, 405, 406, 429, 503, 999}
USER_AGENT = "AICareerHelper-LinkCheck/1.0"


class LinkStatus(enum.StrEnum):
    OK = "ok"  # answered 2xx
    BLOCKED = "blocked"  # the site refuses automated checks; unconfirmed
    DEAD = "dead"  # missing, unreachable or unsafe: never shown


@dataclass(frozen=True)
class LinkResult:
    status: LinkStatus
    final_url: str


async def is_public_url(url: str) -> bool:
    """True for http(s) URLs on standard ports whose host resolves only to public addresses."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        return False
    if port not in (None, 80, 443):
        return False
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            parts.hostname, port or 443, type=socket.SOCK_STREAM
        )
    except (OSError, UnicodeError):
        return False
    addresses = {str(info[4][0]).split("%")[0] for info in infos}
    return bool(addresses) and all(ipaddress.ip_address(a).is_global for a in addresses)


def _is_homepage_fallback(start: str, final: str) -> bool:
    """A deep link that redirects to the site's front page means the page is gone."""
    return urlsplit(start).path.strip("/") != "" and urlsplit(final).path.strip("/") == ""


async def check_url(url: str, client: httpx.AsyncClient) -> LinkResult:
    """Follow redirects by hand (checking each hop) without downloading the page body."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        if not await is_public_url(current):
            return LinkResult(LinkStatus.DEAD, current)
        try:
            async with client.stream("GET", current) as resp:
                code = resp.status_code
                location = resp.headers.get("location")
        except (httpx.HTTPError, httpx.InvalidURL):
            return LinkResult(LinkStatus.DEAD, current)
        if code in (301, 302, 303, 307, 308) and location:
            current = urljoin(current, location)
            continue
        if 200 <= code < 300:
            if _is_homepage_fallback(url, current):
                return LinkResult(LinkStatus.DEAD, current)
            return LinkResult(LinkStatus.OK, current)
        status = LinkStatus.BLOCKED if code in BLOCKED_STATUS else LinkStatus.DEAD
        return LinkResult(status, current)
    return LinkResult(LinkStatus.DEAD, current)


async def check_many(
    urls: list[str], *, concurrency: int = 8, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, LinkResult]:
    """Check each distinct URL once, with a limit on simultaneous requests."""
    semaphore = asyncio.Semaphore(concurrency)
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(6.0, connect=4.0),
        follow_redirects=False,
        headers={"User-Agent": USER_AGENT},
        transport=transport,
    ) as client:

        async def one(url: str) -> tuple[str, LinkResult]:
            async with semaphore:
                return url, await check_url(url, client)

        return dict(await asyncio.gather(*(one(u) for u in dict.fromkeys(urls))))
