import enum
import secrets
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class ExternalRole(str, enum.Enum):
    data_room_uploader = "data_room_uploader"
    client = "client"  # used in Phase 5


def _new_token() -> str:
    return secrets.token_urlsafe(32)


class ExternalAccessGrant(UUIDMixin, TimestampMixin, Base):
    """A deal-scoped magic-link grant for an external guest (no Clerk account).

    The reusable external-identity mechanism: the data room (Phase 3) and the
    client chatbot (Phase 5) both authenticate guests by this token.
    """

    __tablename__ = "external_access_grants"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    # Set for data-room uploader links (scopes the link to one request); null for
    # deal-wide client-chat links.
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("document_requests.id", ondelete="CASCADE")
    )
    role: Mapped[ExternalRole] = mapped_column(
        Enum(ExternalRole, name="external_role"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    token: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, default=_new_token, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
