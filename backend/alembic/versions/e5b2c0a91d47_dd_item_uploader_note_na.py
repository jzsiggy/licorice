"""dd_items uploader_note + not_applicable

Revision ID: e5b2c0a91d47
Revises: d4a9b7c1e2f3
Create Date: 2026-06-01

"""

import sqlalchemy as sa
from alembic import op

revision = "e5b2c0a91d47"
down_revision = "d4a9b7c1e2f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dd_items", sa.Column("uploader_note", sa.Text(), nullable=True))
    op.add_column(
        "dd_items",
        sa.Column("not_applicable", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("dd_items", "not_applicable", server_default=None)


def downgrade() -> None:
    op.drop_column("dd_items", "not_applicable")
    op.drop_column("dd_items", "uploader_note")
