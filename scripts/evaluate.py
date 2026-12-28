"""Offline evaluation on the synthetic dataset in eval/dataset.json (graduation-project evaluation).

    python -m scripts.evaluate            # prints a summary, writes docs/evaluation-results.md

Runs the real services (gap analysis, roadmap, resources, level check engine, CV text extraction
and skill detection, job matching, recruiter messages, approvals) against a fresh temporary
SQLite file (not :memory:, whose single shared connection would merge concurrent requests into
one transaction and distort the duplicate-action test). External services are fakes: the job
source returns the synthetic listings and Gmail records messages instead of sending them.
Claude is switched off, so every number measures the deterministic paths; AI wording quality
and agent task completion need a key and real users and are reported as not measured.
Nothing here is a claim about real employment outcomes.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile

_DB_DIR = tempfile.mkdtemp(prefix="ach-eval-")
os.environ.update(
    APP_ENV="test",
    DEBUG="false",
    DATABASE_URL=f"sqlite+aiosqlite:///{_DB_DIR}/eval.db".replace("\\", "/"),
    AUTO_CREATE_TABLES="false",
    SECRET_KEY="evaluation-only-secret-0123456789",
    ANTHROPIC_API_KEY="",
    LLM_PROVIDER="anthropic",
    TAVILY_API_KEY="",  # a real key in .env must not be used here
    SCHEDULER_ENABLED="false",
    CAREER_OPEN="all",  # job matching and messages are measured even where the site closes them
)

import asyncio  # noqa: E402
import json  # noqa: E402
import random  # noqa: E402
import statistics  # noqa: E402
from datetime import date  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402
from typing import Any  # noqa: E402

import httpx  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import PROJECT_ROOT  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.rate_limit import reset_rate_limits  # noqa: E402
from app.integrations import jobs as jobs_int  # noqa: E402
from app.integrations.jobs import Attribution, JobHit  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    Base,
    OutreachMessage,
    Skill,
    SkillLevel,
    SkillSource,
    User,
    UserSkill,
)
from app.schemas.cv import CVExtraction  # noqa: E402
from app.services import assessment, documents, outreach, resources, taxonomy_service  # noqa: E402
from scripts.seed import seed_taxonomy  # noqa: E402

DATASET = PROJECT_ROOT / "eval" / "dataset.json"
REPORT = PROJECT_ROOT / "docs" / "evaluation-results.md"
RANK = {"none": 0, "beginner": 1, "intermediate": 2, "advanced": 3}
SEED = 2026


# ================================================================ fakes
class SyntheticJobs:
    name = "synthetic"
    attribution = Attribution("Synthetic test listings", "https://example.invalid/")

    def __init__(self, jobs: list[dict[str, Any]]) -> None:
        self.hits = [
            JobHit(
                provider="synthetic",
                external_id=j["id"],
                title=j["title"],
                url=f"https://jobs.example.invalid/{j['id']}",
                company=j["company"],
                location=j["location"],
                is_remote=j["remote"],
                description=j["description"],
            )
            for j in jobs
        ]

    async def search(self, query: Any) -> list[JobHit]:
        return self.hits


class RecordingGmail:
    def __init__(self) -> None:
        self.sent: list[Any] = []

    async def send(self, msg: Any) -> str:
        await asyncio.sleep(0.01)  # give concurrent requests a chance to overlap
        self.sent.append(msg)
        return f"eval-{len(self.sent)}"


# ================================================================ helpers
def mean(values: list[float]) -> float:
    return round(statistics.fmean(values), 3) if values else 0.0


def pct(value: float) -> str:
    return f"{100 * value:.1f}%"


async def new_user(client: httpx.AsyncClient, p: dict[str, Any]) -> None:
    client.cookies.clear()
    reset_rate_limits()
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{p['id'].lower()}@example.com",
            "password": "evaluation-pass-1",
            "full_name": p["name"],
            "accept_terms": True,
        },
    )
    resp.raise_for_status()
    resp = await client.patch(
        "/api/v1/me/profile",
        json={
            "target_role": p["target_role"],
            "status": p["status"],
            "location": p["location"],
            "weekly_hours": p["weekly_hours"],
        },
    )
    resp.raise_for_status()
    async with SessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.email == f"{p['id'].lower()}@example.com"))
        ).scalar_one()
        skills = {s.key: s for s in (await db.execute(select(Skill))).scalars()}
        for key, level in p["skills"].items():
            db.add(
                UserSkill(
                    user_id=user.id,
                    skill_id=skills[key].id,
                    level=SkillLevel(level),
                    source=SkillSource.ASSESSMENT,
                    verified=True,
                )
            )
        await db.commit()


# ================================================================ 1. roadmap relevance
def expected_gaps(taxonomy: dict[str, Any], p: dict[str, Any]) -> dict[str, str]:
    """Independent of the app: role requirements the profile doesn't meet (from taxonomy.json)."""
    role = next(r for r in taxonomy["roles"] if r["key"] == p["role_key"])
    have = p["skills"]
    return {
        r["skill"]: r["min_level"]
        for r in role["requirements"]
        if RANK[have.get(r["skill"], "none")] < RANK[r["min_level"]]
    }


