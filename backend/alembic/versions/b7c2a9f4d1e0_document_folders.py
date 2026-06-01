"""document folders + documents.folder_id

Revision ID: b7c2a9f4d1e0
Revises: 6e3d78de4133
Create Date: 2026-05-31

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "b7c2a9f4d1e0"
down_revision = "6e3d78de4133"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_folders",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "deal_id",
            UUID(as_uuid=True),
            sa.ForeignKey("deals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_document_folders_deal_id", "document_folders", ["deal_id"])

    op.add_column(
        "documents",
        sa.Column(
            "folder_id",
            UUID(as_uuid=True),
            sa.ForeignKey("document_folders.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_documents_folder_id", "documents", ["folder_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_folder_id", table_name="documents")
    op.drop_column("documents", "folder_id")
    op.drop_index("ix_document_folders_deal_id", table_name="document_folders")
    op.drop_table("document_folders")
