"""The taxonomy seed is valid, idempotent and referentially consistent."""

from __future__ import annotations

from sqlalchemy import func, select

from app.models import Role, RoleSkillRequirement, Skill
from scripts.seed import seed_demo_user, seed_taxonomy


async def test_seed_is_idempotent(db):
    n_skills, n_roles = await seed_taxonomy(db)
    await seed_taxonomy(db)  # second run must not duplicate
    assert (await db.execute(select(func.count()).select_from(Skill))).scalar_one() == n_skills
    assert (await db.execute(select(func.count()).select_from(Role))).scalar_one() == n_roles
    reqs = (await db.execute(select(func.count()).select_from(RoleSkillRequirement))).scalar_one()
    assert reqs > 0


async def test_python_developer_role_exists(db):
    await seed_taxonomy(db)
    role = (await db.execute(select(Role).where(Role.key == "python_developer"))).scalar_one()
    assert role.name == "Python Developer"


async def test_demo_user(db):
    assert await seed_demo_user(db) is True
    assert await seed_demo_user(db) is False


async def test_a_fresh_database_gets_the_taxonomy_at_startup(db):
    """Each Vercel instance starts with an empty SQLite file; startup loads the taxonomy once."""
    from app.services import taxonomy_service

    assert await taxonomy_service.ensure_taxonomy(db) is True
    assert await taxonomy_service.ensure_taxonomy(db) is False  # already complete
    roles = await taxonomy_service.all_roles(db)
    assert len(roles) == 10
    assert {r.field for r in roles} == {"Software engineering", "Data", "DevOps and cloud"}


async def test_new_roles_match_common_job_titles(db, seeded):
    from app.services import taxonomy_service

    for text, key in [
        ("Junior full stack developer", "full_stack_developer"),
        ("QA engineer", "qa_engineer"),
        ("data scientist", "data_scientist"),
        ("Data engineer", "data_engineer"),
        ("ML engineer", "ml_engineer"),
        ("Cloud engineer", "devops_engineer"),
        ("data analyst", "data_analyst"),
    ]:
        role = await taxonomy_service.match_role(db, text)
        assert role is not None and role.key == key, text
