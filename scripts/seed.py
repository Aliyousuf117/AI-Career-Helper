"""Seed the skill taxonomy and the open educational resources library (and optionally a demo user).

Idempotent: running it again updates existing skills/roles instead of duplicating.

    python -m scripts.seed            # taxonomy only
    python -m scripts.seed --demo     # + demo@example.com / demo12345
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal, create_all_tables
from app.core.security import hash_password
from app.models import (
    Budget,
    Profile,
    User,
    UserStatus,
)
from app.services import oer as oer_service
from app.services import taxonomy_service

TAXONOMY_PATH = taxonomy_service.TAXONOMY_PATH
DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo12345"


async def seed_taxonomy(db: AsyncSession, path: Path = TAXONOMY_PATH) -> tuple[int, int]:
    """Upsert skills, roles and role requirements. Returns (n_skills, n_roles)."""
    return await taxonomy_service.sync_taxonomy(db, path)


async def seed_demo_user(db: AsyncSession) -> bool:
    """Create a demo job seeker targeting Python developer. Returns False if it exists."""
    found = await db.execute(select(User).where(User.email == DEMO_EMAIL))
    if found.scalar_one_or_none():
        return False
    user = User(
        email=DEMO_EMAIL,
        password_hash=hash_password(DEMO_PASSWORD),
        full_name="Demo User",
        is_verified=True,
    )
    user.profile = Profile(
        status=UserStatus.JOB_SEEKER,
        target_role="Python developer",
        target_field="Software engineering",
        headline="IT graduate moving into Python development",
        location="Muscat, Oman",
        weekly_hours=6,
        budget=Budget.FREE,
        learning_style="Hands-on projects",
    )
    db.add(user)
    await db.commit()
    return True


async def main(demo: bool) -> None:
    await create_all_tables()
    async with SessionLocal() as db:
        n_skills, n_roles = await seed_taxonomy(db)
        print(f"Seeded {n_skills} skills and {n_roles} roles from {TAXONOMY_PATH.name}")
        n_oer = await oer_service.sync_catalog(db)
        print(f"Seeded {n_oer} open educational resources from {oer_service.CATALOG_PATH.name}")
        if demo:
            created = await seed_demo_user(db)
            print(
                f"Demo user {'created' if created else 'already exists'}: "
                f"{DEMO_EMAIL} / {DEMO_PASSWORD}"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="also create a demo user")
    asyncio.run(main(parser.parse_args().demo))
