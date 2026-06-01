"""Chunk deal content and write embeddings for semantic retrieval.

Re-embeds on write (not on query). Each source's chunks are replaced atomically
so re-indexing a document/email/touchpoint stays consistent.
"""

import uuid

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.llm.embeddings import embed_documents
from app.models.embedding import Embedding, SourceType

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


def index_source(
    db: Session,
    *,
    deal_id: uuid.UUID,
    source_type: SourceType,
    source_id: uuid.UUID,
    text: str | None,
) -> int:
    """(Re)index one source. Returns the number of chunks written."""
    db.execute(
        delete(Embedding).where(
            Embedding.source_type == source_type, Embedding.source_id == source_id
        )
    )
    chunks = chunk_text(text or "")
    if not chunks:
        return 0
    vectors = embed_documents(chunks)
    for i, (chunk, vec) in enumerate(zip(chunks, vectors)):
        db.add(
            Embedding(
                deal_id=deal_id,
                source_type=source_type,
                source_id=source_id,
                chunk_idx=i,
                text=chunk,
                embedding=vec,
            )
        )
    db.flush()
    return len(chunks)
