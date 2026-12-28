"""Find and rank learning resources for a roadmap stage (chatbot step 7).

Pipeline: search (or the starter list) -> read the facts stated in each result -> rank ->
check the links -> optional AI notes -> keep the best few per skill.

Honesty rules enforced here:
- A URL only ever comes from a search result, the verified open-resource library
  (data/oer_catalog.json) or data/resource_catalog.json, and has to pass the link check.
  Claude refers to results by id and has no way to add a link.
- Cost, duration, level and rating are shown only if the result states them (or the source
  is known to be free). Unknown stays unknown and scores neutrally.
- The ranking is calculated, so the same results always give the same order.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import llm
from app.core.config import PROJECT_ROOT, get_settings
from app.integrations import link_check
from app.integrations.link_check import LinkResult, LinkStatus
from app.integrations.search import SearchError, SearchHit, SearchProvider, get_search_provider
from app.models import (
    Budget,
    OERResource,
    Profile,
    Resource,
    ResourceStatus,
    Roadmap,
    SkillLevel,
    Stage,
    StageStatus,
    User,
)
from app.schemas.resources import ResourceAnnotations
from app.services import oer as oer_service
from app.services import profile_service, taxonomy_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

PROMPT_VERSION = "resources.v1"
CATALOG_PATH = PROJECT_ROOT / "data" / "resource_catalog.json"

MAX_PER_SKILL = 3
MAX_PER_HOST = 2  # variety: no single site fills a skill's list
MAX_WORKSHOPS = 3
LINKS_CHECKED_PER_SKILL = 5
SEARCH_CONCURRENCY = 4
SNIPPET_CHARS = 500
BLOCKED_LINK_PENALTY = 0.9  # an unconfirmed link ranks a little below a confirmed one
OER_CREDIBILITY = 0.9  # curated, link-checked and openly licensed
OER_LESS_SUITED = 0.6  # mostly about another skill, or not in the learner's own language

WEIGHTS = {
    "relevance": 0.35,
    "credibility": 0.25,
    "level": 0.15,
    "cost": 0.15,
    "duration": 0.05,
    "date": 0.05,
}

# domain -> (platform name, credibility 0-1, always free)
SOURCES: dict[str, tuple[str, float, bool]] = {
    "docs.python.org": ("Python documentation", 1.0, True),
    "packaging.python.org": ("Python Packaging Guide", 1.0, True),
    "docs.pytest.org": ("pytest documentation", 1.0, True),
    "fastapi.tiangolo.com": ("FastAPI documentation", 1.0, True),
    "docs.djangoproject.com": ("Django documentation", 1.0, True),
    "flask.palletsprojects.com": ("Flask documentation", 1.0, True),
    "docs.sqlalchemy.org": ("SQLAlchemy documentation", 1.0, True),
    "developer.mozilla.org": ("MDN Web Docs", 1.0, True),
    "react.dev": ("React documentation", 1.0, True),
    "postgresql.org": ("PostgreSQL documentation", 1.0, True),
    "mongodb.com": ("MongoDB", 0.9, False),
    "redis.io": ("Redis documentation", 1.0, True),
    "pandas.pydata.org": ("pandas documentation", 1.0, True),
    "numpy.org": ("NumPy documentation", 1.0, True),
    "matplotlib.org": ("Matplotlib documentation", 1.0, True),
    "seaborn.pydata.org": ("seaborn documentation", 1.0, True),
    "scikit-learn.org": ("scikit-learn documentation", 1.0, True),
    "git-scm.com": ("Git documentation", 1.0, True),
    "docs.github.com": ("GitHub Docs", 1.0, True),
    "docs.docker.com": ("Docker documentation", 1.0, True),
    "owasp.org": ("OWASP", 1.0, True),
    "ocw.mit.edu": ("MIT OpenCourseWare", 1.0, True),
    "learn.microsoft.com": ("Microsoft Learn", 1.0, True),
    "developers.google.com": ("Google for Developers", 1.0, True),
    "cloud.google.com": ("Google Cloud", 0.9, False),
    "aws.amazon.com": ("AWS", 0.9, False),
    "support.microsoft.com": ("Microsoft Support", 0.9, True),
    "khanacademy.org": ("Khan Academy", 0.95, True),
    "freecodecamp.org": ("freeCodeCamp", 0.9, True),
    "coursera.org": ("Coursera", 0.9, False),
    "edx.org": ("edX", 0.9, False),
    "udemy.com": ("Udemy", 0.7, False),
    "pluralsight.com": ("Pluralsight", 0.75, False),
    "datacamp.com": ("DataCamp", 0.75, False),
    "codecademy.com": ("Codecademy", 0.75, False),
    "realpython.com": ("Real Python", 0.8, False),
    "javascript.info": ("The Modern JavaScript Tutorial", 0.85, True),
    "sqlbolt.com": ("SQLBolt", 0.75, True),
    "ubuntu.com": ("Ubuntu", 0.85, True),
    "exercism.org": ("Exercism", 0.75, True),
    "atlassian.com": ("Atlassian", 0.75, True),
    "scrumguides.org": ("The Scrum Guide", 0.85, True),
    "w3schools.com": ("W3Schools", 0.55, False),
}
SEARCH_DOMAINS = [
    d for d in SOURCES if d not in ("support.microsoft.com", "ubuntu.com", "atlassian.com")
]
UNKNOWN_SITE_CREDIBILITY = 0.4
# Never shown: social sites and forums are not courses, and LinkedIn is off limits
# (no automated access, per the project rules).
EXCLUDED_DOMAINS = [
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "tiktok.com",
    "x.com",
    "twitter.com",
    "pinterest.com",
    "reddit.com",
    "quora.com",
]

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DATE_PATTERNS = [
    re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)\b"),
    re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MONTH},?\s+(20\d\d)\b"),
]
_ISO_DATE = re.compile(r"\b(20\d\d)-(\d{2})-(\d{2})\b")
_PRICE = re.compile(r"(?:[$€£]\s?\d[\d,.]*\d|[$€£]\s?\d|\b\d[\d,.]*\s?(?:usd|eur|gbp|sar)\b)", re.I)
_DURATION = re.compile(
    r"\b(\d+(?:\.\d+)?)(?:\s*-\s*\d+)?\s*[- ]?(hours?|hrs?|weeks?|months?)\b"
    r"(?!\s+ago)(?!\s*(?:a|per|each)\s+week)",
    re.I,
)
_RATING = re.compile(
    r"\b([1-4]\.\d|5\.0)\s*(?:/\s*5|out of 5|stars?)\b|\brat(?:ing|ed)\b:?\s*([1-4]\.\d|5\.0)\b",
    re.I,
)
_LEVEL_WORDS = {
    "beginner": re.compile(
        r"\b(beginners?|introduct\w+|intro to|from scratch|getting started|basics|101)\b", re.I
    ),
    "intermediate": re.compile(r"\bintermediate\b", re.I),
    "advanced": re.compile(r"\b(advanced|expert|mastery|mastering)\b", re.I),
}
_WORKSHOP = re.compile(r"\b(workshops?|webinars?|bootcamps?|live class(?:es)?)\b", re.I)
_EVENT = re.compile(r"\b(conferences?|meetups?|summits?|hackathons?)\b|/events?/", re.I)
_COURSE = re.compile(r"\b(courses?|specialization|certificate|nanodegree|class)\b|/learn/", re.I)


# ================================================================ pure helpers
def clean_url_key(url: str) -> str:
    """A comparison key: the same page with tracking parameters or anchors counts as one."""
    parts = urlsplit(url)
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query)
        if not k.lower().startswith(("utm_", "ref", "fbclid", "gclid"))
    ]
    host = (parts.hostname or "").removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), urlencode(query), "")).lower()


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _domain_match(host: str, domains: Any) -> str | None:
    """The listed domain this host belongs to (exact or a real subdomain), if any."""
    parts = host.split(".")
    for i in range(len(parts) - 1):
        candidate = ".".join(parts[i:])
        if candidate in domains:
            return candidate
    return None


def source_info(url: str) -> tuple[str, float, bool]:
    """(platform name, credibility, always free) for a URL."""
    host = _host(url)
    domain = _domain_match(host, SOURCES)
    if domain:
        return SOURCES[domain]
    return host.removeprefix("www."), UNKNOWN_SITE_CREDIBILITY, False


def _one_level(text: str) -> tuple[str | None, bool]:
    """(level, found any). Text naming several levels, like "beginner to advanced", gives None."""
    found = [name for name, rx in _LEVEL_WORDS.items() if rx.search(text)]
    return (found[0] if len(found) == 1 else None), bool(found)


def detect_level(title: str, snippet: str) -> str | None:
    level, found = _one_level(title)
    return level if found else _one_level(snippet)[0]


def detect_cost(text: str) -> tuple[str | None, bool | None]:
    """(label, is_free) as stated in the text; (None, None) when it doesn't say."""
    if re.search(r"\bfree[- ]trial\b|\bfree for \d+ (?:days?|weeks?|months?)\b", text, re.I):
        return "Free trial, then paid", False
    if re.search(r"\b(?:free to audit|audit (?:it |this course )?for free)\b", text, re.I):
        return "Free to audit", True
    price = _PRICE.search(text)
    free = re.search(r"\bfree\b", text, re.I)
    if price and free:
        return None, None  # e.g. "was $49, now free" or a paid upsell: don't guess
    if price:
        return price.group(0).strip(), False
    if free:
        return "Free", True
    return None, None


