import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class TouchpointType(str, enum.Enum):
    email = "email"
    meeting = "meeting"
    call = "call"
    note = "note"


class Touchpoint(UUIDMixin, TimestampMixin, Base):
    """A single event on a deal's unified activity timeline."""

    __tablename__ = "touchpoints"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[TouchpointType] = mapped_column(
        Enum(TouchpointType, name="touchpoint_type"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
