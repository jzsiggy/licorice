import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin

# Which parties an email touches (matched from from/to/cc addresses).
email_parties = Table(
    "email_parties",
    Base.metadata,
    Column("email_id", UUID(as_uuid=True), ForeignKey("emails.id", ondelete="CASCADE"), primary_key=True),
    Column("party_id", UUID(as_uuid=True), ForeignKey("parties.id", ondelete="CASCADE"), primary_key=True),
)


class EmailThread(UUIDMixin, TimestampMixin, Base):
    """A group of emails on a deal, summarized as one timeline entry."""

    __tablename__ = "email_threads"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    subject: Mapped[str] = mapped_column(String(998), nullable=False)
    subject_key: Mapped[str] = mapped_column(String(998), nullable=False, index=True)
    summary: Mapped[str | None] = mapped_column(Text)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The unified-timeline entry representing this thread.
    touchpoint_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("touchpoints.id", ondelete="SET NULL")
    )

    emails: Mapped[list["Email"]] = relationship(
        back_populates="thread", cascade="all, delete-orphan", order_by="Email.received_at"
    )


class Email(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "emails"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    thread_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("email_threads.id", ondelete="CASCADE"), nullable=False
    )
    # Idempotency + threading keys from the raw message.
    resend_id: Mapped[str | None] = mapped_column(String(255))
    message_id: Mapped[str | None] = mapped_column(String(998), index=True)
    in_reply_to: Mapped[str | None] = mapped_column(String(998))
    references: Mapped[str | None] = mapped_column(Text)

    from_email: Mapped[str] = mapped_column(String(320), nullable=False)
    from_name: Mapped[str | None] = mapped_column(String(255))
    recipients: Mapped[list] = mapped_column(JSONB, default=list)  # [{email,name,kind}]
    subject: Mapped[str | None] = mapped_column(String(998))
    body_text: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    thread: Mapped["EmailThread"] = relationship(back_populates="emails")
    parties: Mapped[list["Party"]] = relationship(secondary=email_parties)  # noqa: F821
