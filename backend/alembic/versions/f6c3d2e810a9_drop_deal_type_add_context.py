"""drop deals.type (+ deal_type enum), add deals.context

Revision ID: f6c3d2e810a9
Revises: e5b2c0a91d47
Create Date: 2026-06-02

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f6c3d2e810a9"
down_revision = "e5b2c0a91d47"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("deals", sa.Column("context", sa.Text(), nullable=True))
    op.drop_column("deals", "type")
    op.execute("DROP TYPE IF EXISTS deal_type")


def downgrade() -> None:
    deal_type = postgresql.ENUM("buy_side_mna", "sell_side_mna", name="deal_type")
    deal_type.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "deals",
        sa.Column("type", deal_type, nullable=False, server_default="buy_side_mna"),
    )
    op.alter_column("deals", "type", server_default=None)
    op.drop_column("deals", "context")
