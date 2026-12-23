"""phase11 open educational resources library

Revision ID: 012843ba0936
Revises: e5cbf4f56c21
Create Date: 2026-12-23 16:37:37.269822

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '012843ba0936'
down_revision = 'e5cbf4f56c21'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('oer_resources',
    sa.Column('key', sa.String(length=100), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('url', sa.String(length=1000), nullable=False),
    sa.Column('provider', sa.String(length=160), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('level', sa.Enum('NONE', 'BEGINNER', 'INTERMEDIATE', 'ADVANCED', name='skilllevel', native_enum=False, length=20), nullable=False),
    sa.Column('format', sa.Enum('VIDEO', 'TEXT', 'INTERACTIVE', 'MIXED', name='oerformat', native_enum=False, length=20), nullable=False),
    sa.Column('media', sa.JSON(), nullable=False),
    sa.Column('resource_type', sa.String(length=30), nullable=False),
    sa.Column('language', sa.String(length=10), nullable=False),
    sa.Column('cost', sa.String(length=40), nullable=False),
    sa.Column('license', sa.String(length=40), nullable=False),
    sa.Column('license_url', sa.String(length=1000), nullable=False),
    sa.Column('license_note', sa.Text(), nullable=True),
    sa.Column('http_status', sa.Integer(), nullable=False),
    sa.Column('link_method', sa.String(length=20), nullable=False),
    sa.Column('page_title', sa.String(length=300), nullable=True),
    sa.Column('verified_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('oer_resources', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_oer_resources_format'), ['format'], unique=False)
        batch_op.create_index(batch_op.f('ix_oer_resources_key'), ['key'], unique=True)
        batch_op.create_index(batch_op.f('ix_oer_resources_level'), ['level'], unique=False)
        batch_op.create_index(batch_op.f('ix_oer_resources_license'), ['license'], unique=False)
        batch_op.create_index(batch_op.f('ix_oer_resources_provider'), ['provider'], unique=False)

    op.create_table('oer_resource_skills',
    sa.Column('resource_id', sa.String(length=36), nullable=False),
    sa.Column('skill_key', sa.String(length=100), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['resource_id'], ['oer_resources.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('resource_id', 'skill_key', name='uq_oer_skill')
    )
    with op.batch_alter_table('oer_resource_skills', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_oer_resource_skills_resource_id'), ['resource_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_oer_resource_skills_skill_key'), ['skill_key'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('oer_resource_skills', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_oer_resource_skills_skill_key'))
        batch_op.drop_index(batch_op.f('ix_oer_resource_skills_resource_id'))

    op.drop_table('oer_resource_skills')
    with op.batch_alter_table('oer_resources', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_oer_resources_provider'))
        batch_op.drop_index(batch_op.f('ix_oer_resources_license'))
        batch_op.drop_index(batch_op.f('ix_oer_resources_level'))
        batch_op.drop_index(batch_op.f('ix_oer_resources_key'))
        batch_op.drop_index(batch_op.f('ix_oer_resources_format'))

    op.drop_table('oer_resources')