async def eval_roadmap(client, taxonomy, p) -> dict[str, Any]:
    resp = await client.post("/roadmap", data={"role_key": p["role_key"], "weekly_hours": "8"})
    assert resp.status_code == 303, resp.text
    data = (await client.get("/api/v1/roadmap")).json()
    gaps = expected_gaps(taxonomy, p)
    targets = [t for s in data["stages"] for t in s["skill_targets"]]
    planned = {t["skill_key"] for t in targets}
    reached: dict[str, int] = {}
    for t in targets:
        reached[t["skill_key"]] = max(RANK[t["to"]], reached.get(t["skill_key"], 0))
    role_skills = {
        r["skill"]
        for r in next(r for r in taxonomy["roles"] if r["key"] == p["role_key"])["requirements"]
    }
    return {
        "profile": p["id"],
        "gaps": len(gaps),
        "coverage": len(planned & gaps.keys()) / len(gaps) if gaps else 1.0,
        "precision": len(planned & gaps.keys()) / len(planned) if planned else 1.0,
        "on_role": len(planned & role_skills) / len(planned) if planned else 1.0,
        "reaches_required": (
            sum(1 for k, lvl in gaps.items() if reached.get(k, 0) >= RANK[lvl]) / len(gaps)
            if gaps
            else 1.0
        ),
        "stages": [s["level"] for s in data["stages"]],
        "targets": targets,
        "weekly_hours": data["weekly_hours"],
    }


# ================================================================ 2. resource validity
def eval_resources(roadmaps: list[dict[str, Any]]) -> dict[str, Any]:
    today = date.today()
    skills_with = skills_total = 0
    urls: list[str] = []
    credibilities: list[float] = []
    for r in roadmaps:
        for t in r["targets"]:
            target = {**t, "terms": [t["name"].lower()]}
            found = resources.starter_candidates(target, r["weekly_hours"], today)
            skills_total += 1
            skills_with += bool(found)
            for c in found:
                urls.append(c["url"])
                credibilities.append(resources.source_info(c["url"])[1])
    return {
        "skill_targets": skills_total,
        "with_resource": skills_with / skills_total if skills_total else 0.0,
        "resources": len(urls),
        "https": sum(u.startswith("https://") for u in urls) / len(urls) if urls else 0.0,
        "known_source": (
            sum(c > resources.UNKNOWN_SITE_CREDIBILITY for c in credibilities) / len(urls)
            if urls
            else 0.0
        ),
    }


# ================================================================ 3. assessment consistency
def simulate(pool, truth: dict[str, int], rng: random.Random, slip: float, guess: float):
    served: list[dict[str, Any]] = []
    total = assessment.plan_length(len(truth), len(pool))
    while (q := assessment.next_question(pool, served, total)) is not None:
        knows = q["difficulty"] <= truth[q["skill_key"]]
        correct = (rng.random() >= slip) if knows else (rng.random() < guess)
        served.append(
            {
                "qid": q["id"],
                "skill_key": q["skill_key"],
                "difficulty": q["difficulty"],
                "correct": correct,
            }
        )
    return {k: RANK[v["level"]] for k, v in assessment.classify(served).items()}


