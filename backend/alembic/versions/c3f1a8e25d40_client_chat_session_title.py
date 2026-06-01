"""client_chat_sessions.title

Revision ID: c3f1a8e25d40
Revises: b7c2a9f4d1e0
Create Date: 2026-05-31

"""

import sqlalchemy as sa
from alembic import op

revision = "c3f1a8e25d40"
down_revision = "b7c2a9f4d1e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "client_chat_sessions",
        sa.Column(
            "title",
            sa.String(255),
            nullable=False,
            server_default="New conversation",
        ),
    )
    op.alter_column("client_chat_sessions", "title", server_default=None)


def downgrade() -> None:
    op.drop_column("client_chat_sessions", "title")
