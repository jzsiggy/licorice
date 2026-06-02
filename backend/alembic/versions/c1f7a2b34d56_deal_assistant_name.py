"""deals.assistant_name

Revision ID: c1f7a2b34d56
Revises: b9d4e0a17c33
Create Date: 2026-06-02

"""

import sqlalchemy as sa
from alembic import op

revision = "c1f7a2b34d56"
down_revision = "b9d4e0a17c33"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("deals", sa.Column("assistant_name", sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column("deals", "assistant_name")