def detect_duration(text: str, weekly_hours: int) -> tuple[str | None, float | None]:
    """(label, hours). Weeks and months convert at the learner's own weekly pace."""
    match = _DURATION.search(text)
    if not match:
        return None, None
    number, unit = float(match.group(1)), match.group(2).lower()
    if unit.startswith(("hour", "hr")):
        hours = number
    elif unit.startswith("week"):
        hours = number * weekly_hours
    else:
        hours = number * 4 * weekly_hours
    return match.group(0).strip(), hours


def detect_rating(text: str) -> float | None:
    match = _RATING.search(text)
    return float(match.group(1) or match.group(2)) if match else None


def detect_kind(title: str, url: str) -> str:
    path = urlsplit(url).path
    if _WORKSHOP.search(title) or _WORKSHOP.search(path.replace("-", " ")):
        return "workshop"
    if _EVENT.search(title) or _EVENT.search(path):
        return "event"
    if _COURSE.search(title) or _COURSE.search(path):
        return "course"
    return "tutorial"


def event_dates(text: str) -> list[date]:
    """Every calendar date written in the text."""
    found: list[date] = []
    lowered = text.lower()

    def add(year: str, month: int, day: str) -> None:
        try:
            found.append(date(int(year), month, int(day)))
        except ValueError:
            pass

    for m in _DATE_PATTERNS[0].finditer(lowered):
        add(m.group(3), _MONTHS.index(m.group(1)) + 1, m.group(2))
    for m in _DATE_PATTERNS[1].finditer(lowered):
        add(m.group(3), _MONTHS.index(m.group(2)) + 1, m.group(1))
    for m in _ISO_DATE.finditer(lowered):
        add(m.group(1), int(m.group(2)), m.group(3))
    return found


