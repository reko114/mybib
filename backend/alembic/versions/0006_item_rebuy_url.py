"""Store the rebuy selling page of an item."""

import sqlalchemy as sa
from alembic import op

revision = "0006_item_rebuy_url"
down_revision = "0005_price_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "items", sa.Column("rebuy_url", sa.String(500), nullable=False, server_default="")
    )


def downgrade() -> None:
    op.drop_column("items", "rebuy_url")
