"""Adaptive level check: pure engine rules, question bank integrity, and the HTTP flow."""

from __future__ import annotations

import random
import re

from sqlalchemy import select

from app.models import Profile, QuizAttempt, SkillSource, UserSkill
from app.services import assessment
from tests.conftest import register


def _pool(skills=("a", "b"), difficulties=(1, 2, 3)):
    return [
        {"id": f"{s}{d}", "skill_key": s, "difficulty": d, "answer": 0}
        for s in skills
        for d in difficulties
    ]


def _serve(q, correct):
    return {
        "qid": q["id"],
        "skill_key": q["skill_key"],
        "difficulty": q["difficulty"],
        "correct": correct,
    }


# ---------------------------------------------------------------- engine
def test_first_question_is_intermediate_and_skills_rotate():
    pool = _pool()
    first = assessment.next_question(pool, [], total=4)
    assert (first["skill_key"], first["difficulty"]) == ("a", 2)
    second = assessment.next_question(pool, [_serve(first, True)], total=4)
    assert (second["skill_key"], second["difficulty"]) == ("b", 2)


def test_difficulty_goes_up_after_correct_and_down_after_wrong():
    pool = _pool()
    served = [_serve(pool[1], True), _serve(pool[4], False)]  # a2 correct, b2 wrong
    third = assessment.next_question(pool, served, total=4)
    assert (third["skill_key"], third["difficulty"]) == ("a", 3)
    served.append(_serve(third, True))
    fourth = assessment.next_question(pool, served, total=4)
    assert (fourth["skill_key"], fourth["difficulty"]) == ("b", 1)
    served.append(_serve(fourth, True))
    assert assessment.next_question(pool, served, total=4) is None


def test_never_repeats_a_question_and_falls_back_to_nearest_difficulty():
    pool = _pool(skills=("a",))
    served = [_serve(pool[1], True), _serve(pool[2], True)]  # a2, a3 used; wants 3 again
    nxt = assessment.next_question(pool, served, total=5)
    assert nxt["id"] == "a1"
    served.append(_serve(nxt, True))
    assert assessment.next_question(pool, served, total=5) is None  # pool exhausted


def test_classify_levels():
    def s(d, ok, k="a"):
        return {"skill_key": k, "difficulty": d, "correct": ok}

    res = assessment.classify(
        [s(2, True), s(3, True)]
        + [s(2, True, "b"), s(3, False, "b")]
        + [s(2, False, "c"), s(1, True, "c")]
        + [s(2, False, "d"), s(1, False, "d")]
        + [s(2, True, "e"), s(3, False, "e"), s(2, False, "e")]
    )
    assert res["a"]["level"] == "advanced"
    assert res["b"]["level"] == "intermediate"
    assert res["c"]["level"] == "beginner"
    assert res["d"]["level"] == "none"
    assert res["e"]["level"] == "beginner"  # 1/3 correct lowers one step


def test_plan_length_bounds():
    assert assessment.plan_length(1, 30) == 5
    assert assessment.plan_length(4, 30) == 8
    assert assessment.plan_length(7, 30) == 10
    assert assessment.plan_length(3, 4) == 4


def test_shuffle_keeps_the_correct_answer():
    q = {"options": ["right", "w1", "w2", "w3"], "answer": 0}
    for seed in range(20):
        shuffled = assessment.shuffle_options(q, random.Random(seed))
        assert shuffled["options"][shuffled["answer"]] == "right"


def test_question_bank_is_well_formed():
    bank = assessment.load_bank()
    by_skill: dict[str, set[int]] = {}
    for q in bank:
        assert len(q["options"]) == 4 and len(set(q["options"])) == 4
        assert 0 <= q["answer"] < 4
        assert q["explanation"]
        by_skill.setdefault(q["skill_key"], set()).add(q["difficulty"])
    assert all(d == {1, 2, 3} for d in by_skill.values())
    assert len(by_skill) >= 10


# ---------------------------------------------------------------- HTTP flow (bank, no API key)
HX = {"HX-Request": "true"}


async def _answer_all(client, db, correct: bool) -> str:
    resp = await client.post("/assessment/start", headers=HX)
    assert resp.status_code == 200 and "Question 1 of" in resp.text
    attempt_id = re.search(r"/assessment/([\w-]+)/answer", resp.text).group(1)
    for _ in range(12):
        qid = re.search(r'name="qid" value="(q\d+)"', resp.text).group(1)
        db.expire_all()
        attempt = (
            await db.execute(select(QuizAttempt).where(QuizAttempt.id == attempt_id))
        ).scalar_one()
        await db.refresh(attempt, ["quiz"])
        question = next(q for q in attempt.quiz.questions if q["id"] == qid)
        assert question["explanation"] not in resp.text  # answers/explanations never leak
        choice = question["answer"] if correct else -1
        resp = await client.post(
            f"/assessment/{attempt_id}/answer", data={"qid": qid, "choice": choice}, headers=HX
        )
        if resp.headers.get("HX-Redirect"):
            return resp.headers["HX-Redirect"]
    raise AssertionError("level check never finished")


async def test_full_level_check_updates_profile_and_skills(auth_client, seeded):
    db = seeded
    await auth_client.patch("/api/v1/me/profile", json={"target_role": "Python developer"})
    page = await auth_client.get("/assessment")
    assert "Skills for Python Developer" in page.text

    result_url = await _answer_all(auth_client, db, correct=True)
    result = await auth_client.get(result_url)
    assert result.status_code == 200 and "100%" in result.text

    db.expire_all()
    profile = (await db.execute(select(Profile))).scalar_one()
    assert profile.level_summary["score"] == 100.0
    levels = {k: v["level"] for k, v in profile.level_summary["skills"].items()}
    assert "python.syntax" in levels and set(levels.values()) <= {"intermediate", "advanced"}
    skills = (await db.execute(select(UserSkill))).scalars().all()
    assert skills and all(s.source == SkillSource.ASSESSMENT and s.verified for s in skills)


async def test_not_sure_answers_give_level_none(auth_client, seeded):
    result_url = await _answer_all(auth_client, seeded, correct=False)
    seeded.expire_all()
    profile = (await seeded.execute(select(Profile))).scalar_one()
    assert result_url.endswith("/result")
    assert {v["level"] for v in profile.level_summary["skills"].values()} == {"none"}


async def test_results_are_private(auth_client, client, seeded):
    result_url = await _answer_all(auth_client, seeded, correct=True)
    auth_client.cookies.clear()
    await register(client, email="other@example.com")
    assert (await client.get(result_url)).status_code == 404