def text_match(terms: list[str], title: str, snippet: str) -> float:
    """1.0 when the skill is named in the title, 0.7 in the snippet, otherwise 0."""

    def has(text: str) -> bool:
        normal = text.lower().replace("-", " ")
        return any(
            re.search(rf"(?<!\w){re.escape(term.replace('-', ' '))}(?!\w)", normal)
            for term in terms
        )

    if has(title):
        return 1.0
    return 0.7 if has(snippet) else 0.0


def build_candidate(
    hit: SearchHit, target: dict[str, Any], weekly_hours: int, today: date
) -> dict[str, Any] | None:
    """Turn a search hit into a candidate using only stated facts; None if it should be dropped."""
    url = hit.url
    if urlsplit(url).scheme not in ("http", "https") or len(url) > 1000 or not hit.title:
        return None
    if _domain_match(_host(url), EXCLUDED_DOMAINS):
        return None
    match = text_match(target["terms"], hit.title, hit.snippet)
    if match == 0:
        return None

    kind = detect_kind(hit.title, url)
    event_start = None
    if kind in ("workshop", "event"):
        dates = event_dates(f"{hit.title} {hit.snippet}")
        upcoming = sorted(d for d in dates if d >= today)
        if dates and not upcoming:
            return None  # the event has already happened
        event_start = upcoming[0] if upcoming else None

    platform, credibility, always_free = source_info(url)
    text = f"{hit.title}. {hit.snippet}"
    cost, is_free = detect_cost(text)
    if always_free and is_free is None:
        cost, is_free = "Free", True
    duration, duration_hours = detect_duration(text, weekly_hours)
    return {
        "url": url,
        "title": hit.title,
        "snippet": hit.snippet[:SNIPPET_CHARS],
        "platform": platform,
        "credibility": credibility,
        "kind": kind,
        "cost": cost,
        "is_free": is_free,
        "duration": duration,
        "duration_hours": duration_hours,
        "level": detect_level(hit.title, hit.snippet),
        "rating": detect_rating(text),
        "event_start": event_start,
        "published": hit.published,
        "match": match,
        "provider_score": hit.score,
        "source": hit.provider or "search",
        "skill_key": target["skill_key"],
        "skill_name": target["name"],
    }


