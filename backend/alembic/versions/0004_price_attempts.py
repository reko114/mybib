"""Track the last check even when no price is available."""

import sqlalchemy as sa

from alembic import op

revision = "0004_price_attempts"
down_revision = "0003_item_extra_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "price_attempts",
        sa.Column(
            "item_id", sa.Integer(), sa.ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("platform", sa.String(40), primary_key=True),
        sa.Column("attempted_at", sa.DateTime(), nullable=False),
    )
    op.execute("""
        INSERT INTO price_attempts (item_id, platform, attempted_at)
        SELECT item_id, platform, MAX(fetched_at) FROM price_snapshots GROUP BY item_id, platform
    """)


def downgrade() -> None:
    op.drop_table("price_attempts")
