"""Phase 7: job providers, deterministic matching, LinkedIn search links, the jobs page."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.integrations import jobs as jobs_int
from app.integrations.jobs import (
    AdzunaProvider,
    ArbeitnowProvider,
    JobHit,
    JobProviderError,
    JobQuery,
    JSearchProvider,
    RemotiveProvider,
    html_to_text,
)
from app.models import (
    Experience,
    ExperienceKind,
    JobMatch,
    JobMatchStatus,
    Skill,
    SkillLevel,
    SkillSource,
    User,
    UserSkill,
)
from app.services import job_matching
from app.services.job_matching import (
    Person,
    linkedin_search_url,
    score_job,
    title_fit,
    years_of_experience,
)

pytestmark = pytest.mark.usefixtures("career_on")  # off by default for now

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _fresh_cache():
    jobs_int.clear_cache()
    yield
    jobs_int.clear_cache()


def fixture(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- providers
async def test_arbeitnow_parses_real_sample_and_stops_at_last_page():
    pages = []

    def handler(req):
        pages.append(req.url.params["page"])
        data = fixture("arbeitnow.json")
        if req.url.params["page"] == "2":
            data["links"]["next"] = None
        return httpx.Response(200, json=data)

    hits = await ArbeitnowProvider(transport=httpx.MockTransport(handler)).search(
        JobQuery("Python Developer")
    )
    assert pages == ["1", "2"] and hits
    h = hits[0]
    assert h.provider == "arbeitnow" and h.url.startswith("https://www.arbeitnow.com/")
    assert "<" not in h.description and isinstance(h.is_remote, bool) and h.posted_at.tzinfo
    remote = await ArbeitnowProvider(transport=httpx.MockTransport(handler)).search(
        JobQuery("x", remote_only=True)
    )
    assert remote and all(r.is_remote for r in remote)


async def test_remotive_parses_and_caches_for_six_hours():
    calls = []

    def handler(req):
        calls.append(req.url.params["search"])
        return httpx.Response(200, json=fixture("remotive.json"))

    provider = RemotiveProvider(transport=httpx.MockTransport(handler))
    hits = await provider.search(JobQuery("python"))
    await provider.search(JobQuery("python"))  # cached: Remotive asks for max ~4 calls a day
    assert calls == ["python"]
    assert all(h.is_remote and h.url.startswith("https://remotive.com/") for h in hits)
    assert provider.attribution.name == "Remotive"


async def test_adzuna_sends_keys_and_ignores_predicted_salaries():
    seen = {}

    def handler(req):
        seen.update(path=req.url.path, params=dict(req.url.params))
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "1",
                        "title": "Junior <strong>Python</strong> Developer",
                        "description": "Python and SQL...",
                        "company": {"display_name": "Acme"},
                        "location": {"display_name": "London"},
                        "redirect_url": "https://www.adzuna.co.uk/jobs/land/ad/1",
                        "created": "2026-11-01T10:00:00Z",
                        "salary_min": 30000,
                        "salary_max": 35000,
                        "salary_is_predicted": "0",
                        "category": {"label": "IT Jobs"},
                    },
                    {
                        "id": "2",
                        "title": "Data Analyst",
                        "description": "Excel",
                        "redirect_url": "https://www.adzuna.co.uk/jobs/land/ad/2",
                        "salary_min": 40000,
                        "salary_is_predicted": "1",
                    },
                ]
            },
        )

    hits = await AdzunaProvider(
        "app-id", "secret-key", "gb", transport=httpx.MockTransport(handler)
    ).search(JobQuery("Python Developer", location="London"))
    assert seen["path"] == "/v1/api/jobs/gb/search/1"
    assert (
        seen["params"]["app_id"] == "app-id"
        and seen["params"]["what"] == "Python Developer"
        and seen["params"]["where"] == "London"
    )
    assert (
        hits[0].title == "Junior Python Developer"
        and hits[0].salary == "30,000-35,000"
        and hits[0].company == "Acme"
    )
    assert hits[1].salary is None  # Adzuna's own estimate, not the employer's


@pytest.mark.parametrize("shape", ["list", "nested"])
async def test_jsearch_reads_both_response_shapes(shape):
    job = {
        "job_id": "abc",
        "job_title": "Python Developer",
        "employer_name": "Beta",
        "job_apply_link": "https://jobs.example.com/1",
        "job_city": "Muscat",
        "job_country": "OM",
        "job_is_remote": False,
        "job_description": "Django, SQL",
        "job_posted_at_datetime_utc": "2026-11-01T00:00:00.000Z",
        "job_highlights": {"Qualifications": ["2 years of Python"]},
    }
    body = (
        {"status": "OK", "data": [job]}
        if shape == "list"
        else {"status": "OK", "data": {"jobs": [job], "cursor": None}}
    )
    seen = {}

    def handler(req):
        seen["headers"], seen["url"] = req.headers, req.url
        return httpx.Response(200, json=body)

    hits = await JSearchProvider("rk", transport=httpx.MockTransport(handler)).search(
        JobQuery("Python Developer", "Muscat")
    )
    assert (
        seen["headers"]["x-rapidapi-key"] == "rk"
        and seen["headers"]["x-rapidapi-host"] == "jsearch.p.rapidapi.com"
    )
    assert seen["url"].path == "/search-v2" and "page" not in seen["url"].params
    assert hits[0].location == "Muscat, OM" and "2 years of Python" in hits[0].description


async def test_jsearch_recognises_a_job_whose_id_changes():
    """JSearch sends the same job with another id of about 400 characters in every search."""
    ids = iter("ab")

    def handler(req):
        job = {
            "job_id": next(ids) * 414,
            "job_title": "Python Developer",
            "job_apply_link": "https://jobs.example.com/apply",
        }
        return httpx.Response(200, json={"data": {"jobs": [job, job | {"job_title": "Tester"}]}})

    provider = JSearchProvider("rk", transport=httpx.MockTransport(handler))
    first, again = [
        [h.external_id for h in await provider.search(JobQuery(words))] for words in ("one", "two")
    ]
    assert first == again and len(set(first)) == 2  # two jobs behind one link stay apart


async def test_jsearch_asks_once_because_every_try_can_count():
    calls = []

    def busy(req):
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(JobProviderError, match="didn't respond"):
        await JSearchProvider("rk", transport=httpx.MockTransport(busy)).search(JobQuery("x"))
    assert len(calls) == 1


async def test_provider_errors_are_clear_and_never_leak_keys(monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(jobs_int.asyncio, "sleep", no_sleep)
    calls = []

    def flaky(req):
        calls.append(1)
        return httpx.Response(503)

    with pytest.raises(JobProviderError, match="didn't respond"):
        await ArbeitnowProvider(transport=httpx.MockTransport(flaky)).search(JobQuery("x"))
    assert len(calls) == 3
    with pytest.raises(JobProviderError) as err:
        await AdzunaProvider(
            "id", "very-secret", transport=httpx.MockTransport(lambda r: httpx.Response(401))
        ).search(JobQuery("x"))
    assert "very-secret" not in str(err.value)


def test_html_to_text_keeps_text_only():
    text = html_to_text("<h2>Role</h2><p>Use <b>Python</b> &amp; SQL</p><script>alert(1)</script>")
    assert "<" not in text and "Python & SQL" in text
    escaped = html_to_text("&lt;p&gt;Build &lt;b&gt;APIs&lt;/b&gt; &amp;amp; tests&lt;/p&gt;")
    assert escaped == "Build APIs & tests"  # some feeds send entity-escaped HTML


def test_default_providers_need_keys_and_remotive_is_opt_in(monkeypatch):
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "job_providers", "arbeitnow,adzuna,jsearch")
    monkeypatch.setattr(s, "adzuna_app_id", "")
    monkeypatch.setattr(s, "rapidapi_key", "")
    assert [p.name for p in jobs_int.get_job_providers()] == ["arbeitnow"]
    monkeypatch.setattr(s, "job_providers", "remotive,arbeitnow")
    assert [p.name for p in jobs_int.get_job_providers()] == ["remotive", "arbeitnow"]


# ---------------------------------------------------------------- scoring
ALIASES = ["python developer", "python engineer", "python programmer", "junior python developer"]


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Python Developer", 1.0),
        ("Junior Python Engineer (m/f/d)", 1.0),
        ("Python Backend Developer", 0.8),
        ("Senior Back-end Developer", 0.3),
        ("Mechanical Engineer (f/m/d)", 0.0),
        ("US Remote Patient Care Advocate (Customer Service)", 0.0),
    ],
)
def test_title_fit(title, expected):
    assert title_fit(title, "Python Developer", ALIASES) == expected


def person(**kw):
    base = dict(
        levels={
            "python.syntax": ("intermediate", True),
            "db.sql": ("beginner", False),
            "tools.git": ("beginner", True),
        },
        requirements={
            "python.syntax": "intermediate",
            "db.sql": "intermediate",
            "tools.git": "beginner",
            "web.frameworks": "beginner",
        },
        names={
            "python.syntax": "Python",
            "db.sql": "SQL",
            "tools.git": "Git",
            "web.frameworks": "Web frameworks",
            "devops.docker": "Docker",
        },
        role_name="Python Developer",
        role_aliases=ALIASES,
        location="Muscat, Oman",
        years=0.5,
        student=False,
        core_skills={"python.syntax", "python.data_structures"},
    )
    return Person(**{**base, **kw})


def hit(title, **kw):
    return JobHit(
        provider="t", external_id=title, title=title, url="https://jobs.example.com/" + title, **kw
    )


def test_score_explains_matches_and_gaps():
    s = score_job(
        hit("Python Developer", is_remote=True),
        ["python.syntax", "db.sql", "web.frameworks", "devops.docker"],
        person(),
    )
    assert s.keep and s.matched == ["python.syntax"] and s.partial == ["db.sql"]
    assert s.missing == ["web.frameworks", "devops.docker"]
    assert (
        "Python (verified)" in s.explanation
        and "Still missing: Web frameworks, Docker" in s.explanation
    )
    assert "Remote" in s.explanation


def test_junior_jobs_expect_beginner_levels():
    # SQL at beginner level is enough for a junior post, though the role's target is higher.
    s = score_job(hit("Junior Python Developer"), ["python.syntax", "db.sql"], person())
    assert s.matched == ["python.syntax", "db.sql"] and "Entry-level role" in s.explanation


def test_unrelated_and_senior_jobs():
    assert not score_job(hit("Customer Service Advocate"), [], person()).keep
    assert not score_job(hit("Mechanical Engineer"), ["tools.git"], person()).keep
    # Shares "engineer" and two role skills, but none of the role's main skills: dropped.
    oracle = score_job(
        hit("Senior Oracle Data Engineer", is_remote=True), ["db.sql", "tools.git"], person()
    )
    assert not oracle.keep
    senior = score_job(
        hit("Senior Python Developer", location="Berlin"), ["python.syntax"], person()
    )
    assert "Senior role" in senior.explanation and "relocating" in senior.explanation
    junior = score_job(
        hit("Junior Python Developer", location="Muscat"), ["python.syntax"], person()
    )
    assert junior.score > senior.score + 20


def test_every_explanation_can_be_shown_in_arabic():
    """i18n rebuilds the stored English sentences; a new or reworded one must be added there."""
    from itertools import product

    from app.core.i18n import _generated

    skills = ("python.syntax", "db.sql", "web.frameworks", "devops.docker")
    names = {
        "python.syntax": "Python syntax & basics",
        "db.sql": "Data structures (lists, dicts, sets)",
    }
    titles = ("Python Developer", "Junior Python Developer", "Senior Python Developer", "Engineer")
    places = ({"is_remote": True}, {}, {"location": "Berlin"}, {"location": "Muscat, Oman"})
    for title, place, n, student in product(titles, places, range(5), (True, False)):
        who = person(names=names, student=student)
        text = score_job(hit(title, **place), list(skills[:n]), who).explanation
        arabic = _generated(text)
        assert arabic != text, text
        left = (
            arabic.replace("Python", "").replace("web.frameworks", "").replace("devops.docker", "")
        )
        left = left.replace("Developer", "").replace("Berlin", "").replace("Muscat, Oman", "")
        assert not re.search("[A-Za-z]{3,}", left), arabic
    one = _generated(
        "It asks for 2 skill(s) from your target role (Python Developer). You have 1 of the 2 "
        "skills it mentions: Data structures (lists, dicts, sets) (verified). Still missing: "
        "Statistics. Remote."
    )
    assert "مهارتين" in one and "(تم التحقق منها)" in one and "الإحصاء" in one


def test_few_named_skills_dont_give_a_perfect_fit():
    assert score_job(hit("Python Developer"), ["python.syntax"], person()).parts["skills"] < 1.0


def test_years_of_experience_and_linkedin_link():
    exps = [
        Experience(
            kind=ExperienceKind.WORK, start_date=date(2024, 1, 1), end_date=date(2026, 1, 1)
        ),
        Experience(
            kind=ExperienceKind.INTERNSHIP, start_date=date(2023, 6, 1), end_date=date(2023, 12, 1)
        ),
        Experience(kind=ExperienceKind.VOLUNTEER, start_date=date(2020, 1, 1)),
    ]
    # 2 years of work + half of a 6-month internship; volunteering doesn't count
    assert years_of_experience(exps, date(2026, 11, 7)) == pytest.approx(2.25, abs=0.06)
    url = linkedin_search_url("Python Developer & Data", "Muscat, Oman")
    parts = urlsplit(url)
    assert parts.netloc == "www.linkedin.com" and parts.path == "/jobs/search/"
    assert parse_qs(parts.query) == {
        "keywords": ["Python Developer & Data"],
        "location": ["Muscat, Oman"],
    }


# ---------------------------------------------------------------- flow
class FakeProvider:
    def __init__(self, name, hits=None, error=None):
        self.name = name
        self.attribution = jobs_int.Attribution(name.title(), f"https://{name}.example/")
        self.hits = hits or []
        self.error = error
        self.calls = 0

    async def search(self, query):
        self.calls += 1
        if self.error:
            raise JobProviderError(self.error)
        return self.hits


JOBS = [
    hit(
        "Junior Python Developer",
        company="Acme",
        location="Muscat, Oman",
        description="Python, SQL and Git. Django is a plus.",
        posted_at=datetime(2026, 11, 1, tzinfo=UTC),
    ),
    hit(
        "Python Backend Engineer",
        company="Beta",
        is_remote=True,
        description="Python, FastAPI, Docker, PostgreSQL",
    ),
    hit("Customer Service Advocate", company="Gamma", description="Talk to customers"),
    hit("Mechanical Engineer", company="Delta", description="CAD, Git"),
    hit("<script>alert(1)</script> Python Developer", company="Evil", description="python"),
]


async def setup_user(client, db, monkeypatch, providers):
    await client.patch(
        "/api/v1/me/profile",
        json={
            "target_role": "Python developer",
            "location": "Muscat, Oman",
            "status": "job_seeker",
        },
    )
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    skills = {s.key: s for s in (await db.execute(select(Skill))).scalars()}
    for key, level in [
        ("python.syntax", SkillLevel.INTERMEDIATE),
        ("db.sql", SkillLevel.BEGINNER),
        ("tools.git", SkillLevel.BEGINNER),
    ]:
        db.add(
            UserSkill(
                user_id=user.id,
                skill_id=skills[key].id,
                level=level,
                source=SkillSource.QUIZ,
                verified=True,
            )
        )
    await db.commit()
    monkeypatch.setattr(jobs_int, "get_job_providers", lambda: providers)


async def test_search_page_shows_explained_matches(auth_client, seeded, db, monkeypatch):
    provider = FakeProvider("arbeitnow", JOBS)
    await setup_user(auth_client, db, monkeypatch, [provider])
    page = await auth_client.get("/jobs")
    assert "Ready for Python Developer?" in page.text and "Find jobs" in page.text
    resp = await auth_client.post(
        "/jobs/search", data={"keywords": "Python Developer", "location": "Muscat"}
    )
    assert resp.status_code == 303
    page = (await auth_client.get("/jobs")).text
    assert "Junior Python Developer" in page and "Python Backend Engineer" in page
    assert "Customer Service Advocate" not in page and "Mechanical Engineer" not in page
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page
    assert (
        "Search similar on LinkedIn" in page
        and "https://www.linkedin.com/jobs/search/?keywords=" in page
    )
    assert "You have " in page and "To learn:" in page and "via" in page
    matches = (await auth_client.get("/api/v1/jobs/matches")).json()
    assert matches == sorted(matches, key=lambda m: -m["score"])


async def test_save_and_dismiss_survive_new_searches(auth_client, seeded, db, monkeypatch):
    provider = FakeProvider("arbeitnow", JOBS)
    await setup_user(auth_client, db, monkeypatch, [provider])
    await auth_client.post("/jobs/search", data={})
    matches = {m["title"]: m for m in (await auth_client.get("/api/v1/jobs/matches")).json()}
    keep, drop = matches["Junior Python Developer"], matches["Python Backend Engineer"]
    card = await auth_client.post(
        f"/jobs/{keep['id']}/status", data={"status": "saved"}, headers={"HX-Request": "true"}
    )
    assert "Saved" in card.text
    await auth_client.post(f"/jobs/{keep['id']}/status", data={"status": "applied"})
    gone = await auth_client.post(
        f"/jobs/{drop['id']}/status", data={"status": "dismissed"}, headers={"HX-Request": "true"}
    )
    assert gone.text == ""
    await auth_client.post("/jobs/search", data={})
    after = {m["title"]: m for m in (await auth_client.get("/api/v1/jobs/matches")).json()}
    assert after["Junior Python Developer"]["status"] == "applied"
    assert "Python Backend Engineer" not in after
    db.expire_all()
    applied = (
        await db.execute(select(JobMatch).where(JobMatch.status == JobMatchStatus.APPLIED))
    ).scalar_one()
    assert applied.applied_at is not None
    bad = await auth_client.post(f"/jobs/{keep['id']}/status", data={"status": "hired!"})
    assert bad.status_code == 422


async def test_duplicate_listings_are_shown_once(auth_client, seeded, db, monkeypatch):
    copies = [
        hit("AI Python Developer", company="Jobgether", location=place, description="Python, SQL")
        for place in ("Germany", "Muscat, Oman", "France")
    ]
    await setup_user(auth_client, db, monkeypatch, [FakeProvider("arbeitnow", copies)])
    await auth_client.post("/jobs/search", data={})
    matches = (await auth_client.get("/api/v1/jobs/matches")).json()
    assert len(matches) == 1 and matches[0]["location"] == "Muscat, Oman"  # the closest one


async def test_values_longer_than_their_column_dont_break_search(
    auth_client, seeded, db, monkeypatch
):
    """PostgreSQL refuses a text longer than its column; SQLite doesn't, so lengths are checked."""
    long = "\u754c" * 600  # each of these takes nine characters in a link
    odd = JobHit(
        provider="jsearch",
        external_id="x" * 600,
        title=f"Python Developer {long}",
        url="https://jobs.example.com/" + "u" * 1500,
        apply_url="https://jobs.example.com/" + "a" * 1500,
        company=long,
        location=long,
        salary="9" * 300,
        description="Python, SQL",
    )
    copy = replace(odd, company="The same job under another company name")
    await setup_user(auth_client, db, monkeypatch, [FakeProvider("jsearch", [odd, copy])])
    for _ in range(2):  # the second search finds the same job, not another one
        assert (await auth_client.post("/jobs/search", data={})).status_code == 303
    match = (await db.execute(select(JobMatch).options(selectinload(JobMatch.job)))).scalar_one()
    for row in (match, match.job):
        for column in row.__table__.columns:
            value, limit = getattr(row, column.key), getattr(column.type, "length", None)
            assert not (limit and isinstance(value, str)) or len(value) <= limit, column.key