def score_candidate(
    c: dict[str, Any], target: dict[str, Any], budget: Budget, today: date
) -> tuple[float, dict[str, float]]:
    """Score 0-100 from weighted factors, each 0-1. Unknown facts score a neutral value."""
    provider = c["provider_score"] if c["provider_score"] is not None else 0.5
    relevance = 0.7 * c["match"] + 0.3 * min(max(provider, 0.0), 1.0)

    credibility = c["credibility"]
    if c["rating"] is not None:
        credibility = 0.8 * credibility + 0.2 * (c["rating"] / 5)

    wanted = SkillLevel(target["to"]).rank
    if c["level"] is None:
        level = 0.5
    else:
        level = {0: 1.0, 1: 0.5}.get(abs(SkillLevel(c["level"]).rank - wanted), 0.1)

    if c["is_free"] is True:
        cost = 1.0
    elif c["is_free"] is None:
        cost = 0.5
    else:
        cost = 0.1 if budget == Budget.FREE else 0.6

    if c["duration_hours"] is None:
        duration = 0.5
    else:
        ratio = c["duration_hours"] / max(target["hours"], 1)
        duration = 1.0 if 0.5 <= ratio <= 2 else 0.3

    recency = 0.5
    if c["event_start"] is not None:
        recency = 1.0
    elif c["published"]:
        recency = _published_score(c["published"], today)

    factors = {
        "relevance": round(relevance, 2),
        "credibility": round(credibility, 2),
        "level": level,
        "cost": cost,
        "duration": duration,
        "date": recency,
    }
    return round(sum(WEIGHTS[k] * v for k, v in factors.items()) * 100, 1), factors


def _published_score(published: str, today: date) -> float:
    years = re.findall(r"\b(20\d\d)\b", published)
    if not years:
        return 0.5
    return 1.0 if today.year - int(years[0]) <= 2 else 0.4


def why_text(c: dict[str, Any], factors: dict[str, float], target: dict[str, Any]) -> str:
    """A plain explanation built from the same facts that produced the score."""
    reasons = [f"Covers {target['name']}"]
    if c["credibility"] >= 0.95:
        reasons.append(f"from an official source ({c['platform']})")
    elif c["credibility"] >= 0.7:
        reasons.append(f"from a well-known platform ({c['platform']})")
    if factors["level"] == 1.0:
        reasons.append(f"aimed at {target['to']} level, your target here")
    if c.get("license"):
        reasons.append(f"free and openly licensed ({oer_service.license_label(c['license'])})")
    elif c["is_free"] is True:
        reasons.append("free")
    if c["event_start"] is not None:
        reasons.append(f"takes place on {c['event_start'].isoformat()}")
    return ", ".join(reasons) + "."


def best_first(c: dict[str, Any]) -> tuple[float, int, str]:
    """Sort key: the score, then the open library's own order, then the address."""
    return -c["score"], c.get("order", 0), c["url"]


