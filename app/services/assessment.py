"""Adaptive level check (chatbot step 4).

How it adapts: skills are asked in rotation. The first question for a skill is
intermediate (difficulty 2); after a correct answer the next one for that skill is
harder, after a wrong one easier. Scoring is deterministic (no LLM): a skill's level
is the hardest difficulty answered correctly, lowered one step when fewer than half
of that skill's answers were right.

Questions come from Claude (personalised, `assessment.v1` prompt) when an API key is
set, otherwise from the built-in bank in `data/assessment_bank.json`. Correct answers
are stored server-side only and never sent to the browser before the user answers.
"""

from __future__ import annotations

import json
import logging
import random
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents import llm
from app.core.config import PROJECT_ROOT
from app.models import (
    Profile,
    Quiz,
    QuizAttempt,
    QuizKind,
    Role,
    SkillLevel,
    SkillSource,
    User,
)
from app.services import onboarding, profile_service, taxonomy_service
from app.services.audit import log_action

logger = logging.getLogger(__name__)

PROMPT_VERSION = "assessment.v1"
BANK_PATH = PROJECT_ROOT / "data" / "assessment_bank.json"
MAX_SKILLS = 5
DEFAULT_SKILLS = ["python.syntax", "python.data_structures", "db.sql", "tools.git", "web.http_apis"]
LEVELS = [SkillLevel.NONE, SkillLevel.BEGINNER, SkillLevel.INTERMEDIATE, SkillLevel.ADVANCED]
DIFFICULTY_NAMES = {1: "beginner", 2: "intermediate", 3: "advanced"}
ADVICE = {
    SkillLevel.NONE: "Start from the fundamentals; your roadmap will begin here.",
    SkillLevel.BEGINNER: "You know the basics. Practise with small exercises to move up.",
    SkillLevel.INTERMEDIATE: "Solid working knowledge. Build a project to reach advanced.",
    SkillLevel.ADVANCED: "Strong result. Focus your time on other gaps.",
}


# ================================================================ pure engine
def plan_length(n_skills: int, pool_size: int) -> int:
    """5-10 questions: two per skill, bounded by the pool."""
    return min(max(2 * n_skills, 5), 10, pool_size)


