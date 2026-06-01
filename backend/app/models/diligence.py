import enum
import uuid

from sqlalchemy import Boolean, Column, Enum, ForeignKey, String, Table, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class DDCategory(str, enum.Enum):
    corporate = "corporate"
    financial = "financial"
    ip = "ip"
    employment = "employment"
    litigation = "litigation"
    tax = "tax"
    real_estate = "real_estate"


class DDStatus(str, enum.Enum):
    open = "open"
    in_review = "in_review"  # set automatically when a document is uploaded
    satisfied = "satisfied"  # attorney-only
    flagged = "flagged"  # attorney-only


class Priority(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Severity(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class CandidateStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    dismissed = "dismissed"


# One document can satisfy several requests and one request can need several docs.
dd_item_documents = Table(
    "dd_item_documents",
    Base.metadata,
    Column("dd_item_id", UUID(as_uuid=True), ForeignKey("dd_items.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "document_version_id",
        UUID(as_uuid=True),
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class DDItem(UUIDMixin, TimestampMixin, Base):
    """A due-diligence request item."""

    __tablename__ = "dd_items"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[DDCategory] = mapped_column(Enum(DDCategory, name="dd_category"), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[DDStatus] = mapped_column(
        Enum(DDStatus, name="dd_status"), default=DDStatus.open, nullable=False
    )
    priority: Mapped[Priority] = mapped_column(
        Enum(Priority, name="dd_priority"), default=Priority.medium, nullable=False
    )
    assignee: Mapped[str | None] = mapped_column(String(255))
    # Set by the data-room uploader (the other side): a free-text note and an
    # "this request doesn't apply to us" flag. The attorney sees both, read-only.
    uploader_note: Mapped[str | None] = mapped_column(Text)
    not_applicable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    documents: Mapped[list["DocumentVersion"]] = relationship(  # noqa: F821
        "DocumentVersion", secondary=dd_item_documents
    )
    candidates: Mapped[list["DDFindingCandidate"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )
    findings: Mapped[list["DDFinding"]] = relationship(
        back_populates="item", cascade="all, delete-orphan"
    )


class DDFindingCandidate(UUIDMixin, TimestampMixin, Base):
    """AI-proposed finding, pending attorney review. Model output stored verbatim."""

    __tablename__ = "dd_finding_candidates"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    dd_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dd_items.id", ondelete="CASCADE"), nullable=False
    )
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="SET NULL")
    )
    severity: Mapped[Severity] = mapped_column(
        Enum(Severity, name="dd_severity"), default=Severity.medium, nullable=False
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str | None] = mapped_column(Text)
    status: Mapped[CandidateStatus] = mapped_column(
        Enum(CandidateStatus, name="dd_candidate_status"),
        default=CandidateStatus.pending,
        nullable=False,
    )

    item: Mapped["DDItem"] = relationship(back_populates="candidates")


class DDFinding(UUIDMixin, TimestampMixin, Base):
    """A clean, attorney-accepted finding (human-authored system-of-record row)."""

    __tablename__ = "dd_findings"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    dd_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dd_items.id", ondelete="CASCADE"), nullable=False
    )
    severity: Mapped[Severity] = mapped_column(
        Enum(Severity, name="dd_severity", create_type=False), nullable=False
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str | None] = mapped_column(Text)
    # The uploaded version this finding came from (carried over from the candidate).
    document_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", ondelete="SET NULL")
    )
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )

    item: Mapped["DDItem"] = relationship(back_populates="findings")
