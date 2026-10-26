"""Gap analysis: statuses, priorities, readiness and experience notes (pure functions)."""

from __future__ import annotations

from app.models import SkillLevel, SkillSource, UserStatus
from app.services.gap_analysis import Background, Holding, Requirement, analyze

L = SkillLevel


def req(key, level, *, weight=1.0, core=True, order=0):
    return Requirement(key, key.title(), "Cat", order, level, weight, core)


REQS = [
    req("syntax", L.ADVANCED, order=1),
    req("sql", L.INTERMEDIATE, order=2),
    req("git", L.INTERMEDIATE, order=3),
    req("docker", L.BEGINNER, core=False, weight=0.5, order=4),
]


def test_statuses_and_gap_steps():
    have = {
        "syntax": Holding(L.BEGINNER, SkillSource.ASSESSMENT),
        "git": Holding(L.ADVANCED, SkillSource.SELF_REPORTED),
    }
    report = analyze(REQS, have, Background())
    by = {i["skill_key"]: i for i in report["items"]}
    assert by["syntax"]["status"] == "partial" and by["syntax"]["gap_steps"] == 2
    assert by["sql"]["status"] == "missing" and by["sql"]["gap_steps"] == 2
    assert by["git"]["status"] == "met" and by["git"]["gap_steps"] == 0
    assert by["docker"]["status"] == "missing"
    assert report["counts"] == {"missing": 2, "partial": 1, "met": 1}
    assert report["strengths"] == ["Git"]
    assert by["syntax"]["verified"] is True and by["git"]["verified"] is False


def test_items_are_ordered_missing_then_partial_then_met_by_priority():
    report = analyze(REQS, {"syntax": Holding(L.BEGINNER, SkillSource.ASSESSMENT)}, Background())
    keys = [i["skill_key"] for i in report["items"]]
    assert keys[:2] == ["sql", "git"]  # core missing (priority 3.0) before nice-to-have
    assert keys[2] == "docker"
    assert keys[3] == "syntax"  # partial comes after missing


def test_priority_weights_core_and_weight():
    report = analyze(REQS, {}, Background())
    by = {i["skill_key"]: i for i in report["items"]}
    assert by["syntax"]["priority"] == 3 * 1.0 * 1.5
    assert by["docker"]["priority"] == 1 * 0.5 * 1.0


def test_readiness():
    assert analyze(REQS, {}, Background())["readiness"] == 0
    everything = {r.skill_key: Holding(L.ADVANCED, SkillSource.QUIZ) for r in REQS}
    assert analyze(REQS, everything, Background())["readiness"] == 100
    # syntax half-way (intermediate of advanced = 2/3), others none; nice-to-have counts half.
    partial = analyze(REQS, {"syntax": Holding(L.INTERMEDIATE, SkillSource.QUIZ)}, Background())
    assert partial["readiness"] == round(100 * (2 / 3) / (1 + 1 + 1 + 0.25))


def test_experience_notes():
    seeker = analyze(REQS, {}, Background(status=UserStatus.JOB_SEEKER))["experience_gaps"]
    assert any("portfolio projects" in n for n in seeker)
    assert any("work or internship" in n for n in seeker)
    student = analyze(REQS, {}, Background(status=UserStatus.STUDENT, projects=2))
    assert any("internship" in n for n in student["experience_gaps"])
    assert not any("portfolio projects" in n for n in student["experience_gaps"])
    cv_only = {"sql": Holding(L.BEGINNER, SkillSource.CV)}
    notes = analyze(REQS, cv_only, Background(projects=1))["experience_gaps"]
    assert any("level check" in n for n in notes)
