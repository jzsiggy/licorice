"""drop deals.stage and deals.status

Revision ID: a8e1f4c93b22
Revises: f6c3d2e810a9
Create Date: 2026-06-02

"""

import sqlalchemy as sa
from alembic import op

revision = "a8e1f4c93b22"
down_revision = "f6c3d2e810a9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("deals", "stage")
    op.drop_column("deals", "status")


def downgrade() -> None:
    op.add_column("deals", sa.Column("status", sa.String(100), nullable=False, server_default="active"))
    op.add_column("deals", sa.Column("stage", sa.String(100), nullable=False, server_default="prospect"))
    op.alter_column("deals", "status", server_default=None)
    op.alter_column("deals", "stage", server_default=None)
