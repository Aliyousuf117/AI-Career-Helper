"""Web search behind a small interface, so the provider can be swapped.

Search results are untrusted web content: they are data for ranking and display, never
instructions. Only URLs returned here can become learning resources.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3


class SearchError(Exception):
    """The search provider failed; `str(exc)` is safe to log and contains no secrets."""


@dataclass(frozen=True)
class SearchHit:
    title: str
    url: str
    snippet: str = ""
    score: float | None = None  # provider relevance, 0-1
    published: str | None = None
    provider: str = ""


class SearchProvider(Protocol):
    name: str

    async def search(
        self,
        query: str,
        *,
        max_results: int = 6,
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> list[SearchHit]: ...


class TavilyProvider:
    """Tavily Search API (1 credit per basic search). https://docs.tavily.com"""

    name = "tavily"

    def __init__(self, api_key: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._api_key = api_key
        self._transport = transport  # tests pass httpx.MockTransport

    async def search(
        self,
        query: str,
        *,
        max_results: int = 6,
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> list[SearchHit]:
        body = {
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
            "include_domains": include_domains or [],
            "exclude_domains": exclude_domains or [],
            "include_published_date": True,
        }
        data = await self._post(body)
        return [
            SearchHit(
                title=str(r.get("title") or "").strip(),
                url=str(r["url"]).strip(),
                snippet=str(r.get("content") or "").strip(),
                score=r.get("score"),
                published=r.get("published_date"),
                provider=self.name,
            )
            for r in data.get("results", [])
            if r.get("url")
        ]

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST with retries and backoff on rate limits, server errors and network errors."""
        headers = {"Authorization": f"Bearer {self._api_key}"}
        timeout = httpx.Timeout(20.0, connect=5.0)
        reason = ""
        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            for attempt in range(MAX_ATTEMPTS):
                try:
                    resp = await client.post(TAVILY_URL, json=body, headers=headers)
                except httpx.HTTPError as exc:
                    reason = type(exc).__name__
                else:
                    if resp.status_code == 200:
                        try:
                            return dict(resp.json())
                        except ValueError as exc:
                            raise SearchError("Search returned an unreadable response") from exc
                    if resp.status_code not in RETRY_STATUS:
                        raise SearchError(f"Search was rejected (HTTP {resp.status_code})")
                    reason = f"HTTP {resp.status_code}"
                if attempt < MAX_ATTEMPTS - 1:
                    await asyncio.sleep(0.5 * 3**attempt)
        raise SearchError(f"Search failed after {MAX_ATTEMPTS} attempts ({reason})")


def get_search_provider() -> SearchProvider | None:
    """The configured provider, or None when no API key is set."""
    settings = get_settings()
    if settings.search_provider == "tavily":
        return TavilyProvider(settings.tavily_api_key) if settings.tavily_api_key else None
    logger.warning("Unknown SEARCH_PROVIDER %r; web search is off", settings.search_provider)
    return None