def select_top(candidates: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Best first, one entry per page, and not too many from one site."""
    chosen: list[dict[str, Any]] = []
    seen: set[str] = set()
    hosts: dict[str, int] = {}
    for c in sorted(candidates, key=best_first):
        key, host = clean_url_key(c["url"]), _host(c["url"]).removeprefix("www.")
        if key in seen or hosts.get(host, 0) >= MAX_PER_HOST:
            continue
        seen.add(key)
        hosts[host] = hosts.get(host, 0) + 1
        chosen.append(c)
        if len(chosen) == limit:
            break
    return chosen


def skill_query(target: dict[str, Any], language: str | None) -> str:
    """The search text. Holds only skill and level, never anything personal about the user."""
    name = re.sub(r"\s*\([^)]*\)", "", target["name"]).strip()
    if target.get("category") == "Python" and "python" not in name.lower():
        name = f"Python {name}"
    level = "" if target["to"] == "none" else f"{target['to']} "
    query = f"{name} {level}course tutorial"
    if language and language.strip().lower() not in ("english", "en"):
        query += f" in {language.strip()}"
    return query


@lru_cache
def _catalog() -> dict[str, list[dict[str, Any]]]:
    return dict(json.loads(CATALOG_PATH.read_text(encoding="utf-8")))


def starter_candidates(
    target: dict[str, Any], weekly_hours: int, today: date
) -> list[dict[str, Any]]:
    """Candidates from the curated starter list, used when web search can't supply any."""
    out = []
    for entry in _catalog().get(target["skill_key"], []):
        hit = SearchHit(title=entry["title"], url=entry["url"], provider="starter_list")
        c = build_candidate(hit, {**target, "terms": [entry["title"].lower()]}, weekly_hours, today)
        if c:
            c["level"] = entry.get("level")
            c["kind"] = entry.get("kind", c["kind"])
            out.append(c)
    return out


def oer_candidates(
    entries: list[OERResource], target: dict[str, Any], weekly_hours: int, today: date
) -> list[dict[str, Any]]:
    """Candidates from the open library. Its curated level, cost and licence are stated facts.

    `entries` starts with the learner's own language, which ranks above the other one.
    """
    out = []
    first = entries[0].language if entries else ""
    listed = sorted(entries, key=lambda e: (e.language != first, oer_service.place(e.key)))
    for order, e in enumerate(listed):
        hit = SearchHit(title=e.title, url=e.url, snippet=e.description, provider="oer")
        c = build_candidate(hit, {**target, "terms": [e.title.lower()]}, weekly_hours, today)
        if c:
            if oer_service.main_skill(e.key) not in ("", target["skill_key"]):
                c["match"] *= OER_LESS_SUITED
            if e.language != first:
                c["match"] *= OER_LESS_SUITED
            c.update(
                order=order,
                platform=e.provider,
                credibility=max(c["credibility"], OER_CREDIBILITY),
                kind=e.resource_type,
                level=e.level.value,
                cost=e.cost,
                is_free=True,
                license=e.license,
                license_url=e.license_url,
                oer_key=e.key,
                oer_format=e.format.value,
            )
            out.append(c)
    return out


# ================================================================ network steps
async def _search_skill(
    provider: SearchProvider, target: dict[str, Any], language: str | None
) -> list[SearchHit]:
    """Trusted learning sites first; widen to the open web only if they have too little."""
    query = skill_query(target, language)
    hits = await provider.search(query, include_domains=SEARCH_DOMAINS)
    if len(hits) < 2:
        hits += await provider.search(query, exclude_domains=EXCLUDED_DOMAINS)
    return hits


async def collect_candidates(
    provider: SearchProvider | None,
    targets: list[dict[str, Any]],
    profile: Profile,
    weekly_hours: int,
    today: date,
    oer: dict[str, list[OERResource]] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]], bool, bool]:
    """Search every skill and add the open library's matches.

    Returns (per skill, workshops, used starter list, search failed). The starter list only fills
    a skill that neither search nor the open library could supply.
    """
    semaphore = asyncio.Semaphore(SEARCH_CONCURRENCY)
    language = profile.preferred_language
    failed = False

    async def one(target: dict[str, Any]) -> tuple[str, list[SearchHit]]:
        nonlocal failed
        if provider is None:
            return target["skill_key"], []
        async with semaphore:
            try:
                return target["skill_key"], await _search_skill(provider, target, language)
            except SearchError as exc:
                logger.warning("Resource search failed: %s", exc)
                failed = True
                return target["skill_key"], []

    results = dict(await asyncio.gather(*(one(t) for t in targets)))

    per_skill: dict[str, list[dict[str, Any]]] = {}
    used_starter = False
    for target in targets:
        hits = results[target["skill_key"]]
        built = [build_candidate(h, target, weekly_hours, today) for h in hits]
        candidates = [c for c in built if c and c["kind"] not in ("workshop", "event")]
        open_ones = (oer or {}).get(target["skill_key"], [])
        candidates += oer_candidates(open_ones, target, weekly_hours, today)
        if not candidates:
            candidates = starter_candidates(target, weekly_hours, today)
            used_starter = used_starter or bool(candidates)
        per_skill[target["skill_key"]] = candidates

    workshops: list[dict[str, Any]] = []
    if provider is not None and not failed:
        workshops = await _search_workshops(provider, targets, weekly_hours, today)
    return per_skill, workshops, used_starter, failed


