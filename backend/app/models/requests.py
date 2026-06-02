"""Document requests — generic, multi-request replacement for due diligence.

A project has many named ``DocumentRequest``s, each a checklist of ``RequestItem``s
(documents to collect). Each request auto-creates a matching folder; uploads link to
the item and land in that folder. Per-request data-room links are issued via
``ExternalAccessGrant`` (with ``request_id`` set).
"""

import uuid

from sqlalchemy import Column, ForeignKey, String, Table, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin

# A request item can be satisfied by several document versions.
request_item_documents = Table(
    "request_item_documents",
    Base.metadata,
    Column(
        "request_item_id",
        UUID(as_uuid=True),
        ForeignKey("request_items.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "document_version_id",
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class DocumentRequest(UUIDMixin, TimestampMixin, Base):
    """A named set of documents requested for a project (e.g. "Onboarding docs")."""

    __tablename__ = "document_requests"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # The folder auto-created for this request; uploads land here too.
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_folders.id", ondelete="SET NULL")
    )

    items: Mapped[list["RequestItem"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        order_by="RequestItem.created_at",
    )


class RequestItem(UUIDMixin, TimestampMixin, Base):
    """A single document asked for within a request."""

    __tablename__ = "request_items"

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_requests.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    request: Mapped["DocumentRequest"] = relationship(back_populates="items")
    documents: Mapped[list["DocumentVersion"]] = relationship(  # noqa: F821
        "DocumentVersion", secondary=request_item_documents
    )
