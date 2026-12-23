"""setup wizard and dashboard layout

Revision ID: 043faff42d08
Revises: 012843ba0936
Create Date: 2026-12-24 00:37:57.554517

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '043faff42d08'
down_revision = '012843ba0936'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('learning_skills', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('preferred_formats', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('setup_completed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('dashboard_layout', sa.JSON(), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_column('dashboard_layout')
        batch_op.drop_column('setup_completed_at')
        batch_op.drop_column('preferred_formats')
        batch_op.drop_column('learning_skills')