def skill_order(questions: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for q in questions:
        if q["skill_key"] not in seen:
            seen.append(q["skill_key"])
    return seen


def next_question(
    questions: list[dict[str, Any]], served: list[dict[str, Any]], total: int
) -> dict[str, Any] | None:
    """The next question to ask, or None when the check is finished."""
    if len(served) >= total:
        return None
    used = {s["qid"] for s in served}
    skills = skill_order(questions)
    if not skills:
        return None
    start = len(served) % len(skills)
    for offset in range(len(skills)):
        skill = skills[(start + offset) % len(skills)]
        history = [s for s in served if s["skill_key"] == skill]
        if history:
            last = history[-1]
            desired = (
                min(3, last["difficulty"] + 1)
                if last["correct"]
                else max(1, last["difficulty"] - 1)
            )
            prefer_higher = last["correct"]
        else:
            desired, prefer_higher = 2, False
        candidates = [q for q in questions if q["skill_key"] == skill and q["id"] not in used]
        if candidates:
            return min(
                candidates,
                key=lambda q: (
                    abs(q["difficulty"] - desired),
                    -q["difficulty"] if prefer_higher else q["difficulty"],
                ),
            )
    return None


def classify(served: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per-skill result: level, correct/answered counts and hardest correct difficulty."""
    out: dict[str, dict[str, Any]] = {}
    for skill in dict.fromkeys(s["skill_key"] for s in served):
        answers = [s for s in served if s["skill_key"] == skill]
        correct = [s for s in answers if s["correct"]]
        max_correct = max((s["difficulty"] for s in correct), default=0)
        rank = max_correct
        if rank > 0 and len(correct) / len(answers) < 0.5:
            rank -= 1
        out[skill] = {
            "level": LEVELS[rank].value,
            "correct": len(correct),
            "answered": len(answers),
            "max_correct_difficulty": max_correct,
        }
    return out


def shuffle_options(question: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    order = list(range(len(question["options"])))
    rng.shuffle(order)
    return {
        **question,
        "options": [question["options"][i] for i in order],
        "answer": order.index(question["answer"]),
    }


# ================================================================ question sources
@lru_cache
def load_bank() -> list[dict[str, Any]]:
    data = json.loads(BANK_PATH.read_text(encoding="utf-8"))
    return list(data["questions"])


def bank_skills() -> set[str]:
    return {q["skill_key"] for q in load_bank()}


def bank_questions(skill_keys: list[str]) -> list[dict[str, Any]]:
    return [{**q, "source": "bank"} for k in skill_keys for q in load_bank() if q["skill_key"] == k]


class GeneratedQuestion(BaseModel):
    skill_key: str
    difficulty: Literal[1, 2, 3]
    prompt: str
    options: list[str]
    answer_index: int
    explanation: str


class GeneratedPool(BaseModel):
    questions: list[GeneratedQuestion]


async def generate_questions(
    skills: list[tuple[str, str]], profile: Profile, role: Role | None
) -> list[dict[str, Any]]:
    """Ask Claude for 3 questions per skill; keep only well-formed ones."""
    listing = "\n".join(f"- {key}: {name}" for key, name in skills)
    content = (
        f"Target role: {role.name if role else profile.target_role or 'not specified'}\n"
        f"Write the questions in: {profile.preferred_language or 'English'}\n"
        f"Skills:\n{listing}"
    )
    pool = await llm.parse_structured(
        GeneratedPool, system=llm.load_prompt(PROMPT_VERSION), content=content, effort="medium"
    )
    allowed = {key for key, _ in skills}
    seen: set[tuple[str, int]] = set()
    out: list[dict[str, Any]] = []
    for q in pool.questions:
        options = [o.strip() for o in q.options if o.strip()]
        slot = (q.skill_key, q.difficulty)
        if (
            q.skill_key not in allowed
            or slot in seen
            or len(options) != 4
            or len(set(options)) != 4
            or not 0 <= q.answer_index < 4
            or not q.prompt.strip()
        ):
            continue
        seen.add(slot)
        out.append(
            {
                "skill_key": q.skill_key,
                "difficulty": q.difficulty,
                "prompt": q.prompt.strip(),
                "options": options,
                "answer": q.answer_index,
                "explanation": q.explanation.strip(),
                "source": "ai",
            }
        )
    return out


# ================================================================ DB workflow
async def choose_skills(
    db: AsyncSession, user: User, profile: Profile
) -> tuple[Role | None, list[str]]:
    """Up to 5 testable skills: the target role's most important ones, else the user's own."""
    role = await taxonomy_service.match_role(db, profile.target_role or profile.target_field)
    if role:
        keys = [r.skill.key for r in await taxonomy_service.role_requirements(db, role)]
    else:
        keys = [us.skill.key for us in await taxonomy_service.user_skills(db, user.id)]
        keys += DEFAULT_SKILLS
    keys = [k for k in dict.fromkeys(keys) if not k.startswith("soft.")]
    return role, keys


def _finalise_pool(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rng = random.Random()
    return [{**shuffle_options(q, rng), "id": f"q{i + 1}"} for i, q in enumerate(questions)]


async def build_quiz(db: AsyncSession, user: User, profile: Profile) -> Quiz:
    role, candidates = await choose_skills(db, user, profile)
    names = {s.key: s.name for s in await taxonomy_service.all_skills(db)}
    questions: list[dict[str, Any]] = []
    source = "bank"
    if llm.llm_configured():
        wanted = [(k, names[k]) for k in candidates[:MAX_SKILLS] if k in names]
        try:
            generated = await generate_questions(wanted, profile, role)
            # Fill any skill Claude under-covered from the bank.
            covered = {q["skill_key"] for q in generated}
            missing = [k for k, _ in wanted if k not in covered and k in bank_skills()]
            questions = generated + bank_questions(missing)
            source = "ai" if generated else "bank"
        except llm.LLMError as exc:
            logger.warning("Question generation failed, using the bank: %s", exc)
    if not questions:
        keys = [k for k in candidates if k in bank_skills()][:MAX_SKILLS]
        if not keys:
            keys = [k for k in DEFAULT_SKILLS if k in bank_skills()]
        questions = bank_questions(keys)
    questions = [{**q, "skill_name": names.get(q["skill_key"], q["skill_key"])} for q in questions]
    label = role.name if role else (profile.target_role or "General skills")
    return Quiz(
        user_id=user.id,
        kind=QuizKind.LEVEL_ASSESSMENT,
        title=f"Level check: {label}",
        questions=_finalise_pool(questions),
        passing_score=0.0,
        prompt_version=PROMPT_VERSION if source == "ai" else "bank.v1",
    )


async def active_attempt(db: AsyncSession, user: User) -> QuizAttempt | None:
    result = await db.execute(
        select(QuizAttempt)
        .join(Quiz)
        .where(
            QuizAttempt.user_id == user.id,
            QuizAttempt.completed_at.is_(None),
            Quiz.kind == QuizKind.LEVEL_ASSESSMENT,
        )
        .options(selectinload(QuizAttempt.quiz))
        .order_by(QuizAttempt.created_at.desc())
    )
    return result.scalars().first()


async def get_attempt(db: AsyncSession, user: User, attempt_id: str) -> QuizAttempt | None:
    result = await db.execute(
        select(QuizAttempt)
        .where(QuizAttempt.id == attempt_id, QuizAttempt.user_id == user.id)
        .options(selectinload(QuizAttempt.quiz))
    )
    return result.scalar_one_or_none()


async def latest_result(db: AsyncSession, user: User) -> QuizAttempt | None:
    result = await db.execute(
        select(QuizAttempt)
        .join(Quiz)
        .where(
            QuizAttempt.user_id == user.id,
            QuizAttempt.completed_at.is_not(None),
            Quiz.kind == QuizKind.LEVEL_ASSESSMENT,
        )
        .options(selectinload(QuizAttempt.quiz))
        .order_by(QuizAttempt.completed_at.desc())
    )
    return result.scalars().first()


async def start(db: AsyncSession, user: User) -> QuizAttempt:
    """Abandon any unfinished level check and start a fresh one."""
    profile = await profile_service.get_or_create_profile(db, user)
    old = await active_attempt(db, user)
    if old is not None:
        await db.delete(old.quiz)  # cascades to the unfinished attempt
    quiz = await build_quiz(db, user, profile)
    attempt = QuizAttempt(
        quiz=quiz, user_id=user.id, answers={}, per_question=[], started_at=datetime.now(UTC)
    )
    db.add_all([quiz, attempt])
    await log_action(
        db,
        "assessment.started",
        user_id=user.id,
        entity_type="quiz",
        details={"source": quiz.prompt_version, "questions": len(quiz.questions)},
    )
    await db.commit()
    return attempt


def total_questions(quiz: Quiz) -> int:
    return plan_length(len(skill_order(quiz.questions)), len(quiz.questions))


def current_question(attempt: QuizAttempt) -> dict[str, Any] | None:
    return next_question(
        attempt.quiz.questions, attempt.per_question, total_questions(attempt.quiz)
    )


def public_question(q: dict[str, Any]) -> dict[str, Any]:
    """What the browser may see: no answer, no explanation."""
    keys = ("id", "skill_key", "skill_name", "difficulty", "prompt", "options")
    return {k: q.get(k) for k in keys}


async def answer(
    db: AsyncSession, user: User, attempt: QuizAttempt, qid: str, choice: int
) -> QuizAttempt:
    """Record an answer to the *current* question; finishes the check when it was the last."""
    q = current_question(attempt)
    if q is None or q["id"] != qid:
        return attempt  # stale or replayed form submission: ignore
    correct = choice == q["answer"]
    attempt.per_question = [
        *attempt.per_question,
        {
            "qid": q["id"],
            "skill_key": q["skill_key"],
            "difficulty": q["difficulty"],
            "choice": choice,
            "correct": correct,
        },
    ]
    attempt.answers = {**attempt.answers, q["id"]: choice}
    if current_question(attempt) is None:
        await _finish(db, user, attempt)
    await db.commit()
    return attempt


async def _finish(db: AsyncSession, user: User, attempt: QuizAttempt) -> None:
    results = classify(attempt.per_question)
    answered = len(attempt.per_question)
    correct = sum(1 for s in attempt.per_question if s["correct"])
    attempt.score = round(100 * correct / answered, 1) if answered else 0.0
    attempt.completed_at = datetime.now(UTC)
    attempt.skill_levels = {k: v["level"] for k, v in results.items()}

    by_key = await taxonomy_service.skill_map(db)
    today = attempt.completed_at.date().isoformat()
    feedback: dict[str, Any] = {}
    for key, res in results.items():
        level = SkillLevel(res["level"])
        hardest = DIFFICULTY_NAMES.get(res["max_correct_difficulty"], "none")
        feedback[key] = {
            **res,
            "name": by_key[key].name if key in by_key else key,
            "advice": ADVICE[level],
        }
        if key in by_key:
            await taxonomy_service.upsert_user_skill(
                db,
                user.id,
                by_key[key],
                level,
                SkillSource.ASSESSMENT,
                evidence=(
                    f"Level check {today}: {res['correct']}/{res['answered']} correct, "
                    f"hardest correct: {hardest}"
                ),
                confidence=0.7,
            )
    attempt.feedback = feedback

    profile = await profile_service.get_or_create_profile(db, user)
    profile.level_summary = {
        "assessed_at": attempt.completed_at.isoformat(),
        "attempt_id": attempt.id,
        "score": attempt.score,
        "skills": {
            k: {
                "name": f["name"],
                "level": f["level"],
                "correct": f["correct"],
                "answered": f["answered"],
            }
            for k, f in feedback.items()
        },
        "skills_brief": ", ".join(f"{k}={f['level']}" for k, f in feedback.items()),
    }
    await onboarding.refresh_onboarding(db, user, profile)
    await log_action(
        db,
        "assessment.completed",
        user_id=user.id,
        entity_type="quiz_attempt",
        entity_id=attempt.id,
        details={"score": attempt.score, "levels": attempt.skill_levels},
    )
