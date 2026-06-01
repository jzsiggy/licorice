"""AI review of a document uploaded against a diligence request.

Produces *candidate* findings only (severity advisory) — an attorney accepts or
dismisses them. For long documents, retrieves the most relevant chunks against
the request rather than sending the whole thing.
"""

import json
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm import embeddings
from app.llm.client import complete
from app.models.deal import Deal, DealType
from app.models.diligence import DDFindingCandidate, DDItem, Severity
from app.models.document import DocumentVersion
from app.models.embedding import Embedding, SourceType

logger = logging.getLogger(__name__)

_VALID_SEVERITY = {s.value for s in Severity}

_SYSTEM = (
    "You assist M&A due-diligence review. Given a diligence REQUEST and a "
    "responsive DOCUMENT, identify issues the deal team should be aware of "
    "(missing items, unfavorable terms, risks, inconsistencies). Consider the "
    "deal posture. Return ONLY a JSON array of objects with keys: severity "
    "(low|medium|high|critical), note (one sentence), location (where in the "
    "document, or null). Return [] if nothing is notable. Do not invent issues."
)


def _relevant_text(db: Session, version: DocumentVersion, request_text: str) -> str:
    """Most relevant chunks of the document for this request (falls back to head)."""
    if embeddings.is_enabled():
        qv = embeddings.embed_query(request_text)
        chunks = db.scalars(
            select(Embedding)
            .where(
                Embedding.source_type == SourceType.document_version,
                Embedding.source_id == version.id,
            )
            .order_by(Embedding.embedding.cosine_distance(qv))
            .limit(6)
        ).all()
        if chunks:
            return "\n\n".join(c.text for c in chunks)
    return (version.extracted_text or "")[:8000]


def review_upload(db: Session, deal: Deal, item: DDItem, version: DocumentVersion) -> list[DDFindingCandidate]:
    """Run AI review and persist candidate findings (pending attorney review)."""
    if not (version.extracted_text or "").strip():
        return []

    posture = "buy-side (acquirer's perspective)" if deal.type == DealType.buy_side_mna else "sell-side (target's perspective)"
    doc_text = _relevant_text(db, version, f"{item.title}\n{item.description or ''}")
    user = (
        f"DEAL POSTURE: {posture}\n\n"
        f"REQUEST: {item.title}\n{item.description or ''}\n\n"
        f"DOCUMENT ({version.filename}):\n{doc_text}"
    )
    reply = complete(system=_SYSTEM, user=user, max_tokens=1500)
    if not reply:
        return []

    try:
        text = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        logger.warning("Could not parse DD review output: %r", reply[:200])
        return []

    candidates = []
    for f in data if isinstance(data, list) else []:
        if not isinstance(f, dict) or not f.get("note"):
            continue
        sev = f.get("severity") if f.get("severity") in _VALID_SEVERITY else "medium"
        cand = DDFindingCandidate(
            deal_id=deal.id,
            dd_item_id=item.id,
            document_version_id=version.id,
            severity=Severity(sev),
            note=str(f["note"])[:4000],
            location=str(f["location"])[:1000] if f.get("location") else None,
        )
        db.add(cand)
        candidates.append(cand)
    db.flush()
    return candidates
