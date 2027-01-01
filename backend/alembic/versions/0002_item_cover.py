"""Add cover filename to items

Revision ID: 0002_item_cover
Revises: 0001_initial
Create Date: 2027-01-01
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_item_cover"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("items") as batch_op:
        batch_op.add_column(sa.Column("cover_filename", sa.String(length=255), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("items") as batch_op:
        batch_op.drop_column("cover_filename")
