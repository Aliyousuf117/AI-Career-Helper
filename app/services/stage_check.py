"""End-of-stage checks (chatbot step 9): quiz + short answers + coding tasks, scoring, progression.

What a check contains: up to 6 core skills of the current stage, each tested at the stage's target
level with one multiple-choice question and one short written answer, plus up to 2 coding tasks
(Python or SQL) for skills that have one in the vetted bank.

Grading:
- multiple choice: exact;
- short answers: a rubric of key points. Claude judges which points the answer covers when an
  API key is set (the answer is fenced as data); otherwise keywords decide;
- code: our tests run in the sandbox (`services/sandbox.py`); score = share of tests passed.

Pass rule: at least 70 % overall and at least 50 % in every tested skill. Passing completes the
stage, unlocks the next one and records the stage level for skills scored >= 70 % as quiz
evidence (levels only go up). Failing lists the weak skills with resources from this stage.
"""

from __future__ import annotations

import json
import logging
import random
from datetime import timedelta
from functools import lru_cache
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents import llm
from app.core.config import PROJECT_ROOT
from app.models import (
    Notification,
    Quiz,
    QuizAttempt,
    QuizKind,
    Resource,
    ResourceStatus,
    Roadmap,
    SkillLevel,
    SkillSource,
    Stage,
    StageStatus,
    User,
    UserSkill,
)
from app.models.base import utcnow
from app.services import assessment, profile_service, sandbox, taxonomy_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

GEN_PROMPT = "stage_test.v1"
GRADE_PROMPT = "stage_grade.v1"
BANK_PATH = PROJECT_ROOT / "data" / "stage_test_bank.json"
PASS_SCORE = 70.0
SKILL_MIN = 50.0
SKILL_UPGRADE = 70.0
MAX_SKILLS = 6
MAX_CODE_TASKS = 2
ATTEMPTS_PER_DAY = 3
POINTS = {"mcq": 1, "short": 2, "code": 3}
TARGET_DIFFICULTY = {"beginner": 1, "intermediate": 2, "advanced": 3}
LEVEL_RANK = {"none": 0, "beginner": 1, "intermediate": 2, "advanced": 3}


class CheckError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ================================================================ bank and selection (pure)
@lru_cache
def load_bank() -> dict[str, Any]:
    return dict(json.loads(BANK_PATH.read_text(encoding="utf-8")))


def task_by_id(task_id: str) -> dict[str, Any] | None:
    bank = load_bank()
    task = next((t for t in bank["code"] if t["id"] == task_id), None)
    if task and task["language"] == "sql":
        task = {**task, "fixture": bank["sql_fixture"]}
    return task


def pick(items: list[dict[str, Any]], target: int, rng: random.Random) -> dict[str, Any] | None:
    """Same difficulty if possible, else the hardest easier one, else the easiest harder one."""
    if not items:
        return None
    exact = [i for i in items if i["difficulty"] == target]
    lower = sorted((i for i in items if i["difficulty"] < target), key=lambda i: -i["difficulty"])
    higher = sorted((i for i in items if i["difficulty"] > target), key=lambda i: i["difficulty"])
    pool = exact or lower[:1] or higher[:1]
    return rng.choice(pool)


def tested_targets(stage: Stage) -> list[dict[str, Any]]:
    """The stage's core skills, biggest first (optional skills aren't examined)."""
    core = [t for t in stage.skill_targets if not t.get("optional")]
    return sorted(core, key=lambda t: -t.get("hours", 0))[:MAX_SKILLS]