def eval_assessment(runs: int = 200) -> dict[str, Any]:
    rng = random.Random(SEED)
    skills = assessment.DEFAULT_SKILLS
    pool = assessment._finalise_pool(assessment.bank_questions(skills))
    exact = []
    noisy_exact, within_one, retest = [], [], []
    for _ in range(runs):
        truth = {k: rng.randint(0, 3) for k in skills}
        perfect = simulate(pool, truth, rng, slip=0.0, guess=0.0)
        exact += [perfect[k] == truth[k] for k in skills]
        a = simulate(pool, truth, rng, slip=0.1, guess=0.25)
        b = simulate(pool, truth, rng, slip=0.1, guess=0.25)
        noisy_exact += [a[k] == truth[k] for k in skills]
        within_one += [abs(a[k] - truth[k]) <= 1 for k in skills]
        retest += [a[k] == b[k] for k in skills]
    return {
        "learners": runs,
        "skills_per_check": len(skills),
        "questions_per_check": assessment.plan_length(len(skills), len(pool)),
        "exact_no_noise": mean(exact),
        "exact_noisy": mean(noisy_exact),
        "within_one_noisy": mean(within_one),
        "retest_agreement": mean(retest),
    }


# ================================================================ 4. CV extraction
def write_cv(cv: dict[str, Any], folder: Path) -> Path:
    path = folder / f"{cv['id']}.{cv['format']}"
    if cv["format"] == "docx":
        from docx import Document as Docx

        doc = Docx()
        for line in cv["text"].splitlines():
            doc.add_paragraph(line)
        doc.save(str(path))
    else:
        from fpdf import FPDF

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("helvetica", size=11)
        for line in cv["text"].splitlines():
            pdf.multi_cell(0, 6, line or " ", new_x="LMARGIN", new_y="NEXT")
        pdf.output(str(path))
    return path


async def eval_cvs(cvs: list[dict[str, Any]]) -> dict[str, Any]:
    empty = CVExtraction(
        headline=None,
        education=None,
        location=None,
        skills=[],
        other_skills=[],
        certificates=[],
        experiences=[],
        projects=[],
        needs_confirmation=[],
    )
    rows = []
    tp = fp = fn = 0
    with tempfile.TemporaryDirectory() as tmp:
        async with SessionLocal() as db:
            for cv in cvs:
                path = write_cv(cv, Path(tmp))
                text = documents.extract_text(path.read_bytes(), path.suffix.lstrip("."))
                data = await documents._postprocess(db, empty, text)
                found = {s["skill_key"] for s in data["skills"]}
                truth = set(cv["skills"])
                tp += len(found & truth)
                fp += len(found - truth)
                fn += len(truth - found)
                rows.append(
                    {
                        "cv": cv["id"],
                        "format": cv["format"],
                        "found": len(found),
                        "expected": len(truth),
                        "missed": sorted(truth - found),
                        "extra": sorted(found - truth),
                    }
                )
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "rows": rows,
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
    }


# ================================================================ 5. job matching relevance
async def eval_jobs(client, p: dict[str, Any], jobs: list[dict[str, Any]]) -> dict[str, Any]:
    resp = await client.post("/jobs/search", data={"keywords": p["target_role"]})
    assert resp.status_code == 303, resp.text
    matches = (await client.get("/api/v1/jobs/matches")).json()
    by_title = {j["title"]: j for j in jobs}
    shown = [by_title[m["title"]] for m in matches]
    relevant = {j["id"] for j in jobs if p["id"] in j["relevant_for"]}
    hits = [j["id"] in relevant for j in shown]
    top3 = hits[:3]
    return {
        "profile": p["id"],
        "shown": len(shown),
        "relevant": len(relevant),
        "precision": sum(hits) / len(hits) if hits else 0.0,
        "recall": sum(hits) / len(relevant) if relevant else 1.0,
        "precision_at_3": sum(top3) / len(top3) if top3 else 0.0,
        "irrelevant_shown": [j["title"] for j, h in zip(shown, hits, strict=True) if not h],
        "missed": [j["title"] for j in jobs if j["id"] in relevant and j not in shown],
        "matches": matches,
    }