async def _search_workshops(
    provider: SearchProvider, targets: list[dict[str, Any]], weekly_hours: int, today: date
) -> list[dict[str, Any]]:
    """One search per stage for upcoming workshops and events on the stage's top skills."""
    names = [re.sub(r"\s*\([^)]*\)", "", t["name"]).strip() for t in targets[:3]]
    query = f"online workshop webinar {' '.join(names)} {today.year}"
    try:
        hits = await provider.search(query, exclude_domains=EXCLUDED_DOMAINS)
    except SearchError as exc:
        logger.warning("Workshop search failed: %s", exc)
        return []
    found = []
    for hit in hits:
        for target in targets:
            c = build_candidate(hit, target, weekly_hours, today)
            if c and c["kind"] in ("workshop", "event"):
                found.append(c)
                break
    return found


async def annotate(
    candidates: list[dict[str, Any]], targets: dict[str, dict[str, Any]], profile: Profile
) -> list[dict[str, Any]]:
    """Let Claude filter irrelevant results and fill stated facts. Links and order are untouched."""
    payload = [
        {
            "id": i,
            "skill": c["skill_name"],
            "target_level": targets[c["skill_key"]]["to"],
            "title": c["title"],
            "site": c["platform"],
            "snippet": c["snippet"],
        }
        for i, c in enumerate(candidates)
    ]
    # Keep untrusted text from closing the fence below.
    body = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    content = (
        f"Write in: {profile.preferred_language or 'English'}\n"
        f"Learner status: {profile.status.value if profile.status else 'not stated'}\n\n"
        f"<search_results>\n{body}\n</search_results>"
    )
    try:
        result = await llm.parse_structured(
            ResourceAnnotations,
            system=llm.load_prompt(PROMPT_VERSION),
            content=content,
            effort="low",
        )
    except llm.LLMError as exc:
        logger.warning("Resource notes failed, using calculated text: %s", exc)
        return candidates
    return apply_annotations(candidates, result)


def _grounded(value: str, snippet: str) -> bool:
    """A claimed price or duration must use numbers that really appear in the snippet."""
    numbers = re.findall(r"\d+(?:\.\d+)?", value)
    if numbers:
        return all(n in snippet for n in numbers)
    return value.split()[0].lower() in snippet.lower() if value.strip() else False


def apply_annotations(
    candidates: list[dict[str, Any]], result: ResourceAnnotations
) -> list[dict[str, Any]]:
    """Merge Claude's notes. It only fills blanks; unknown ids and unstated facts are ignored."""
    notes = {n.id: n for n in result.items}
    kept = []
    for i, c in enumerate(candidates):
        note = notes.get(i)
        if note is None:
            kept.append(c)
            continue
        if not note.relevant:
            continue
        if c["level"] is None and note.level:
            c["level"] = note.level
        if c["cost"] is None and note.cost and _grounded(note.cost, c["snippet"]):
            c["cost"], c["is_free"] = note.cost[:60], note.is_free
        if c["duration"] is None and note.duration and _grounded(note.duration, c["snippet"]):
            c["duration"] = note.duration[:60]
        if note.why_chosen.strip():
            c["why_ai"] = note.why_chosen.strip()[:400]
        kept.append(c)
    return kept


# ================================================================ DB workflow
class ResourceError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


