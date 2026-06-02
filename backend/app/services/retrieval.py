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


def _source_info(db: Session, emb: Embedding) -> dict:
    """Structured display fields for a retrieved chunk so the UI can render a source
    card by type: {kind, title, meta, label, document_id}."""
    if emb.source_type == SourceType.document_version:
        ver = db.get(DocumentVersion, emb.source_id)
        doc = db.get(Document, ver.document_id) if ver else None
        title = (doc.title if doc else None) or (ver.filename if ver else "Document")
        return {
            "kind": "document",
            "title": title,
            "meta": f"Version {ver.version_no}" if ver else "",
            "label": f"document: {title} v{ver.version_no}" if ver else "document",
            "document_id": str(ver.document_id) if ver else None,
        }
    if emb.source_type == SourceType.email:
        em = db.get(Email, emb.source_id)
        subject = (em.subject if em else None) or "(no subject)"
        return {
            "kind": "email",
            "title": subject,
            "meta": f"From {em.from_email}" if em else "",
            "label": f"email: {subject} (from {em.from_email})" if em else "email",
            "document_id": None,
        }
    if emb.source_type == SourceType.touchpoint:
        tp = db.get(Touchpoint, emb.source_id)
        return {
            "kind": "note",
            "title": tp.title if tp else "Note",
            "meta": tp.type.value.capitalize() if tp else "Note",
            "label": f"{tp.type.value}: {tp.title}" if tp else "note",
            "document_id": None,
        }
    return {"kind": "source", "title": str(emb.source_type), "meta": "", "label": str(emb.source_type), "document_id": None}


def _source_label(db: Session, emb: Embedding) -> str:
    return _source_info(db, emb)["label"]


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
        f"PROJECT: {deal.name}\n"
        f"CONTEXT: {deal.context or '(no context provided)'}\n"
        f"PARTIES: {party_lines}"
    )


def _attached_items(db: Session, deal: Deal, version_ids) -> list[tuple[dict, str]]:
    """Context items for documents the user attached to the question (shown first)."""
    items = []
    for vid in version_ids or []:
        ver = db.get(DocumentVersion, vid)
        if not ver or ver.deal_id != deal.id or not ver.extracted_text:
            continue
        doc = db.get(Document, ver.document_id)
        title = (doc.title if doc else None) or ver.filename
        info = {
            "kind": "document",
            "title": title,
            "meta": f"Attached · Version {ver.version_no}",
            "label": f"attached: {title}",
            "document_id": str(ver.document_id),
            "source_type": "document_version",
            "source_id": str(ver.id),
        }
        items.append((info, ver.extracted_text[:6000]))
    return items


def answer(db: Session, deal: Deal, query: str, k: int = 8, attachment_version_ids=None) -> dict:
    """Returns {"answer", "sources"}. Documents attached to the question are placed
    first in context (and as sources), then semantically-retrieved chunks."""
    attached = _attached_items(db, deal, attachment_version_ids)
    attached_versions = {it[0]["source_id"] for it in attached}

    items = list(attached)  # (info, text), attachments first
    for emb in retrieve(db, deal.id, query, k):
        # Skip a retrieved chunk if its version was already attached above.
        if emb.source_type == SourceType.document_version and str(emb.source_id) in attached_versions:
            continue
        info = _source_info(db, emb)
        info["source_type"] = emb.source_type.value
        info["source_id"] = str(emb.source_id)
        items.append((info, emb.text))

    if not items:
        return {
            "answer": "There's no indexed content on this deal yet, so I can't answer from deal context.",
            "sources": [],
        }

    sources = []
    context_blocks = []
    for i, (info, text) in enumerate(items, start=1):
        context_blocks.append(f"[{i}] ({info['label']})\n{text}")
        sources.append(
            {
                "label": info["label"],
                "title": info["title"],
                "meta": info["meta"],
                "kind": info["kind"],
                "snippet": text[:600],
                "source_type": info["source_type"],
                "source_id": info["source_id"],
                "document_id": info["document_id"],
            }
        )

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
        f"PROJECT: {deal.name}.\n\n"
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