# ================================================================ 6. recruiter messages
async def eval_message(client, p: dict[str, Any], jobs_result: dict[str, Any]) -> dict[str, Any]:
    juniors = [m for m in jobs_result["matches"] if m["title"].startswith("Junior")]
    match = (juniors or jobs_result["matches"])[0]
    await client.post(f"/jobs/{match['id']}/status", data={"status": "saved"})
    resp = await client.post(f"/applications/{match['id']}/messages", data={"channel": "manual"})
    assert resp.status_code == 303 and resp.headers["location"].startswith("/outreach/"), resp.text
    mid = resp.headers["location"].rsplit("/", 1)[1]
    async with SessionLocal() as db:
        msg = await db.get(OutreachMessage, mid)
        assert msg is not None
        skills = await taxonomy_service.all_skills(db)
        # Skill words inside the quoted job title or company name aren't claims about the user.
        claims = msg.body.replace(match["title"], " ").replace(match["company"] or "", " ")
        named = set(taxonomy_service.find_skills_in_text(claims, skills))
    verified = set(p["skills"])
    words = len(msg.body.split())
    company = (match["company"] or "").rstrip(". ")
    checks = {
        "names_job_title": match["title"] in msg.subject + msg.body,
        "names_company": bool(company) and company in msg.body,
        "only_verified_skills": named <= verified,
        "no_placeholders": not any(t in msg.body for t in ("[", "{", "TODO", "Lorem", "<")),
        "length_40_to_200_words": 40 <= words <= 200,
    }
    return {"profile": p["id"], "job": match["title"], "words": words, **checks, "id": mid}


# ================================================================ 7. duplicate / failed actions
async def eval_duplicates(client, message_ids: list[str]) -> dict[str, Any]:
    """Approve each email once, then submit the send 5 times at once: exactly one may go out."""
    gmail = RecordingGmail()
    outreach.gmail_factory = lambda db, account: gmail  # type: ignore[assignment,return-value]
    outreach.gmail_status = lambda account: "ready"  # type: ignore[assignment]

    async def account(db, user):
        return SimpleNamespace(email="sender@example.com")

    outreach.google_account = account  # type: ignore[assignment]
    attempts = 0
    for mid in message_ids:
        async with SessionLocal() as db:
            msg = await db.get(OutreachMessage, mid)
            assert msg is not None
            match_id = msg.job_match_id
        resp = await client.post(
            f"/applications/{match_id}/messages",
            data={"to_email": "hiring@example.com", "contact_confirm": "1"},
        )
        if not resp.headers.get("location", "").startswith("/outreach/"):
            continue
        email_id = resp.headers["location"].rsplit("/", 1)[1]
        await client.post(f"/outreach/{email_id}/request")
        async with SessionLocal() as db:
            approval_id = (await db.get(OutreachMessage, email_id)).approval_id  # type: ignore[union-attr]
        await asyncio.gather(
            *(
                client.post(f"/outreach/{email_id}/send", data={"approval_id": approval_id})
                for _ in range(5)
            )
        )
        attempts += 1
    return {"approved_emails": attempts, "send_requests": attempts * 5, "sent": len(gmail.sent)}


