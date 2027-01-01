"""Add source, owner and sale fields to items

Revision ID: 0003_item_extra_fields
Revises: 0002_item_cover
Create Date: 2027-01-01
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0003_item_extra_fields"
down_revision = "0002_item_cover"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("items") as batch_op:
        batch_op.add_column(
            sa.Column("source", sa.String(length=200), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("owner", sa.String(length=200), nullable=False, server_default="")
        )
        batch_op.add_column(sa.Column("sale_price", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("sale_date", sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column("buyer", sa.String(length=200), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("invoice_number", sa.String(length=120), nullable=False, server_default="")
        )


def downgrade() -> None:
    with op.batch_alter_table("items") as batch_op:
        batch_op.drop_column("invoice_number")
        batch_op.drop_column("buyer")
        batch_op.drop_column("sale_date")
        batch_op.drop_column("sale_price")
        batch_op.drop_column("owner")
        batch_op.drop_column("source")
