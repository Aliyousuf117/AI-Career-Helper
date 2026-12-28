"""Job matching (chatbot step 10): fetch from legal providers, score against the user, explain.

Everything here is deterministic and grounded in the job text and the user's own records:
- skills a job asks for = taxonomy skills whose names/aliases appear in its title, tags or text;
- score (0-100) = skill fit 50 % + title fit with the target role 25 % + seniority vs the user's
  experience 15 % + location/remote 10 %;
- unrelated jobs are dropped (the title must match the role, or the job must mention at least
  two of the role's skills with a related title);
- the explanation only states facts computed here (which skills match, which are missing).
Search queries sent to providers hold only the role and the location the user typed.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.integrations import jobs as jobs_int
from app.integrations.jobs import JobHit, JobQuery
from app.models import (
    Experience,
    ExperienceKind,
    JobMatch,
    JobMatchStatus,
    JobPosting,
    Role,
    StageStatus,
    User,
)
from app.models.base import utcnow
from app.services import gap_analysis, profile_service, taxonomy_service
from app.services import roadmap as roadmap_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

READY_THRESHOLD = 60  # readiness % from the gap analysis
MAX_MATCHES = 25
MIN_SCORE = 35.0
PRIOR = 2  # pseudo-skills at a neutral 0.5 fit, so a listing naming one skill can't score 100 %
RANK = {"none": 0, "beginner": 1, "intermediate": 2, "advanced": 3}
GENERIC_TITLE_WORDS = {"developer", "engineer", "programmer", "analyst", "specialist", "consultant"}
FILLER = {"junior", "senior", "the", "and", "of", "for", "with", "a", "an", "-", "&"}
SENIOR = re.compile(r"\b(senior|sr|lead|principal|staff|head|director|architect|manager)\b", re.I)
JUNIOR = re.compile(
    r"\b(junior|jr|graduate|entry[- ]level|intern|internship|trainee|apprentice|werkstudent|"
    r"working student|praktikum|praktikant|student)\b",
    re.I,
)
# Words that make a title clearly a different profession, even if it shares "engineer".
OTHER_FIELDS = re.compile(
    r"\b(mechanical|electrical|civil|chemical|legal|sales|marketing|recruit\w*|nurse|"
    r"customer service|accountant|hr)\b",
    re.I,
)


class JobsError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ================================================================ pure scoring
@dataclass
class Person:
    levels: dict[str, tuple[str, bool]]  # skill_key -> (level, verified)
    requirements: dict[str, str]  # role skill_key -> minimum level
    names: dict[str, str]  # skill_key -> display name
    role_name: str
    role_aliases: list[str]
    location: str | None
    years: float
    student: bool
    core_skills: set[str] = field(default_factory=set)  # the role's most important skills


@dataclass
class Scored:
    score: float
    keep: bool
    matched: list[str]
    partial: list[str]
    missing: list[str]
    explanation: str
    parts: dict[str, float] = field(default_factory=dict)


def _norm(text: str) -> str:
    text = re.sub(r"\(.*?\)", " ", text.lower())
    return " ".join(re.findall(r"[a-z0-9+#.]+", text))


def title_fit(title: str, role_name: str, aliases: list[str]) -> float:
    t = f" {_norm(title)} "
    phrases = [p for p in (_norm(x) for x in [role_name, *aliases]) if p]
    if any(f" {p} " in t for p in phrases):
        return 1.0
    words = {w for p in phrases for w in p.split()} - FILLER
    distinctive = words - GENERIC_TITLE_WORDS
    tokens = set(t.split())
    has_distinct, has_generic = (
        bool(distinctive & tokens),
        bool(GENERIC_TITLE_WORDS & words & tokens),
    )
    if OTHER_FIELDS.search(title) and not has_distinct:
        return 0.0
    if has_distinct and has_generic:
        return 0.8
    if has_distinct:
        return 0.5
    return 0.3 if has_generic else 0.0


def seniority_fit(title: str, years: float, student: bool) -> tuple[float, str | None]:
    if JUNIOR.search(title):
        return 1.0, "Entry-level role" + (", a good fit for a student." if student else ".")
    if SENIOR.search(title):
        if years >= 4:
            return 0.8, None
        return 0.2, "Senior role: it likely asks for more experience than your profile shows."
    return (0.6, None) if student or years < 1 else (0.8, None)


def location_fit(
    job_location: str | None, is_remote: bool | None, user_location: str | None
) -> tuple[float, str]:
    if is_remote:
        return 1.0, "Remote"
    if not job_location:
        return 0.6, "Location not stated"
    if user_location:
        parts = [p.strip().lower() for p in user_location.split(",") if p.strip()]
        if any(p and p in job_location.lower() for p in parts):
            return 1.0, f"In {job_location}"
        return 0.3, f"In {job_location} (would mean relocating)"
    return 0.6, f"In {job_location}"


def job_level(title: str) -> str:
    """The level a listing probably expects for its skills, from its seniority."""
    if JUNIOR.search(title):
        return "beginner"
    return "advanced" if SENIOR.search(title) else "intermediate"


def score_job(hit: JobHit, job_skills: list[str], person: Person) -> Scored:
    rel = title_fit(hit.title, person.role_name, person.role_aliases)
    expected = job_level(hit.title)
    matched, partial, missing = [], [], []
    credit = 0.0
    for key in job_skills:
        role_need = person.requirements.get(key, "beginner")
        need = (
            min(role_need, expected, key=RANK.__getitem__)
            if key in person.requirements
            else "beginner"
        )
        level, verified = person.levels.get(key, ("none", False))
        if RANK[level] >= RANK[need]:
            matched.append(key)
            credit += 1.0 if verified else 0.85
        elif RANK[level] > 0:
            partial.append(key)
            credit += 0.5
        else:
            missing.append(key)
    # With only a few skills named, pull the fit towards neutral (0.5) instead of trusting it fully.
    fit = (credit + 0.5 * PRIOR) / (len(job_skills) + PRIOR)
    role_skills = [k for k in job_skills if k in person.requirements]
    sen, sen_note = seniority_fit(hit.title, person.years, person.student)
    loc, loc_note = location_fit(hit.location, hit.is_remote, person.location)
    score = 100 * (0.5 * fit + 0.25 * rel + 0.15 * sen + 0.10 * loc)
    if SENIOR.search(hit.title) and not JUNIOR.search(hit.title) and person.years < 2:
        score *= 0.75  # a senior post is rarely realistic with under two years of experience
    score = round(score, 1)
    related = rel >= 0.3 and len(role_skills) >= 2 and bool(person.core_skills & set(job_skills))
    keep = (rel >= 0.8 or related) and score >= MIN_SCORE

    name = person.names.get
    lines = []  # i18n._job_explanation rebuilds these sentences in Arabic: change both together
    if rel >= 0.8:
        lines.append(f"The title matches your target role ({person.role_name}).")
    elif role_skills:
        n = f"{len(role_skills)} skill" + ("" if len(role_skills) == 1 else "s")
        lines.append(f"It asks for {n} from your target role ({person.role_name}).")
    if job_skills:
        have = [
            name(k, k) + (" (verified)" if person.levels.get(k, ("", False))[1] else "")
            for k in matched
        ]
        lines.append(
            f"You have {len(matched)} of the {len(job_skills)} skills it mentions"
            + (f": {', '.join(have)}." if have else ".")
        )
        if partial:
            lines.append(
                "Below the level it likely needs: " + ", ".join(name(k, k) for k in partial) + "."
            )
        if missing:
            lines.append("Still missing: " + ", ".join(name(k, k) for k in missing) + ".")
    else:
        lines.append("The listing doesn't name specific skills we can compare; read it to judge.")
    if sen_note:
        lines.append(sen_note)
    lines.append(loc_note + ".")
    return Scored(
        score,
        keep,
        matched,
        partial,
        missing,
        " ".join(lines),
        {"skills": round(fit, 2), "title": rel, "seniority": sen, "location": loc},
    )


def linkedin_search_url(keywords: str, location: str | None = None) -> str:
    """A LinkedIn job *search* link for the user to open themselves (no scraping, no API)."""

    def link(size: int) -> str:
        params = {"keywords": keywords.strip()[:size]}
        if location:
            params["location"] = location.strip()[:size]
        return "https://www.linkedin.com/jobs/search/?" + urlencode(params)

    # One non-Latin letter takes 6 to 12 characters in a link, and the column holds 1000.
    full = link(100)
    return full if len(full) <= 1000 else link(35)


def years_of_experience(experiences: list[Experience], today: date) -> float:
    total = 0.0
    for x in experiences:
        if x.kind not in (ExperienceKind.WORK, ExperienceKind.FREELANCE, ExperienceKind.INTERNSHIP):
            continue
        if not x.start_date:
            total += 0.5 if x.kind == ExperienceKind.INTERNSHIP else 1.0
            continue
        span = ((x.end_date or today) - x.start_date).days / 365.25
        total += max(0.0, span) * (0.5 if x.kind == ExperienceKind.INTERNSHIP else 1.0)
    return round(total, 1)


# ================================================================ DB workflow
async def readiness(db: AsyncSession, user: User) -> dict[str, Any]:
    """How ready the user is for the target role, computed now (not from the stored roadmap)."""
    profile = await profile_service.get_or_create_profile(db, user)
    role = await taxonomy_service.match_role(db, profile.target_role or profile.target_field)
    roadmap = await roadmap_service.active_roadmap(db, user)
    if role is None and roadmap and roadmap.role_key:
        role = await taxonomy_service.get_role(db, roadmap.role_key)
    all_done = bool(
        roadmap
        and roadmap.stages
        and all(s.status == StageStatus.COMPLETED for s in roadmap.stages)
    )
    if role is None:
        return {
            "role": None,
            "readiness": None,
            "ready": False,
            "all_stages_done": all_done,
            "missing": [],
        }
    report = await gap_analysis.gap_report(db, user, profile, role)
    missing = [i["name"] for i in report["items"] if i["is_core"] and i["status"] != "met"][:6]
    return {
        "role": role,
        "readiness": report["readiness"],
        "ready": all_done or report["readiness"] >= READY_THRESHOLD,
        "all_stages_done": all_done,
        "missing": missing,
    }


async def _person(db: AsyncSession, user: User, role: Role) -> Person:
    profile = await profile_service.get_or_create_profile(db, user)
    reqs = await taxonomy_service.role_requirements(db, role)
    held = await taxonomy_service.user_skills(db, user.id)
    exps = list(
        (await db.execute(select(Experience).where(Experience.user_id == user.id))).scalars()
    )
    skills = await taxonomy_service.all_skills(db)
    return Person(
        levels={u.skill.key: (u.level.value, bool(u.verified)) for u in held},
        requirements={r.skill.key: r.min_level.value for r in reqs},
        names={s.key: s.name for s in skills},
        role_name=role.name,
        role_aliases=[a.strip() for a in (role.aliases or "").split(",") if a.strip()],
        location=profile.location,
        years=years_of_experience(exps, date.today()),
        student=bool(profile.status and profile.status.value == "student"),
        core_skills={
            r.skill.key for r in sorted((r for r in reqs if r.is_core), key=lambda r: -r.weight)[:3]
        },
    )


async def search(
    db: AsyncSession, user: User, *, keywords: str | None, location: str | None, remote_only: bool
) -> dict[str, Any]:
    ready = await readiness(db, user)
    role: Role | None = ready["role"]
    if role is None:
        raise JobsError(
            "Set a target role first (Profile or Roadmap), so jobs can be compared with it.", 409
        )
    providers = jobs_int.get_job_providers()
    if not providers:
        raise JobsError("No job source is switched on (see JOB_PROVIDERS in .env).", 503)
    query = JobQuery(
        keywords=(keywords or role.name).strip()[:100],
        location=(location or "").strip()[:100] or None,
        remote_only=remote_only,
    )
    results = await asyncio.gather(*(p.search(query) for p in providers), return_exceptions=True)
    failed, counts, hits = [], {}, []
    for p, res in zip(providers, results, strict=True):
        if isinstance(res, BaseException):
            logger.warning("job provider %s failed: %s", p.name, res)
            failed.append(p.attribution.name)
            continue
        counts[p.name] = len(res)
        hits.extend(res)

    person = await _person(db, user, role)
    skills = await taxonomy_service.all_skills(db)
    scored: list[tuple[JobHit, list[str], Scored]] = []
    for hit in hits:
        text = f"{hit.title}\n{' '.join(hit.tags)}\n{hit.description}"
        job_skills = list(taxonomy_service.find_skills_in_text(text, skills))
        s = score_job(hit, job_skills, person)
        if s.keep:
            scored.append((hit, job_skills, s))
    scored.sort(key=lambda x: -x[2].score)
    # The same post is often listed once per country or board: keep the best-scoring copy.
    seen: set[tuple[str, str]] = set()
    unique = []
    for item in scored:
        same_job = (item[0].provider, item[0].external_id)
        key = (_norm(item[0].title), (item[0].company or "").strip().lower())
        if same_job not in seen and key not in seen:
            seen |= {same_job, key}
            unique.append(item)
    scored = unique[:MAX_MATCHES]

    existing = {
        (m.job.provider, m.job.external_id): m
        for m in (
            await db.execute(
                select(JobMatch)
                .options(selectinload(JobMatch.job))
                .where(JobMatch.user_id == user.id)
            )
        ).scalars()
    }
    keep_ids: set[str] = set()
    added = 0
    for hit, job_skills, s in scored:
        old = existing.get((hit.provider, hit.external_id))
        if old is not None and old.status == JobMatchStatus.DISMISSED:
            continue  # the user said "not for me"
        job = await _upsert_posting(db, hit, job_skills)
        match = old or JobMatch(user_id=user.id, job_id=job.id)
        match.score = s.score
        match.matched_skills = [person.names.get(k, k) for k in s.matched]
        match.missing_skills = [f"{person.names.get(k, k)} (level up)" for k in s.partial] + [
            person.names.get(k, k) for k in s.missing
        ]
        match.explanation = s.explanation
        match.linkedin_search_url = linkedin_search_url(
            hit.title, None if hit.is_remote else (hit.location or person.location)
        )
        if old is None:
            db.add(match)
            added += 1
        await db.flush()
        keep_ids.add(match.id)
    if scored:  # an empty search keeps the old list
        await db.execute(
            delete(JobMatch).where(
                JobMatch.user_id == user.id,
                JobMatch.status == JobMatchStatus.SUGGESTED,
                JobMatch.id.not_in(keep_ids or {""}),
            )
        )
    await log_action(
        db,
        "jobs.searched",
        user_id=user.id,
        entity_type="job_match",
        details={
            "providers": counts,
            "failed": failed,
            "kept": len(scored),
            "remote_only": remote_only,
        },
    )
    await db.commit()
    return {
        "found": sum(counts.values()),
        "kept": len(scored),
        "new": added,
        "failed": failed,
        "providers": [p.attribution.name for p in providers],
    }


async def _upsert_posting(db: AsyncSession, hit: JobHit, job_skills: list[str]) -> JobPosting:
    job = (
        await db.execute(
            select(JobPosting).where(
                JobPosting.provider == hit.provider, JobPosting.external_id == hit.external_id
            )
        )
    ).scalar_one_or_none() or JobPosting(provider=hit.provider, external_id=hit.external_id)
    job.title = hit.title[:300]
    job.company = (hit.company or "")[:255] or None
    job.location = (hit.location or "")[:255] or None
    job.is_remote = hit.is_remote
    job.url = hit.url[:1000]
    job.apply_url = (hit.apply_url or "")[:1000] or None
    job.description = hit.description[:20000]
    job.skills = job_skills
    job.salary = (hit.salary or "")[:120] or None
    job.posted_at = hit.posted_at
    job.raw = {"tags": hit.tags[:20], "fetched_at": utcnow().isoformat()}
    db.add(job)
    await db.flush()
    return job


async def list_matches(db: AsyncSession, user: User, *, saved_only: bool = False) -> list[JobMatch]:
    stmt = (
        select(JobMatch)
        .options(selectinload(JobMatch.job))
        .where(JobMatch.user_id == user.id, JobMatch.status != JobMatchStatus.DISMISSED)
    )
    if saved_only:
        stmt = stmt.where(JobMatch.status != JobMatchStatus.SUGGESTED)
    result = await db.execute(stmt.order_by(JobMatch.score.desc()))
    return list(result.scalars())


async def get_match(db: AsyncSession, user: User, match_id: str) -> JobMatch | None:
    result = await db.execute(
        select(JobMatch)
        .options(selectinload(JobMatch.job))
        .where(JobMatch.id == match_id, JobMatch.user_id == user.id)
    )
    return result.scalar_one_or_none()


async def set_status(
    db: AsyncSession, user: User, match: JobMatch, status: JobMatchStatus
) -> JobMatch:
    match.status = status
    if status == JobMatchStatus.APPLIED and match.applied_at is None:
        match.applied_at = utcnow()
    await log_action(
        db,
        "jobs.status",
        user_id=user.id,
        entity_type="job_match",
        entity_id=match.id,
        details={"status": status.value},
    )
    await db.commit()
    return match
