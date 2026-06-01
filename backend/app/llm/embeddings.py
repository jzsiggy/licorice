"""Text embeddings via Voyage AI (``voyage-law-2``, tuned for legal text).

When ``VOYAGE_API_KEY`` is unset, falls back to a deterministic local
pseudo-embedding so the indexing/retrieval pipeline still runs end-to-end (not
semantically meaningful — set the key for real retrieval quality).
"""

import hashlib
import logging
import math
from functools import lru_cache

from app.core.config import settings

logger = logging.getLogger(__name__)

MODEL = "voyage-law-2"
DIM = 1024  # voyage-law-2 output dimensionality


def is_enabled() -> bool:
    return bool(settings.voyage_api_key)


@lru_cache
def _client():
    import voyageai

    return voyageai.Client(api_key=settings.voyage_api_key)


def _fallback_vector(text: str) -> list[float]:
    """Deterministic unit vector seeded from the text (dev-only, not semantic)."""
    vec = [0.0] * DIM
    for token in text.lower().split():
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        vec[h % DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _embed(texts: list[str], input_type: str) -> list[list[float]]:
    if not texts:
        return []
    if is_enabled():
        try:
            resp = _client().embed(texts, model=MODEL, input_type=input_type)
            return resp.embeddings
        except Exception:  # noqa: BLE001 — fall back rather than break the request
            logger.exception("Voyage embedding failed; using local fallback")
    return [_fallback_vector(t) for t in texts]


def embed_documents(texts: list[str]) -> list[list[float]]:
    return _embed(texts, "document")


def embed_query(text: str) -> list[float]:
    return _embed([text], "query")[0]
