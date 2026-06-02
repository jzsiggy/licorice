"""Decide, by content, whether an incoming document is a revised version of an
existing deal document — or a brand-new one.

Primary signal is Claude (it understands "the same agreement, edited" vs. "a
different document of the same type"). Falls back to embedding similarity when
Claude is unavailable, and to "new document" when neither is configured. Never
uses the filename as the deciding factor.
"""

import logging
import math
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm import embeddings
from app.llm.client import complete
from app.llm.client import is_enabled as claude_enabled
from app.models.document import Document, DocumentVersion

logger = logging.getLogger(__name__)

EXCERPT = 2500
SIMILARITY_THRESHOLD = 0.85  # voyage-law-2: two versions of one doc score very high

_SYSTEM = (
    "You decide whether a newly received document is a revised version of one of "
    "the existing documents, or a brand-new document. Two documents are versions "
    "of each other when they are the same underlying instrument (same agreement, "
    "schedule, or letter) with edits — NOT merely the same type of document. "
    "Reply with ONLY the number of the matching existing document, or the word "
    "NONE. No other text."
)


def _candidates(
    db: Session, deal_id: uuid.UUID, folder_id: uuid.UUID | None = None
) -> list[tuple[Document, str]]:
    stmt = select(Document).where(Document.deal_id == deal_id)
    if folder_id is not None:
        stmt = stmt.where(Document.folder_id == folder_id)
    docs = db.scalars(stmt).all()
    out: list[tuple[Document, str]] = []
    for doc in docs:
        if not doc.current_version_id:
            continue
        ver = db.get(DocumentVersion, doc.current_version_id)
        if ver and ver.extracted_text:
            out.append((doc, ver.extracted_text))
    return out


def _ask_claude(text: str, candidates: list[tuple[Document, str]]) -> Document | None | str:
    """Returns matched Document, None (new), or "error" to fall through."""
    listing = "\n\n".join(
        f"[{i}] {doc.title}\n{rt[:EXCERPT]}" for i, (doc, rt) in enumerate(candidates)
    )
    user = (
        f"NEW DOCUMENT:\n{text[:EXCERPT]}\n\n"
        f"EXISTING DOCUMENTS:\n{listing}\n\n"
        "Which existing document is the new one a revised version of? "
        "Reply with the number or NONE."
    )
    reply = complete(system=_SYSTEM, user=user, max_tokens=8)
    if reply is None:
        return "error"
    token = reply.strip().split()[0].rstrip(".").lower() if reply.strip() else "none"
    if token.isdigit():
        idx = int(token)
        if 0 <= idx < len(candidates):
            return candidates[idx][0]
    return None


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


def _embedding_match(text: str, candidates: list[tuple[Document, str]]) -> Document | None:
    qv = embeddings.embed_query(text[:4000])
    best, best_sim = None, 0.0
    for doc, rt in candidates:
        sim = _cosine(qv, embeddings.embed_query(rt[:4000]))
        if sim > best_sim:
            best, best_sim = doc, sim
    return best if best_sim >= SIMILARITY_THRESHOLD else None


def find_matching_document(
    db: Session,
    deal_id: uuid.UUID,
    text: str | None,
    filename: str | None = None,
    *,
    folder_id: uuid.UUID | None = None,
    exclude_id: uuid.UUID | None = None,
) -> Document | None:
    """Existing document this content revises, or None for a new document.

    ``folder_id`` narrows the candidate set to one folder (e.g. data-room uploads
    only match within their request's folder). ``exclude_id`` drops a document from
    consideration — used to skip the empty placeholder a manual upload just created.
    """
    if not (text or "").strip():
        return None
    candidates = [
        c for c in _candidates(db, deal_id, folder_id) if c[0].id != exclude_id
    ]
    if not candidates:
        return None

    if claude_enabled():
        result = _ask_claude(text, candidates)
        if result != "error":
            return result  # Document or None — trust Claude's decision

    if embeddings.is_enabled():
        return _embedding_match(text, candidates)

    # No AI available — default to a new document (never guess from filename).
    return None