async def get_stage(db: AsyncSession, user: User, stage_id: str) -> Stage | None:
    """The stage, only if it belongs to this user."""
    result = await db.execute(
        select(Stage)
        .join(Roadmap, Stage.roadmap_id == Roadmap.id)
        .where(Stage.id == stage_id, Roadmap.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def _build_targets(db: AsyncSession, stage: Stage) -> list[dict[str, Any]]:
    skills = await taxonomy_service.skill_map(db)
    targets = []
    for t in stage.skill_targets:
        skill = skills.get(t["skill_key"])
        name = re.sub(r"\s*\([^)]*\)", "", t["name"]).strip().lower()
        terms = [name, *(skill.alias_list if skill else [])]
        targets.append({**t, "terms": terms, "category": skill.category if skill else None})
    return targets


async def find_for_stage(
    db: AsyncSession, user: User, stage: Stage, page_lang: str = "en"
) -> dict[str, Any]:
    """Search, rank, verify and save resources for one stage."""
    if stage.status == StageStatus.COMPLETED or not stage.skill_targets:
        raise ResourceError("This stage has nothing left to learn.", 409)
    profile = await profile_service.get_or_create_profile(db, user)
    roadmap = await db.get(Roadmap, stage.roadmap_id)
    weekly_hours = roadmap.weekly_hours if roadmap else (profile.weekly_hours or 5)
    today = date.today()
    targets = await _build_targets(db, stage)
    by_key = {t["skill_key"]: t for t in targets}

    existing = list(
        (await db.execute(select(Resource).where(Resource.stage_id == stage.id))).scalars()
    )
    # By page, not by skill: one course can teach several skills, and a resource the learner
    # chose or dismissed must not come back under another skill of the same stage.
    keep_urls = {clean_url_key(r.url) for r in existing if r.status != ResourceStatus.SUGGESTED}

    provider = get_search_provider()
    languages = oer_service.offered_languages(profile.preferred_language, page_lang)
    oer = await oer_service.by_skill(db, list(by_key), languages)
    per_skill, workshops, used_starter, failed = await collect_candidates(
        provider, targets, profile, weekly_hours, today, oer
    )

    def rank(cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
        fresh = [c for c in cands if clean_url_key(c["url"]) not in keep_urls]
        for c in fresh:
            target = by_key[c["skill_key"]]
            c["score"], c["factors"] = score_candidate(c, target, profile.budget, today)
        # A free-only learner never sees something known to be paid.
        if profile.budget == Budget.FREE:
            fresh = [c for c in fresh if c["is_free"] is not False]
        return sorted(fresh, key=best_first)

    # Chosen as the final list is, so one site with many pages can't use up the places.
    pools = {k: select_top(rank(c), LINKS_CHECKED_PER_SKILL) for k, c in per_skill.items()}
    workshop_pool = rank(workshops)[:LINKS_CHECKED_PER_SKILL]

    to_check = [c["url"] for pool in pools.values() for c in pool]
    to_check += [c["url"] for c in workshop_pool]
    links = await link_check.check_many(to_check) if to_check else {}
    dropped = sum(1 for r in links.values() if r.status == LinkStatus.DEAD)

    def verified(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [c for c in (_with_link(c, links[c["url"]]) for c in pool) if c]

    alive = [c for pool in pools.values() for c in verified(pool)]
    alive_workshops = verified(workshop_pool)

    ai_used = False
    all_alive = alive + alive_workshops
    # A local model needs about 10 seconds for each of some 60 results: the calculated text is used.
    if all_alive and llm.llm_configured() and get_settings().llm_provider != "ollama":
        survivors = await annotate(all_alive, by_key, profile)
        ai_used = any("why_ai" in c for c in survivors)
        ids = {id(c) for c in survivors}
        alive = [c for c in alive if id(c) in ids]
        alive_workshops = [c for c in alive_workshops if id(c) in ids]

    chosen: list[dict[str, Any]] = []
    used: set[str] = set()  # each page is listed under one skill only
    for key in by_key:
        top = select_top(
            [
                _rescored(c, by_key, profile, today)
                for c in alive
                if c["skill_key"] == key and clean_url_key(c["url"]) not in used
            ],
            MAX_PER_SKILL,
        )
        if top:
            top[0]["primary"] = True
        used.update(clean_url_key(c["url"]) for c in top)
        chosen += top
    chosen += select_top(
        [_rescored(c, by_key, profile, today) for c in alive_workshops], MAX_WORKSHOPS
    )

    now = datetime.now(UTC)
    if chosen:
        # Only now replace the old suggestions, so a failed search can't empty the page.
        await db.execute(
            delete(Resource).where(
                Resource.stage_id == stage.id, Resource.status == ResourceStatus.SUGGESTED
            )
        )
    rows = [_to_row(c, user, stage, by_key, now) for c in chosen]
    db.add_all(rows)
    await log_action(
        db,
        "resources.searched",
        user_id=user.id,
        entity_type="stage",
        entity_id=stage.id,
        details={
            "provider": provider.name if provider else None,
            "found": len(rows),
            "links_dropped": dropped,
            "used_starter_list": used_starter,
            "open_resources": sum(1 for c in chosen if c.get("license")),
            "search_failed": failed,
            "ai_notes": ai_used,
        },
    )
    await db.commit()
    return {
        "found": len(rows),
        "links_dropped": dropped,
        "open_resources": sum(1 for c in chosen if c.get("license")),
        "used_starter_list": used_starter,
        "search_failed": failed,
        "resources": rows,
    }


def _with_link(c: dict[str, Any], link: LinkResult) -> dict[str, Any] | None:
    if link.status == LinkStatus.DEAD:
        return None
    return {**c, "url": link.final_url, "link": link.status.value}


def _rescored(
    c: dict[str, Any], by_key: dict[str, dict[str, Any]], profile: Profile, today: date
) -> dict[str, Any]:
    """Score again after the link check and AI notes, which may have added facts."""
    score, factors = score_candidate(c, by_key[c["skill_key"]], profile.budget, today)
    if c["link"] == LinkStatus.BLOCKED.value:
        score = round(score * BLOCKED_LINK_PENALTY, 1)
    return {**c, "score": score, "factors": factors}


def _to_row(
    c: dict[str, Any],
    user: User,
    stage: Stage,
    by_key: dict[str, dict[str, Any]],
    now: datetime,
) -> Resource:
    event = c["event_start"]
    return Resource(
        user_id=user.id,
        stage_id=stage.id,
        skill_key=c["skill_key"],
        title=c["title"][:300],
        platform=c["platform"][:120],
        url=c["url"][:1000],
        kind=c["kind"],
        cost=c["cost"],
        is_free=c["is_free"],
        duration=c["duration"],
        level=SkillLevel(c["level"]) if c["level"] else None,
        rating=c["rating"],
        # Only the day is known; Phase 5 must confirm the time before scheduling.
        event_start=datetime(event.year, event.month, event.day, tzinfo=UTC) if event else None,
        why_chosen=c.get("why_ai") or why_text(c, c["factors"], by_key[c["skill_key"]]),
        score=c["score"],
        url_verified_at=now if c["link"] == LinkStatus.OK.value else None,
        raw={
            "source": c["source"],
            "link": c["link"],
            "checked_at": now.isoformat(),
            "primary": bool(c.get("primary")),
            "factors": c["factors"],
            "ai_notes": "why_ai" in c,
            "snippet": c["snippet"],
            **(
                {
                    "oer": {
                        "key": c["oer_key"],
                        "license": c["license"],
                        "license_url": c["license_url"],
                        "format": c["oer_format"],
                    }
                }
                if c.get("license")
                else {}
            ),
        },
    )


async def list_for_stage(
    db: AsyncSession, stage: Stage, *, free_only: bool = False
) -> list[Resource]:
    query = select(Resource).where(
        Resource.stage_id == stage.id, Resource.status != ResourceStatus.DISMISSED
    )
    if free_only:
        query = query.where(Resource.is_free.is_(True))
    return list((await db.execute(query.order_by(Resource.score.desc()))).scalars())


def group_by_skill(stage: Stage, resources: list[Resource]) -> dict[str, Any]:
    """Page structure: learning resources under each of the stage's skills, then workshops."""
    workshops = [r for r in resources if r.kind in ("workshop", "event")]
    groups = []
    for target in stage.skill_targets:
        items = [
            r
            for r in resources
            if r.skill_key == target["skill_key"] and r.kind not in ("workshop", "event")
        ]
        items.sort(key=lambda r: (not r.is_primary, -r.score))
        groups.append({"target": target, "items": items})
    return {"groups": groups, "workshops": workshops}


async def counts_by_stage(db: AsyncSession, stage_ids: list[str]) -> dict[str, int]:
    if not stage_ids:
        return {}
    result = await db.execute(
        select(Resource.stage_id, func.count())
        .where(Resource.stage_id.in_(stage_ids), Resource.status != ResourceStatus.DISMISSED)
        .group_by(Resource.stage_id)
    )
    return {str(stage_id): int(n) for stage_id, n in result.all()}


async def get_resource(db: AsyncSession, user: User, resource_id: str) -> Resource | None:
    """The resource, only if it belongs to this user."""
    result = await db.execute(
        select(Resource).where(Resource.id == resource_id, Resource.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def top_for_stage(db: AsyncSession, stage: Stage, limit: int = 6) -> list[dict[str, Any]]:
    """The recommended resource per skill, as facts for the coach's profile snapshot."""
    items = [r for r in await list_for_stage(db, stage) if r.is_primary][:limit]
    return [
        {"skill": r.skill_key, "title": r.title, "url": r.url, "cost": r.cost or "not stated"}
        for r in items
    ]