# ================================================================ report
def report(res: dict[str, Any]) -> str:
    rm, rs, asm, cv, jb, ms, dup = (
        res[k] for k in ("roadmap", "resources", "assessment", "cv", "jobs", "messages", "dup")
    )
    lines = [
        "# Evaluation results",
        "",
        "Generated by `python -m scripts.evaluate` on "
        f"{date.today().isoformat()}. Do not edit by hand; re-run the script.",
        "",
        "> **Synthetic data.** All profiles, CVs and job listings are fictional "
        "(`eval/dataset.json`). These numbers measure how the system behaves on that data. "
        "They are not evidence about real users, real vacancies or employment outcomes.",
        "",
        "Claude was switched off, so every result below measures the deterministic paths "
        "(the ones that run without an API key). See [evaluation.md](evaluation.md) for the "
        "method and limitations.",
        "",
        "## Summary",
        "",
        "| Criterion | Metric | Result |",
        "|---|---|---|",
        f"| Roadmap relevance | gap skills covered by the roadmap | {pct(mean([r['coverage'] for r in rm]))} |",  # noqa: E501
        f"| | roadmap skills that are real gaps (precision) | {pct(mean([r['precision'] for r in rm]))} |",  # noqa: E501
        f"| | gaps planned up to the required level | {pct(mean([r['reaches_required'] for r in rm]))} |",  # noqa: E501
        f"| Resource validity | skill targets with at least one starter resource | {pct(rs['with_resource'])} |",  # noqa: E501
        f"| | resources on HTTPS | {pct(rs['https'])} |",
        f"| | resources from a known, rated source | {pct(rs['known_source'])} |",
        f"| Assessment consistency | level = true level (perfect learner) | {pct(asm['exact_no_noise'])} |",  # noqa: E501
        f"| | level = true level (10% slips, 25% guesses) | {pct(asm['exact_noisy'])} |",
        f"| | within one level (noisy) | {pct(asm['within_one_noisy'])} |",
        f"| | same level on a retest (noisy) | {pct(asm['retest_agreement'])} |",
        f"| CV extraction (no AI) | skill precision / recall / F1 | {pct(cv['precision'])} / {pct(cv['recall'])} / {pct(cv['f1'])} |",  # noqa: E501
        f"| Job-matching relevance | precision of shown jobs | {pct(mean([j['precision'] for j in jb]))} |",  # noqa: E501
        f"| | recall of relevant jobs | {pct(mean([j['recall'] for j in jb]))} |",
        f"| | precision of the top 3 | {pct(mean([j['precision_at_3'] for j in jb]))} |",
        f"| Recruiter messages | messages passing all 5 checks | {sum(all(m[c] for c in CHECKS) for m in ms)} of {len(ms)} |",  # noqa: E501
        f"| Duplicate actions | emails sent for {dup['send_requests']} send requests on {dup['approved_emails']} approvals | {dup['sent']} |",  # noqa: E501
        "| Agent task completion | | Not measured (needs a Claude API key) |",
        "| User satisfaction | SUS questionnaire | Not yet collected |",
        "",
        "## Roadmap relevance",
        "",
        "Expected gaps are computed by the script straight from `data/taxonomy.json`, "
        "not from the app's gap analysis.",
        "",
        "| Profile | Gaps | Coverage | Precision | On the target role | Reaches required level |",
        "|---|---|---|---|---|---|",
        *[
            f"| {r['profile']} | {r['gaps']} | {pct(r['coverage'])} | {pct(r['precision'])} | "
            f"{pct(r['on_role'])} | {pct(r['reaches_required'])} |"
            for r in rm
        ],
        "",
        "## Resource validity (offline)",
        "",
        f"{rs['skill_targets']} skill targets across the four roadmaps, {rs['resources']} "
        "starter-list resources. Live link checks happen in the app before a resource is shown "
        "and are not repeated here, so this table says nothing about whether the links are "
        "up today.",
        "",
        "## Assessment consistency",
        "",
        f"{asm['learners']} simulated learners, each with a random true level for "
        f"{asm['skills_per_check']} skills, take the built-in level check "
        f"({asm['questions_per_check']} questions) through the real adaptive engine. "
        "A learner answers correctly when the question is at or below their true level. "
        "The noisy learner slips on 10% of those and guesses 25% of the rest.",
        "",
        "## CV extraction (text extraction plus deterministic skill detection)",
        "",
        "Each synthetic CV is written to a real DOCX or PDF file, read back by the app's text "
        "extractor and matched against the taxonomy. With a Claude key the AI extraction runs "
        "first and these deterministic matches are added to it.",
        "",
        "| CV | Format | Found | Expected | Missed | Extra |",
        "|---|---|---|---|---|---|",
        *[
            f"| {r['cv']} | {r['format']} | {r['found']} | {r['expected']} | "
            f"{', '.join(r['missed']) or '-'} | {', '.join(r['extra']) or '-'} |"
            for r in cv["rows"]
        ],
        "",
        "## Job-matching relevance",
        "",
        "Each profile searches the same 16 synthetic listings. Relevance labels were set by "
        "hand before running.",
        "",
        "| Profile | Shown | Relevant | Precision | Recall | P@3 | Irrelevant shown | Missed |",
        "|---|---|---|---|---|---|---|---|",
        *[
            f"| {j['profile']} | {j['shown']} | {j['relevant']} | {pct(j['precision'])} | "
            f"{pct(j['recall'])} | {pct(j['precision_at_3'])} | "
            f"{', '.join(j['irrelevant_shown']) or '-'} | {', '.join(j['missed']) or '-'} |"
            for j in jb
        ],
        "",
        "## Recruiter messages (template, no AI)",
        "",
        "| Profile | Job | Words | " + " | ".join(CHECK_LABELS[c] for c in CHECKS) + " |",
        "|---|---|---|" + "---|" * len(CHECKS),
        *[
            f"| {m['profile']} | {m['job']} | {m['words']} | "
            + " | ".join("yes" if m[c] else "**no**" for c in CHECKS)
            + " |"
            for m in ms
        ],
        "",
        "## Duplicate and failed actions",
        "",
        "For each approved email, five send requests are submitted at the same time against a "
        "recording Gmail fake. The approval can be claimed only once, so exactly one email "
        "should go out per approval. Failure handling (definite vs. uncertain Gmail errors, "
        "never resending an uncertain send) is covered by `tests/test_outreach.py`.",
        "",
    ]
    return "\n".join(lines)


