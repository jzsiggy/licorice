"""Replace due-diligence tables with generic document requests.

Drops the DD/findings tables + enums and creates document_requests / request_items
/ request_item_documents; adds external_access_grants.request_id. Destructive — the
deployment is test-only with no data to preserve.

Revision ID: b9d4e0a17c33
Revises: a8e1f4c93b22
Create Date: 2026-06-02

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "b9d4e0a17c33"
down_revision = "a8e1f4c93b22"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Drop the due-diligence world ---
    op.drop_table("dd_finding_candidates")
    op.drop_table("dd_findings")
    op.drop_table("dd_item_documents")
    op.drop_table("dd_items")
    for enum_name in ("dd_candidate_status", "dd_severity", "dd_status", "dd_priority", "dd_category"):
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")

    # --- Create document requests ---
    op.create_table(
        "document_requests",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("deal_id", UUID(as_uuid=True), sa.ForeignKey("deals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("folder_id", UUID(as_uuid=True), sa.ForeignKey("document_folders.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_document_requests_deal_id", "document_requests", ["deal_id"])

    op.create_table(
        "request_items",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("request_id", UUID(as_uuid=True), sa.ForeignKey("document_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_request_items_request_id", "request_items", ["request_id"])

    op.create_table(
        "request_item_documents",
        sa.Column("request_item_id", UUID(as_uuid=True), sa.ForeignKey("request_items.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("document_version_id", UUID(as_uuid=True), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True),
    )

    # --- Scope external links to a request ---
    op.add_column(
        "external_access_grants",
        sa.Column("request_id", UUID(as_uuid=True), sa.ForeignKey("document_requests.id", ondelete="CASCADE"), nullable=True),
    )


def downgrade() -> None:
    raise NotImplementedError("Forward-only: the DD schema is not restorable.")
