"""permanent database: uploaded files and the release fingerprint

Revision ID: 8c1d5e2f7a40
Revises: 692a59c399a3
Create Date: 2026-12-25 21:00:00

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '8c1d5e2f7a40'
down_revision = '692a59c399a3'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'document_files',
        sa.Column('document_id', sa.String(length=36), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('document_id'),
    )
    op.create_table(
        'app_state',
        sa.Column('key', sa.String(length=60), nullable=False),
        sa.Column('value', sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint('key'),
    )


def downgrade() -> None:
    op.drop_table('app_state')
    op.drop_table('document_files')