async def test_one_failing_source_doesnt_break_search(auth_client, seeded, db, monkeypatch):
    good, bad = (
        FakeProvider("arbeitnow", JOBS[:1]),
        FakeProvider("adzuna", error="adzuna didn't respond (HTTP 503)"),
    )
    await setup_user(auth_client, db, monkeypatch, [good, bad])
    await auth_client.post("/jobs/search", data={})
    page = (await auth_client.get("/jobs")).text
    assert "Junior Python Developer" in page and "didn" in page and "Adzuna" in page


async def test_needs_a_role_and_a_source(auth_client, seeded, monkeypatch):
    monkeypatch.setattr(jobs_int, "get_job_providers", lambda: [])
    page = (await auth_client.get("/jobs")).text
    assert "Choose a target role first" in page
    resp = await auth_client.post("/jobs/search", data={})
    assert "Set a target role first" in (await auth_client.get(resp.headers["location"])).text
    await auth_client.patch("/api/v1/me/profile", json={"target_role": "Python developer"})
    resp = await auth_client.post("/jobs/search", data={})
    assert "No job source is switched on" in (await auth_client.get(resp.headers["location"])).text


async def test_other_users_cannot_change_matches(auth_client, client, seeded, db, monkeypatch):
    await setup_user(auth_client, db, monkeypatch, [FakeProvider("arbeitnow", JOBS[:1])])
    await auth_client.post("/jobs/search", data={})
    match_id = (await auth_client.get("/api/v1/jobs/matches")).json()[0]["id"]
    async with httpx.AsyncClient(transport=client._transport, base_url="http://test") as other:
        await other.post(
            "/api/v1/auth/register",
            json={
                "email": "o@example.com",
                "password": "s3cret-pass",
                "full_name": "O",
                "accept_terms": True,
            },
        )
        resp = await other.post(f"/jobs/{match_id}/status", data={"status": "saved"})
        assert resp.status_code == 404
        assert (await other.get("/api/v1/jobs/matches")).json() == []


async def test_readiness_uses_current_skills(auth_client, seeded, db, monkeypatch):
    await setup_user(auth_client, db, monkeypatch, [])
    user = (await db.execute(select(User).where(User.email == "sara@example.com"))).scalar_one()
    ready = await job_matching.readiness(db, user)
    assert ready["role"].key == "python_developer" and 0 < ready["readiness"] < 100
    assert ready["ready"] == (ready["readiness"] >= job_matching.READY_THRESHOLD)
    assert ready["missing"]
