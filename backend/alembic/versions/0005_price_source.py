"""Distinguish legacy, provider and manually recorded prices."""

import sqlalchemy as sa
from alembic import op

revision = "0005_price_source"
down_revision = "0004_price_attempts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "price_snapshots",
        sa.Column("source", sa.String(12), nullable=False, server_default="legacy"),
    )


def downgrade() -> None:
    op.drop_column("price_snapshots", "source")
