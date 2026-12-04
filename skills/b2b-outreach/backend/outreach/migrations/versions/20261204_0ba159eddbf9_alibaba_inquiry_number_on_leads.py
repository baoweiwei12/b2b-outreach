"""Alibaba.com inquiry numbers on leads; when a draft's text was last written

Revision ID: 0ba159eddbf9
Revises: 11709d11fdda
Create Date: 2026-12-04 20:14:42.457977
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0ba159eddbf9'
down_revision: str | None = '11709d11fdda'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('leads', schema=None) as batch_op:
        batch_op.add_column(sa.Column('alibaba', sa.String(length=64), server_default='', nullable=False))
    with op.batch_alter_table('drafts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('written_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('drafts', schema=None) as batch_op:
        batch_op.drop_column('written_at')
    with op.batch_alter_table('leads', schema=None) as batch_op:
        batch_op.drop_column('alibaba')
