"""Deal-scoped retrieval-augmented answering.

Everything is filtered by ``deal_id`` — the assistant can only ever see the one
deal's content. Embeds the query, vector-searches the deal's chunks, assembles
context with deal metadata, and asks Claude.
"""

import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.client import complete
from app.llm.embeddings import embed_query
from app.models.deal import Deal, Party
from app.models.document import Document, DocumentVersion, VersionStatus
from app.models.email import Email
from app.models.embedding import Embedding, SourceType
from app.models.touchpoint import Touchpoint

_SYSTEM = (
    "You are an assistant to the attorneys working a single M&A deal. Answer the "
    "question using ONLY the deal context provided (documents, emails, notes). "
    "Refer to the bracketed source numbers that support your answer, e.g. [1]. If "
    "the context does not contain the answer, say so plainly rather than guessing. "
    "Be precise and concise; this is for a practicing attorney."
)


def _source_label(db: Session, emb: Embedding) -> str:
    if emb.source_type == SourceType.document_version:
        ver = db.get(DocumentVersion, emb.source_id)
        if ver:
            doc = db.get(Document, ver.document_id)
            return f"document: {doc.title if doc else 'Untitled'} v{ver.version_no}"
        return "document"
    if emb.source_type == SourceType.email:
        em = db.get(Email, emb.source_id)
        return f"email: {em.subject} (from {em.from_email})" if em else "email"
    if emb.source_type == SourceType.touchpoint:
        tp = db.get(Touchpoint, emb.source_id)
        return f"{tp.type.value}: {tp.title}" if tp else "note"
    return str(emb.source_type)


def retrieve(db: Session, deal_id: uuid.UUID, query: str, k: int = 8) -> list[Embedding]:
    qvec = embed_query(query)
    return list(
        db.scalars(
            select(Embedding)
            .where(Embedding.deal_id == deal_id)
            .order_by(Embedding.embedding.cosine_distance(qvec))
            .limit(k)
        ).all()
    )


def _deal_context(db: Session, deal: Deal) -> str:
    parties = db.scalars(select(Party).where(Party.deal_id == deal.id)).all()
    party_lines = "; ".join(f"{p.name} ({p.role})" for p in parties) or "none recorded"
    return (
        f"DEAL: {deal.name} — type {deal.type.value}, stage {deal.stage}, "
        f"status {deal.status}\nPARTIES: {party_lines}"
    )


def answer(db: Session, deal: Deal, query: str, k: int = 8) -> dict:
    """Returns {"answer": str, "sources": [{"label","snippet","source_type","source_id"}]}."""
    hits = retrieve(db, deal.id, query, k)
    sources = []
    context_blocks = []
    for i, emb in enumerate(hits, start=1):
        label = _source_label(db, emb)
        context_blocks.append(f"[{i}] ({label})\n{emb.text}")
        sources.append(
            {
                "label": label,
                "snippet": emb.text[:240],
                "source_type": emb.source_type.value,
                "source_id": str(emb.source_id),
            }
        )

    if not context_blocks:
        return {
            "answer": "There's no indexed content on this deal yet, so I can't answer from deal context.",
            "sources": [],
        }

    user = (
        f"{_deal_context(db, deal)}\n\n"
        f"RELEVANT CONTEXT:\n" + "\n\n".join(context_blocks) + f"\n\nQUESTION: {query}"
    )
    reply = complete(system=_SYSTEM, user=user, max_tokens=1024, cache_system=True)
    if reply is None:
        # No Claude key: return the retrieved context so the pipeline is still demoable.
        joined = "\n\n".join(f"{s['label']}: {s['snippet']}" for s in sources)
        reply = (
            "Claude is not configured, so here are the most relevant excerpts "
            f"retrieved for your question:\n\n{joined}"
        )
    return {"answer": reply, "sources": sources}


# --- Client chatbot: hard retrieval boundary (published documents only) ---

_CLIENT_SYSTEM = (
    "You are a client-facing assistant for a law firm's M&A client. You may explain "
    "the deal's status and the plain-language meaning of the client's own published "
    "deal documents, using ONLY the provided context. You must NOT give legal advice, "
    "opinions, recommendations, or predictions (e.g. whether to sign, accept terms, "
    "or how a dispute may resolve), and must not reveal internal analysis. For "
    "anything advisory, briefly say their attorney will follow up. "
    "Reply with ONLY a JSON object: {\"answer\": <plain-language reply to the "
    "client>, \"sensitivity\": <integer 0-100 — how risky this is to send WITHOUT "
    "attorney review; 0 = pure status/logistics, 100 = clearly legal advice>, "
    "\"advisory\": <true if the question seeks legal advice/opinion/recommendation>}."
)


def client_published_chunks(db: Session, deal: Deal, query: str, k: int = 6) -> list[Embedding]:
    """The ONLY content a client can retrieve: chunks of this deal's published
    document versions. Touchpoints, emails, findings, and draft/unpublished
    documents are excluded by construction."""
    published_ids = set(
        db.scalars(
            select(DocumentVersion.id).where(
                DocumentVersion.deal_id == deal.id,
                DocumentVersion.status == VersionStatus.published,
            )
        ).all()
    )
    if not published_ids:
        return []
    qv = embed_query(query)
    return list(
        db.scalars(
            select(Embedding)
            .where(
                Embedding.deal_id == deal.id,
                Embedding.source_type == SourceType.document_version,
                Embedding.source_id.in_(published_ids),
            )
            .order_by(Embedding.embedding.cosine_distance(qv))
            .limit(k)
        ).all()
    )


def client_answer(db: Session, deal: Deal, query: str, k: int = 6) -> dict | None:
    """Answer a client's question using ONLY published documents + deal status.

    Internal touchpoints, emails, findings, and unpublished/draft documents are
    never retrieved — the boundary is the query itself. Returns
    {"answer","sensitivity","advisory"}, or None if the model is unavailable.
    """
    hits = client_published_chunks(db, deal, query, k)
    context_blocks = []
    for emb in hits:
        ver = db.get(DocumentVersion, emb.source_id)
        doc = db.get(Document, ver.document_id) if ver else None
        context_blocks.append(f"[{doc.title if doc else 'document'}]\n{emb.text}")

    user = (
        f"DEAL STATUS: {deal.name} — stage {deal.stage}, status {deal.status}.\n\n"
        "PUBLISHED DOCUMENTS:\n"
        + ("\n\n".join(context_blocks) if context_blocks else "(no published documents)")
        + f"\n\nCLIENT QUESTION: {query}"
    )
    reply = complete(system=_CLIENT_SYSTEM, user=user, max_tokens=1024)
    if reply is None:
        return None
    try:
        text = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        data = json.loads(text)
        sensitivity = max(0, min(100, int(data.get("sensitivity", 100))))
        return {
            "answer": str(data.get("answer", "")).strip(),
            "sensitivity": sensitivity,
            "advisory": bool(data.get("advisory", False)),
        }
    except (json.JSONDecodeError, ValueError, TypeError):
        # Couldn't parse a structured response — treat as sensitive, route to attorney.
        return {"answer": reply.strip(), "sensitivity": 100, "advisory": True}
