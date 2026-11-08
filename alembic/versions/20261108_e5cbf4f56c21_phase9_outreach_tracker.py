"""phase9 outreach tracker: contacts and follow-ups on job matches, links on outreach messages

Revision ID: e5cbf4f56c21
Revises: adbfb9d02842
Create Date: 2026-11-08 16:51:32.267062

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e5cbf4f56c21"
down_revision = "adbfb9d02842"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("job_matches", schema=None) as batch_op:
        batch_op.add_column(sa.Column("contact_email", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("contact_name", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("contact_source", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("follow_up_at", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("cv_version_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_job_matches_cv_version", "cv_versions", ["cv_version_id"], ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("outreach_messages", schema=None) as batch_op:
        batch_op.add_column(sa.Column("job_match_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("cv_version_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_outreach_messages_job_match_id"), ["job_match_id"], unique=False
        )
        batch_op.create_foreign_key(
            "fk_outreach_job_match", "job_matches", ["job_match_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_foreign_key(
            "fk_outreach_cv_version", "cv_versions", ["cv_version_id"], ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("outreach_messages", schema=None) as batch_op:
        batch_op.drop_constraint("fk_outreach_cv_version", type_="foreignkey")
        batch_op.drop_constraint("fk_outreach_job_match", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_outreach_messages_job_match_id"))
        batch_op.drop_column("replied_at")
        batch_op.drop_column("cv_version_id")
        batch_op.drop_column("job_match_id")

    with op.batch_alter_table("job_matches", schema=None) as batch_op:
        batch_op.drop_constraint("fk_job_matches_cv_version", type_="foreignkey")
        batch_op.drop_column("cv_version_id")
        batch_op.drop_column("follow_up_at")
        batch_op.drop_column("contact_source")
        batch_op.drop_column("contact_name")
        batch_op.drop_column("contact_email")
