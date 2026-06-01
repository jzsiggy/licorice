import enum
import uuid

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class ChatRole(str, enum.Enum):
    client = "client"
    assistant = "assistant"


class MessageStatus(str, enum.Enum):
    sent = "sent"  # client messages
    pending_review = "pending_review"  # assistant answer held for attorney approval
    approved = "approved"  # visible to the client


class ClientChatSession(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "client_chat_sessions"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    grant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("external_access_grants.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), default="New conversation", nullable=False)

    messages: Mapped[list["ClientChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ClientChatMessage.created_at",
    )


class ClientChatMessage(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "client_chat_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("client_chat_sessions.id", ondelete="CASCADE"), nullable=False
    )
    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[ChatRole] = mapped_column(Enum(ChatRole, name="chat_role"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[MessageStatus] = mapped_column(
        Enum(MessageStatus, name="chat_message_status"), default=MessageStatus.sent, nullable=False
    )
    # Sensitivity score (0-100) for assistant answers; stored for the audit trail.
    sensitivity_score: Mapped[int | None] = mapped_column(Integer)

    session: Mapped["ClientChatSession"] = relationship(back_populates="messages")
