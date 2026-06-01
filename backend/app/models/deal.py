import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class DealType(str, enum.Enum):
    buy_side_mna = "buy_side_mna"
    sell_side_mna = "sell_side_mna"


class Deal(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "deals"

    # The owning firm — a Clerk Organization id (e.g. "org_2ab…"); "dev-org" in
    # the no-Clerk dev fallback. Firms/memberships are managed by Clerk, not here.
    org_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[DealType] = mapped_column(Enum(DealType, name="deal_type"), nullable=False)
    stage: Mapped[str] = mapped_column(String(100), default="prospect", nullable=False)
    status: Mapped[str] = mapped_column(String(100), default="active", nullable=False)
    # Unique inbound address for passive email capture (wired in Phase 1).
    project_email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    # 0-100 caution level for the client chatbot review gate (used in Phase 5).
    review_gate_threshold: Mapped[int] = mapped_column(default=50, nullable=False)

    parties: Mapped[list["Party"]] = relationship(
        back_populates="deal", cascade="all, delete-orphan"
    )


class Party(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "parties"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Free-text role that also encodes which side a party is on
    # (e.g. "buyer", "seller_counsel", "lender", "advisor").
    role: Mapped[str] = mapped_column(String(100), nullable=False)

    deal: Mapped["Deal"] = relationship(back_populates="parties")
    contacts: Mapped[list["Contact"]] = relationship(
        back_populates="party", cascade="all, delete-orphan"
    )


class Contact(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "contacts"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    party_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("parties.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Email powers automatic association of inbound mail to parties (Phase 1).
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    title: Mapped[str | None] = mapped_column(Text)

    party: Mapped["Party"] = relationship(back_populates="contacts")