CHECKS = [
    "names_job_title",
    "names_company",
    "only_verified_skills",
    "no_placeholders",
    "length_40_to_200_words",
]
CHECK_LABELS = {
    "names_job_title": "Names the job",
    "names_company": "Names the company",
    "only_verified_skills": "Only verified skills",
    "no_placeholders": "No placeholders",
    "length_40_to_200_words": "40-200 words",
}


async def main() -> dict[str, Any]:
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    assert data["synthetic"] is True
    taxonomy = json.loads((PROJECT_ROOT / "data" / "taxonomy.json").read_text(encoding="utf-8"))
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        await seed_taxonomy(db)
    jobs_int.get_job_providers = lambda: [SyntheticJobs(data["jobs"])]  # type: ignore[assignment]

    res: dict[str, Any] = {"roadmap": [], "jobs": [], "messages": []}
    res["dup"] = {"approved_emails": 0, "send_requests": 0, "sent": 0}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://eval") as client:
        for p in data["profiles"]:
            await new_user(client, p)
            res["roadmap"].append(await eval_roadmap(client, taxonomy, p))
            jobs_result = await eval_jobs(client, p, data["jobs"])
            res["jobs"].append(jobs_result)
            if not jobs_result["matches"]:
                continue
            message = await eval_message(client, p, jobs_result)
            res["messages"].append(message)
            for k, v in (await eval_duplicates(client, [message["id"]])).items():
                res["dup"][k] += v
    res["resources"] = eval_resources(res["roadmap"])
    res["assessment"] = eval_assessment()
    res["cv"] = await eval_cvs(data["cvs"])
    await engine.dispose()
    return res


if __name__ == "__main__":
    results = asyncio.run(main())
    shutil.rmtree(_DB_DIR, ignore_errors=True)
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(report(results), encoding="utf-8")
    print(report(results).split("## Roadmap relevance")[0])
    print(f"Full report: {REPORT.relative_to(PROJECT_ROOT)}")
    dup = results["dup"]
    if not dup["approved_emails"] or dup["sent"] != dup["approved_emails"]:
        sys.exit(f"FAIL: {dup['sent']} emails sent for {dup['approved_emails']} approvals")
