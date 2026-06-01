import enum
import uuid

from sqlalchemy import Enum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class VersionStatus(str, enum.Enum):
    draft = "draft"
    published = "published"


class VersionOrigin(str, enum.Enum):
    manual = "manual"
    uploaded = "uploaded"
    assistant = "assistant"


class Document(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "documents"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    # Attorney-side folder this document lives in. Null = unfiled (or a diligence
    # document, which is surfaced under its request item rather than a folder).
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_folders.id", ondelete="SET NULL"), index=True
    )
    # Pointer to the latest published version; nullable until the first version lands.
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_versions.id", use_alter=True)
    )

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        foreign_keys="DocumentVersion.document_id",
        order_by="DocumentVersion.version_no",
    )


class DocumentVersion(UUIDMixin, TimestampMixin, Base):
    """Immutable record of a single uploaded/generated version of a document."""

    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_no", name="uq_version_doc_no"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    s3_key: Mapped[str] = mapped_column(String(1024), nullable=False)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(255))
    # Extracted plain text, used by the redline diff and (later) embeddings.
    extracted_text: Mapped[str | None] = mapped_column(Text)
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    status: Mapped[VersionStatus] = mapped_column(
        Enum(VersionStatus, name="version_status"),
        default=VersionStatus.published,
        nullable=False,
    )
    origin: Mapped[VersionOrigin] = mapped_column(
        Enum(VersionOrigin, name="version_origin"),
        default=VersionOrigin.uploaded,
        nullable=False,
    )
    source: Mapped[str | None] = mapped_column(String(100))
    # AI "what changed and why it matters" summary; populated in Phase 2.
    change_summary: Mapped[str | None] = mapped_column(Text)
    # Set when this version was captured from an inbound email attachment.
    email_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("emails.id", ondelete="SET NULL")
    )
    # Set when this version was uploaded by an external guest (data room).
    grant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("external_access_grants.id", ondelete="SET NULL")
    )

    document: Mapped["Document"] = relationship(
        back_populates="versions", foreign_keys=[document_id]
    )
