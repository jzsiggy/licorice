"""dd_findings.document_version_id

Revision ID: d4a9b7c1e2f3
Revises: c3f1a8e25d40
Create Date: 2026-05-31

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "d4a9b7c1e2f3"
down_revision = "c3f1a8e25d40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "dd_findings",
        sa.Column(
            "document_version_id",
            UUID(as_uuid=True),
            sa.ForeignKey("document_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("dd_findings", "document_version_id")
