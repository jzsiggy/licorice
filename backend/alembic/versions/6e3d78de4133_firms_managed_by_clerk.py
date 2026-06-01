"""firms managed by clerk

Revision ID: 6e3d78de4133
Revises: ef1721fc92c0
Create Date: 2026-05-31 10:06:32.777184

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '6e3d78de4133'
down_revision: Union[str, None] = 'ef1721fc92c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # deals.org_id becomes the Clerk organization id (string) instead of a FK
    # into our own organizations table, which (with memberships) Clerk replaces.
    op.execute("ALTER TABLE deals DROP CONSTRAINT IF EXISTS deals_org_id_fkey")
    op.alter_column(
        "deals",
        "org_id",
        type_=sa.String(length=255),
        postgresql_using="org_id::text",
        existing_nullable=False,
    )
    op.create_index("ix_deals_org_id", "deals", ["org_id"])
    op.drop_table("memberships")
    op.drop_table("organizations")
    op.execute("DROP TYPE IF EXISTS role")


def downgrade() -> None:
    op.execute(
        "CREATE TYPE role AS ENUM ('attorney', 'paralegal', 'admin')"
    )
    op.create_table(
        "organizations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "memberships",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("org_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.Enum("attorney", "paralegal", "admin", name="role", create_type=False), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "user_id", name="uq_membership_org_user"),
    )
    op.drop_index("ix_deals_org_id", table_name="deals")
    op.alter_column(
        "deals", "org_id", type_=sa.UUID(), postgresql_using="org_id::uuid", existing_nullable=False
    )
    op.create_foreign_key(
        "deals_org_id_fkey", "deals", "organizations", ["org_id"], ["id"], ondelete="CASCADE"
    )
