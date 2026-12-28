"""Job data from legal providers behind one `JobProvider` interface. No LinkedIn scraping.

Providers and their terms (checked 2026-11-07):
- Arbeitnow: free public API, updated hourly; please link back and don't abuse. Fetched at most
  once an hour, filtered locally.
- Adzuna (needs ADZUNA_APP_ID/KEY): each listing must show "Adzuna" linked to Adzuna's site; the
  free tier is for evaluation, personal job search and academic research.
- JSearch via RapidAPI (needs RAPIDAPI_KEY and a subscription to JSearch on RapidAPI; its free plan
  has 200 requests a month): Google for Jobs data. Written against its published specification
  and run live on 29 December 2026. Without a location it answers with jobs in the US.
- Remotive (opt-in, JOB_PROVIDERS=...,remotive): link back to Remotive and name it as the source;
  at most 4 requests a day (we cache 6 hours); listings are delayed 24 hours; its terms forbid
  showing its jobs "in order to collect signups", so it is off unless you turn it on.
Job text is untrusted data: it is shown as escaped text and never sent to the AI here.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any, Protocol

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
USER_AGENT = "AICareerHelper/1.0 (career coaching; graduation project)"
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
MAX_ID_LENGTH = 255  # job_postings.external_id; PostgreSQL refuses anything longer


class JobProviderError(Exception):
    pass


@dataclass
class JobQuery:
    keywords: str  # e.g. the target role name
    location: str | None = None
    country: str | None = None  # ISO 3166-1 alpha-2
    remote_only: bool = False


@dataclass
class JobHit:
    provider: str
    external_id: str  # the same in every search: saved and dismissed jobs are found by it
    title: str
    url: str
    company: str | None = None
    location: str | None = None
    is_remote: bool | None = None
    apply_url: str | None = None
    description: str = ""
    salary: str | None = None
    posted_at: datetime | None = None
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if len(self.external_id) > MAX_ID_LENGTH:
            self.external_id = hashlib.sha256(self.external_id.encode()).hexdigest()


@dataclass
class Attribution:
    name: str  # shown as "via <name>" with a link
    url: str


class JobProvider(Protocol):
    name: str
    attribution: Attribution

    async def search(self, query: JobQuery) -> list[JobHit]: ...


# ---------- helpers ----------
class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("p", "br", "li", "div", "h1", "h2", "h3", "h4", "tr"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(raw: str | None, limit: int = 20_000) -> str:
    """Job descriptions arrive as HTML; we keep plain text only (never render their markup)."""
    if not raw:
        return ""
    text = raw
    for _ in range(2):  # some feeds send entity-escaped HTML ("&lt;p&gt;"), so decode twice
        parser = _Text()
        try:
            parser.feed(text)
            parser.close()
            text = "".join(parser.parts)
        except Exception:  # malformed markup: fall back to stripping tags
            text = re.sub(r"<[^>]+>", " ", text)
        if not re.search(r"</?[a-zA-Z][^>]*>", text):
            break
    text = re.sub(r"<[^>]*>", " ", text)  # anything still tag-like
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()[:limit]


def _ts(value: Any) -> datetime | None:
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(value, tz=UTC)
        if isinstance(value, str) and value:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except (ValueError, OSError, OverflowError):
        return None
    return None


_cache: dict[tuple[str, str], tuple[float, Any]] = {}


def clear_cache() -> None:
    _cache.clear()


async def _get_json(
    provider: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    ttl: float,
    wait: float = 20.0,  # seconds for one try
    attempts: int = MAX_ATTEMPTS,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Any:
    """GET with a per-provider cache (to respect rate terms), retries and backoff."""
    key = (provider, f"{url}?{sorted((params or {}).items())}")
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < ttl:
        return hit[1]
    reason = ""
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(wait, connect=5.0),
        transport=transport,
        headers={"User-Agent": USER_AGENT, **(headers or {})},
        follow_redirects=True,
    ) as client:
        for attempt in range(attempts):
            try:
                resp = await client.get(url, params=params)
            except httpx.HTTPError as exc:
                reason = type(exc).__name__
            else:
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                    except ValueError as exc:
                        raise JobProviderError(
                            f"{provider} returned an unreadable response"
                        ) from exc
                    _cache[key] = (time.monotonic(), data)
                    return data
                if resp.status_code not in RETRY_STATUS:
                    raise JobProviderError(
                        f"{provider} rejected the request (HTTP {resp.status_code})"
                    )
                reason = f"HTTP {resp.status_code}"
            if attempt < attempts - 1:
                await asyncio.sleep(0.5 * 3**attempt)
    raise JobProviderError(f"{provider} didn't respond ({reason})")


# ---------- providers ----------
class ArbeitnowProvider:
    name = "arbeitnow"
    attribution = Attribution("Arbeitnow", "https://www.arbeitnow.com/")
    URL = "https://www.arbeitnow.com/api/job-board-api"
    PAGES = 2  # 300 jobs a page; filtered locally because the API has no search parameter

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def search(self, query: JobQuery) -> list[JobHit]:
        hits: list[JobHit] = []
        for page in range(1, self.PAGES + 1):
            data = await _get_json(
                self.name, self.URL, params={"page": page}, ttl=3600, transport=self._transport
            )
            for j in data.get("data", []):
                if not j.get("url") or not j.get("title"):
                    continue
                hits.append(
                    JobHit(
                        provider=self.name,
                        external_id=str(j.get("slug") or j["url"]),
                        title=str(j["title"]).strip(),
                        url=str(j["url"]),
                        company=j.get("company_name"),
                        location=j.get("location"),
                        is_remote=bool(j.get("remote")),
                        description=html_to_text(j.get("description")),
                        posted_at=_ts(j.get("created_at")),
                        tags=[str(t) for t in j.get("tags") or []],
                    )
                )
            if not (data.get("links") or {}).get("next"):
                break
        return [h for h in hits if not query.remote_only or h.is_remote]


class RemotiveProvider:
    name = "remotive"
    attribution = Attribution("Remotive", "https://remotive.com/")
    URL = "https://remotive.com/api/remote-jobs"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def search(self, query: JobQuery) -> list[JobHit]:
        # Their terms: max ~4 requests a day, so one cached call per keyword for 6 hours.
        data = await _get_json(
            self.name,
            self.URL,
            params={"search": query.keywords, "limit": 100},
            ttl=6 * 3600,
            transport=self._transport,
        )
        return [
            JobHit(
                provider=self.name,
                external_id=str(j["id"]),
                title=str(j.get("title") or "").strip(),
                url=str(j["url"]),
                company=j.get("company_name"),
                location=j.get("candidate_required_location") or "Remote",
                is_remote=True,
                description=html_to_text(j.get("description")),
                salary=j.get("salary") or None,
                posted_at=_ts(j.get("publication_date")),
                tags=[str(t) for t in j.get("tags") or []] + [str(j.get("category") or "")],
            )
            for j in data.get("jobs", [])
            if j.get("id") and j.get("url") and j.get("title")
        ]


ADZUNA_SITES = {
    "gb": "https://www.adzuna.co.uk",
    "us": "https://www.adzuna.com",
    "de": "https://www.adzuna.de",
    "ca": "https://www.adzuna.ca",
    "au": "https://www.adzuna.com.au",
    "in": "https://www.adzuna.in",
}


class AdzunaProvider:
    name = "adzuna"

    def __init__(
        self,
        app_id: str,
        app_key: str,
        country: str = "gb",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._id, self._key, self._country = app_id, app_key, country.lower()
        self._transport = transport
        self.attribution = Attribution(
            "Adzuna", ADZUNA_SITES.get(self._country, "https://www.adzuna.com")
        )

    async def search(self, query: JobQuery) -> list[JobHit]:
        params: dict[str, Any] = {
            "app_id": self._id,
            "app_key": self._key,
            "what": query.keywords,
            "results_per_page": 50,
            "content-type": "application/json",
        }
        if query.location and not query.remote_only:
            params["where"] = query.location
        url = f"https://api.adzuna.com/v1/api/jobs/{self._country}/search/1"
        data = await _get_json(self.name, url, params=params, ttl=3600, transport=self._transport)
        hits = []
        for j in data.get("results", []):
            if not j.get("redirect_url") or not j.get("title"):
                continue
            lo, hi = j.get("salary_min"), j.get("salary_max")
            salary = None
            if lo and j.get("salary_is_predicted") not in ("1", 1, True):
                salary = f"{lo:,.0f}" + (f"-{hi:,.0f}" if hi and hi != lo else "")
            text = html_to_text(j.get("description"))
            hits.append(
                JobHit(
                    provider=self.name,
                    external_id=str(j.get("id") or j["redirect_url"]),
                    title=html_to_text(j["title"]),
                    url=str(j["redirect_url"]),
                    company=(j.get("company") or {}).get("display_name"),
                    location=(j.get("location") or {}).get("display_name"),
                    is_remote="remote" in f"{j.get('title', '')} {text}".lower() or None,
                    description=text,
                    salary=salary,
                    posted_at=_ts(j.get("created")),
                    tags=[(j.get("category") or {}).get("label", "")],
                )
            )
        return hits


class JSearchProvider:
    """JSearch on RapidAPI (Google for Jobs). Field names per OpenWeb Ninja's JSearch spec."""

    name = "jsearch"
    attribution = Attribution(
        "JSearch (Google for Jobs)", "https://www.openwebninja.com/api/jsearch"
    )
    URL = "https://jsearch.p.rapidapi.com/search-v2"  # the older /search is gone

    def __init__(self, api_key: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._key = api_key
        self._transport = transport

    async def search(self, query: JobQuery) -> list[JobHit]:
        q = query.keywords + (
            f" in {query.location}" if query.location and not query.remote_only else ""
        )
        params: dict[str, Any] = {"query": q, "num_pages": 1, "date_posted": "month"}
        if query.country:
            params["country"] = query.country.lower()
        if query.remote_only:
            params["work_from_home"] = "true"
        data = await _get_json(
            self.name,
            self.URL,
            params=params,
            ttl=3600,
            wait=40.0,  # a new search can take close to 20 seconds
            attempts=1,  # every try can count against the monthly requests
            transport=self._transport,
            headers={"X-RapidAPI-Key": self._key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"},
        )
        jobs = data.get("data") or []
        if isinstance(jobs, dict):  # newer response shape: {"data": {"jobs": [...]}}
            jobs = jobs.get("jobs") or []
        hits = []
        for j in jobs:
            link = j.get("job_apply_link") or j.get("job_google_link")
            if not j.get("job_title") or not link:
                continue
            title = str(j["job_title"]).strip()
            place = ", ".join(p for p in (j.get("job_city"), j.get("job_country")) if p)
            lo, hi = j.get("job_min_salary"), j.get("job_max_salary")
            salary = j.get("job_salary") or (
                f"{lo:,.0f}-{hi:,.0f} per {str(j.get('job_salary_period') or '').lower()}".strip()
                if lo and hi
                else None
            )
            quals = (j.get("job_highlights") or {}).get("Qualifications") or []
            hits.append(
                JobHit(
                    provider=self.name,
                    # not job_id: the same job gets another one in every search
                    external_id=f"{title} | {link}",
                    title=title,
                    url=str(link),
                    apply_url=j.get("job_apply_link"),
                    company=j.get("employer_name"),
                    location=place or j.get("job_location"),
                    is_remote=j.get("job_is_remote"),
                    description=html_to_text(j.get("job_description"))
                    + "\n"
                    + "\n".join(map(str, quals)),
                    salary=salary,
                    posted_at=_ts(j.get("job_posted_at_datetime_utc")),
                )
            )
        return hits


def get_job_providers() -> list[JobProvider]:
    """Providers named in JOB_PROVIDERS that have what they need (keys)."""
    s = get_settings()
    wanted = [p.strip().lower() for p in s.job_providers.split(",") if p.strip()]
    out: list[JobProvider] = []
    for name in wanted:
        if name == "arbeitnow":
            out.append(ArbeitnowProvider())
        elif name == "remotive":
            out.append(RemotiveProvider())
        elif name == "adzuna" and s.adzuna_app_id and s.adzuna_app_key:
            out.append(AdzunaProvider(s.adzuna_app_id, s.adzuna_app_key, s.adzuna_country))
        elif name == "jsearch" and s.rapidapi_key:
            out.append(JSearchProvider(s.rapidapi_key))
    return out
