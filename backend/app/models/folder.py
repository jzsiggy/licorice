import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import TimestampMixin, UUIDMixin


class DocumentFolder(UUIDMixin, TimestampMixin, Base):
    """A named, deal-scoped folder for organizing documents on the attorney side.

    Folders hold "terms" / correspondence documents (manual uploads and emailed
    attachments, the latter routed by AI). Due-diligence documents (uploaded
    through the data room) are not foldered here — they live under their request
    items and surface in a dedicated "Due diligence" view.
    """

    __tablename__ = "document_folders"

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