def assemble(
    targets: list[dict[str, Any]],
    generated: dict[str, dict[str, list[dict[str, Any]]]],
    rng: random.Random,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Build the question list. Returns (questions, names of skills with no automatic check)."""
    bank = load_bank()
    mcq_bank = assessment.load_bank()
    questions: list[dict[str, Any]] = []
    untested: list[str] = []
    for t in targets:
        key, diff = t["skill_key"], TARGET_DIFFICULTY.get(t["to"], 1)
        gen = generated.get(key, {})
        # Claude's question when there is one, otherwise the bank's.
        gen_mcq, gen_short = gen.get("mcq") or [], gen.get("short") or []
        mcq = (
            gen_mcq[0]
            if gen_mcq
            else pick([q for q in mcq_bank if q["skill_key"] == key], diff, rng)
        )
        short = (
            gen_short[0]
            if gen_short
            else pick([q for q in bank["short"] if q["skill_key"] == key], diff, rng)
        )
        base = {"skill_key": key, "skill_name": t["name"], "target": t["to"]}
        if mcq:
            questions.append(
                {
                    **assessment.shuffle_options(mcq, rng),
                    **base,
                    "type": "mcq",
                    "difficulty": mcq["difficulty"],
                    "source": mcq.get("source", "bank"),
                }
            )
        if short:
            questions.append(
                {
                    **base,
                    "type": "short",
                    "difficulty": short["difficulty"],
                    "prompt": short["prompt"],
                    "reference": short["reference"],
                    "rubric": short["rubric"],
                    "source": short.get("source", "bank"),
                }
            )
        if not (mcq or short):
            untested.append(t["name"])
    code_count = 0
    for t in targets:
        if code_count >= MAX_CODE_TASKS:
            break
        task = pick(
            [c for c in bank["code"] if c["skill_key"] == t["skill_key"]],
            TARGET_DIFFICULTY.get(t["to"], 1),
            rng,
        )
        if task:
            questions.append(
                {
                    "skill_key": t["skill_key"],
                    "skill_name": t["name"],
                    "target": t["to"],
                    "type": "code",
                    "task_id": task["id"],
                    "difficulty": task["difficulty"],
                    "title": task["title"],
                    "prompt": task["prompt"],
                    "starter": task["starter"],
                    "language": task["language"],
                    "schema": bank["sql_schema"] if task["language"] == "sql" else None,
                    "source": "bank",
                }
            )
            code_count += 1
            if t["name"] in untested:
                untested.remove(t["name"])
    return [{**q, "id": f"q{i + 1}"} for i, q in enumerate(questions)], untested


def public(q: dict[str, Any]) -> dict[str, Any]:
    """What the browser may see: no answers, explanations, rubrics, references or hidden tests."""
    hidden = {"answer", "explanation", "rubric", "reference", "task_id"}
    out = {k: v for k, v in q.items() if k not in hidden}
    if q["type"] == "code":
        task = task_by_id(q["task_id"]) or {"tests": []}
        out["examples"] = [
            {"name": t["name"], "code": t["code"]}
            for t in task["tests"]
            if t.get("visible") and t["code"]
        ]
    return out


# ================================================================ grading (pure parts)
def keyword_grade(answer: str, rubric: list[dict[str, Any]]) -> list[bool]:
    text = " ".join((answer or "").lower().split())
    if len(text.split()) < 3:  # a word or two can't explain anything
        return [False] * len(rubric)
    return [any(kw.lower() in text for kw in point["keywords"]) for point in rubric]


def skill_scores(per_question: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in per_question:
        s = out.setdefault(
            r["skill_key"],
            {"name": r["skill_name"], "target": r["target"], "earned": 0.0, "points": 0},
        )
        s["earned"] += r["earned"]
        s["points"] += r["points"]
    for s in out.values():
        s["percent"] = round(100 * s["earned"] / s["points"], 1) if s["points"] else 0.0
    return out


def decide(score: float, skills: dict[str, dict[str, Any]]) -> bool:
    return score >= PASS_SCORE and all(s["percent"] >= SKILL_MIN for s in skills.values())


# ================================================================ Claude (optional)
class GenMCQ(BaseModel):
    skill_key: str
    prompt: str
    options: list[str]
    answer_index: int
    explanation: str


class GenRubricPoint(BaseModel):
    point: str
    keywords: list[str]


class GenShort(BaseModel):
    skill_key: str
    prompt: str
    reference: str
    rubric: list[GenRubricPoint]


class GenPool(BaseModel):
    mcq: list[GenMCQ]
    short: list[GenShort]


class ShortGrade(BaseModel):
    met: list[bool]
    feedback: str


async def generate(targets: list[dict[str, Any]], language: str) -> dict[str, dict[str, list]]:
    listing = "\n".join(
        f"- {t['skill_key']}: {t['name']} "
        f"(level: {t['to']}, difficulty {TARGET_DIFFICULTY.get(t['to'], 1)})"
        for t in targets
    )
    pool = await llm.parse_structured(
        GenPool,
        system=llm.load_prompt(GEN_PROMPT),
        content=f"Write the questions in: {language}\nSkills:\n{listing}",
        effort="medium",
    )
    wanted = {t["skill_key"]: TARGET_DIFFICULTY.get(t["to"], 1) for t in targets}
    out: dict[str, dict[str, list]] = {}
    for m in pool.mcq:
        opts = [o.strip() for o in m.options if o.strip()]
        if (
            m.skill_key in wanted
            and len(opts) == 4 == len(set(opts))
            and 0 <= m.answer_index < 4
            and m.prompt.strip()
        ):
            out.setdefault(m.skill_key, {}).setdefault("mcq", []).append(
                {
                    "skill_key": m.skill_key,
                    "difficulty": wanted[m.skill_key],
                    "prompt": m.prompt.strip(),
                    "options": opts,
                    "answer": m.answer_index,
                    "explanation": m.explanation.strip(),
                    "source": "ai",
                }
            )
    for s in pool.short:
        rubric = [
            {
                "point": p.point.strip(),
                "keywords": [k.strip().lower() for k in p.keywords if k.strip()],
            }
            for p in s.rubric
        ]
        if (
            s.skill_key in wanted
            and s.prompt.strip()
            and 2 <= len(rubric) <= 4
            and all(p["keywords"] for p in rubric)
        ):
            out.setdefault(s.skill_key, {}).setdefault("short", []).append(
                {
                    "skill_key": s.skill_key,
                    "difficulty": wanted[s.skill_key],
                    "prompt": s.prompt.strip(),
                    "reference": s.reference.strip(),
                    "rubric": rubric,
                    "source": "ai",
                }
            )
    return out


async def ai_grade(q: dict[str, Any], answer: str) -> ShortGrade | None:
    points = "\n".join(f"{i + 1}. {p['point']}" for i, p in enumerate(q["rubric"]))
    safe = answer.replace("<", "\\u003c")[:3000]
    content = (
        f"Question: {q['prompt']}\nReference answer: {q['reference']}\nRubric points:\n{points}\n\n"
        f"<answer>\n{safe}\n</answer>"
    )
    try:
        result = await llm.parse_structured(
            ShortGrade, system=llm.load_prompt(GRADE_PROMPT), content=content, effort="low"
        )
    except llm.LLMError as exc:
        logger.warning("Short-answer grading failed, using keywords: %s", exc)
        return None
    if len(result.met) != len(q["rubric"]):
        return None
    return result


# ================================================================ DB workflow
def _stage_quizzes(stage_id: str):
    return select(Quiz.id).where(Quiz.stage_id == stage_id, Quiz.kind == QuizKind.STAGE_TEST)


async def active_attempt(db: AsyncSession, user: User, stage: Stage) -> QuizAttempt | None:
    result = await db.execute(
        select(QuizAttempt)
        .options(selectinload(QuizAttempt.quiz))
        .where(
            QuizAttempt.user_id == user.id,
            QuizAttempt.completed_at.is_(None),
            QuizAttempt.quiz_id.in_(_stage_quizzes(stage.id)),
        )
        .order_by(QuizAttempt.created_at.desc())
    )
    return result.scalars().first()


async def last_result(db: AsyncSession, user: User, stage_id: str) -> QuizAttempt | None:
    result = await db.execute(
        select(QuizAttempt)
        .where(
            QuizAttempt.user_id == user.id,
            QuizAttempt.completed_at.is_not(None),
            QuizAttempt.quiz_id.in_(_stage_quizzes(stage_id)),
        )
        .order_by(QuizAttempt.completed_at.desc())
    )
    return result.scalars().first()


async def get_attempt(db: AsyncSession, user: User, attempt_id: str) -> QuizAttempt | None:
    result = await db.execute(
        select(QuizAttempt)
        .options(selectinload(QuizAttempt.quiz))
        .where(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user.id)
    )
    attempt = result.scalar_one_or_none()
    if attempt is None or attempt.quiz.kind != QuizKind.STAGE_TEST:
        return None
    return attempt


async def attempts_today(db: AsyncSession, user: User, stage: Stage) -> int:
    since = utcnow() - timedelta(hours=24)
    result = await db.execute(
        select(func.count())
        .select_from(QuizAttempt)
        .where(
            QuizAttempt.user_id == user.id,
            QuizAttempt.created_at >= since,
            QuizAttempt.quiz_id.in_(_stage_quizzes(stage.id)),
        )
    )
    return int(result.scalar_one())


async def start(db: AsyncSession, user: User, stage: Stage) -> QuizAttempt:
    if stage.status != StageStatus.ACTIVE:
        raise CheckError("Only your current stage can be checked.", 409)
    existing = await active_attempt(db, user, stage)
    if existing:
        return existing
    if await attempts_today(db, user, stage) >= ATTEMPTS_PER_DAY:
        raise CheckError(
            f"You've started {ATTEMPTS_PER_DAY} checks for this stage in the last 24 hours. "
            "Review your weak areas and try again tomorrow.",
            429,
        )
    targets = tested_targets(stage)
    profile = await profile_service.get_or_create_profile(db, user)
    generated: dict[str, dict[str, list]] = {}
    source = "bank"
    if llm.llm_configured() and targets:
        try:
            generated = await generate(targets, profile.preferred_language or "English")
            source = "ai" if generated else "bank"
        except llm.LLMError as exc:
            logger.warning("Stage-check generation failed, using the bank: %s", exc)
    questions, untested = assemble(targets, generated, random.Random())
    if not questions:
        raise CheckError(
            "There's no automatic check for this stage's skills yet. Show your progress with the "
            "stage project and certificates on your profile.",
            409,
        )
    quiz = Quiz(
        user_id=user.id,
        stage_id=stage.id,
        kind=QuizKind.STAGE_TEST,
        title=f"Stage {stage.order} check: {stage.name}",
        questions=questions,
        passing_score=PASS_SCORE,
        prompt_version=GEN_PROMPT if source == "ai" else "bank.v1",
    )
    db.add(quiz)
    await db.flush()
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=user.id,
        answers={},
        started_at=utcnow(),
        feedback={"untested": untested},
    )
    db.add(attempt)
    await log_action(
        db,
        "stage_check.started",
        user_id=user.id,
        entity_type="quiz_attempt",
        entity_id=attempt.id,
        details={"stage": stage.order, "questions": len(questions), "source": source},
    )
    await db.commit()
    return await get_attempt(db, user, attempt.id)  # type: ignore[return-value]


def _question(attempt: QuizAttempt, qid: str) -> dict[str, Any]:
    q = next((q for q in attempt.quiz.questions if q["id"] == qid), None)
    if q is None:
        raise CheckError("Question not found.", 404)
    return q


async def run_examples(db: AsyncSession, user: User, attempt: QuizAttempt, qid: str, code: str):
    """'Run tests' button: the visible example tests only; also saves the draft."""
    if attempt.completed_at:
        raise CheckError("This check is already submitted.", 409)
    q = _question(attempt, qid)
    if q["type"] != "code":
        raise CheckError("Only coding tasks can be run.", 400)
    attempt.answers = {**(attempt.answers or {}), qid: code}
    await db.commit()
    task = task_by_id(q["task_id"])
    if task is None:
        raise CheckError("This task is no longer available.", 410)
    return await sandbox.run(task, code, include_hidden=False)


async def save_drafts(db: AsyncSession, attempt: QuizAttempt, answers: dict[str, str]) -> None:
    attempt.answers = {**(attempt.answers or {}), **answers}
    await db.commit()


async def _grade_one(q: dict[str, Any], answer: str) -> dict[str, Any]:
    points = POINTS[q["type"]]
    base = {
        "id": q["id"],
        "type": q["type"],
        "skill_key": q["skill_key"],
        "skill_name": q["skill_name"],
        "target": q["target"],
        "points": points,
    }
    if q["type"] == "mcq":
        try:
            choice = int(answer)
        except (TypeError, ValueError):
            choice = -1
        ok = choice == q["answer"]
        return {**base, "earned": float(points if ok else 0), "choice": choice, "correct": ok}
    if q["type"] == "short":
        met = keyword_grade(answer, q["rubric"])
        feedback, graded_by = None, "keywords"
        if llm.llm_configured() and len(answer.split()) >= 3:
            ai = await ai_grade(q, answer)
            if ai is not None:
                met, feedback, graded_by = ai.met, ai.feedback.strip()[:600], "ai"
        earned = round(points * sum(met) / len(met), 2) if met else 0.0
        return {
            **base,
            "earned": earned,
            "answer": answer[:3000],
            "met": met,
            "feedback": feedback,
            "graded_by": graded_by,
        }
    task = task_by_id(q["task_id"])
    if task is None or not answer.strip():
        return {
            **base,
            "earned": 0.0,
            "code": answer[:20000],
            "tests": [],
            "load_error": "No code submitted.",
        }
    run = await sandbox.run(task, answer, include_hidden=True)
    return {
        **base,
        "earned": round(points * run.fraction, 2) if run.ok else 0.0,
        "code": answer[:20000],
        "tests": [
            {"name": t.name, "passed": t.passed, "message": t.message, "visible": t.visible}
            for t in run.tests
        ],
        "load_error": run.error or run.load_error,
    }


async def submit(
    db: AsyncSession, user: User, attempt: QuizAttempt, answers: dict[str, str]
) -> QuizAttempt:
    if attempt.completed_at:
        raise CheckError("This check is already submitted.", 409)
    answers = {**(attempt.answers or {}), **answers}
    attempt.answers = answers
    per_question = [
        await _grade_one(q, str(answers.get(q["id"], ""))) for q in attempt.quiz.questions
    ]
    total = sum(r["points"] for r in per_question)
    earned = sum(r["earned"] for r in per_question)
    score = round(100 * earned / total, 1) if total else 0.0
    skills = skill_scores(per_question)
    passed = decide(score, skills)

    attempt.per_question = per_question
    attempt.score = score
    attempt.passed = passed
    attempt.completed_at = utcnow()
    attempt.skill_levels = {
        k: s["target"] for k, s in skills.items() if s["percent"] >= SKILL_UPGRADE
    }

    stage = await db.get(Stage, attempt.quiz.stage_id)
    weak = [k for k, s in skills.items() if s["percent"] < SKILL_UPGRADE]
    attempt.feedback = {
        **(attempt.feedback or {}),
        "skills": skills,
        "weak": weak,
        "resources": await _resources_for(db, stage, weak) if stage else {},
    }
    if stage is not None:
        await _record_skills(db, user, attempt, skills)
        if passed:
            await _advance(db, user, stage)
    await log_action(
        db,
        "stage_check.completed",
        user_id=user.id,
        entity_type="quiz_attempt",
        entity_id=attempt.id,
        details={"score": score, "passed": passed, "stage": stage.order if stage else None},
    )
    await db.commit()
    return attempt


async def _resources_for(db: AsyncSession, stage: Stage, weak: list[str]) -> dict[str, list[dict]]:
    if not weak:
        return {}
    result = await db.execute(
        select(Resource)
        .where(
            Resource.stage_id == stage.id,
            Resource.skill_key.in_(weak),
            Resource.status != ResourceStatus.DISMISSED,
        )
        .order_by(Resource.score.desc())
    )
    out: dict[str, list[dict]] = {}
    for r in result.scalars():
        items = out.setdefault(r.skill_key or "", [])
        if len(items) < 2:
            items.append({"title": r.title, "url": r.url, "platform": r.platform})
    return out


async def _record_skills(db: AsyncSession, user: User, attempt: QuizAttempt, skills: dict) -> None:
    """Quiz evidence for skills scored >= 70 %. Levels only go up."""
    by_key = await taxonomy_service.skill_map(db)
    current = {
        us.skill_id: us.level.value
        for us in (
            await db.execute(select(UserSkill).where(UserSkill.user_id == user.id))
        ).scalars()
    }
    day = attempt.completed_at.date().isoformat() if attempt.completed_at else ""
    for key, s in skills.items():
        skill = by_key.get(key)
        if skill is None or s["percent"] < SKILL_UPGRADE:
            continue
        if LEVEL_RANK[s["target"]] <= LEVEL_RANK.get(current.get(skill.id, "none"), 0):
            continue
        await taxonomy_service.upsert_user_skill(
            db,
            user.id,
            skill,
            SkillLevel(s["target"]),
            SkillSource.QUIZ,
            evidence=f"Stage check {day}: {s['percent']:.0f}% at {s['target']} level",
            confidence=0.8,
        )


async def _advance(db: AsyncSession, user: User, stage: Stage) -> None:
    now = utcnow()
    stage.status = StageStatus.COMPLETED
    stage.completed_at = now
    roadmap = await db.get(Roadmap, stage.roadmap_id, options=[selectinload(Roadmap.stages)])
    nxt = (
        next(
            (
                s
                for s in sorted(roadmap.stages, key=lambda s: s.order)
                if s.order > stage.order and s.status == StageStatus.LOCKED
            ),
            None,
        )
        if roadmap
        else None
    )
    if nxt is not None:
        nxt.status = StageStatus.ACTIVE
        nxt.started_at = now
        title, link = f"Stage {nxt.order} unlocked: {nxt.name}", "/roadmap"
    else:
        title, link = "You finished every stage of your roadmap", "/roadmap"
    db.add(
        Notification(
            user_id=user.id,
            kind="stage_passed",
            dedupe_key=f"stage:{stage.id}:passed",
            title=title,
            body=f"You passed the stage {stage.order} check.",
            link=link,
        )
    )
    await log_action(
        db,
        "stage.completed",
        user_id=user.id,
        entity_type="stage",
        entity_id=stage.id,
        details={"order": stage.order, "next": nxt.order if nxt else None},
    )
