import enum
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import Enum, ForeignKey, Index, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.llm.embeddings import DIM
from app.models.base import TimestampMixin, UUIDMixin


class SourceType(str, enum.Enum):
    document_version = "document_version"
    email = "email"
    touchpoint = "touchpoint"


class Embedding(UUIDMixin, TimestampMixin, Base):
    """A chunk of deal content with its vector, for semantic retrieval."""

    __tablename__ = "embeddings"
    __table_args__ = (Index("ix_embeddings_deal", "deal_id"),)

    deal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("deals.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="embedding_source_type"), nullable=False
    )
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    chunk_idx: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(DIM), nullable=False)
