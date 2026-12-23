"""project file attachments

Revision ID: 692a59c399a3
Revises: 043faff42d08
Create Date: 2026-12-24 01:38:49.633457

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '692a59c399a3'
down_revision = '043faff42d08'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.add_column(sa.Column('document_id', sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            'fk_projects_document', 'documents', ['document_id'], ['id'], ondelete='SET NULL'
        )



def downgrade() -> None:
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.drop_constraint('fk_projects_document', type_='foreignkey')
        batch_op.drop_column('document_id')

