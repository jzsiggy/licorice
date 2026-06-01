"""Anthropic (Claude) client wrapper.

A thin layer over the official ``anthropic`` SDK with one chokepoint for all
model calls. When ``ANTHROPIC_API_KEY`` is unset (the PoC default), ``complete``
returns ``None`` so callers can fall back gracefully instead of crashing.
"""

import logging
from functools import lru_cache

import anthropic

from app.core.config import settings

logger = logging.getLogger(__name__)

# Latest, most capable model (see the claude-api skill).
MODEL = "claude-opus-4-8"


def is_enabled() -> bool:
    return bool(settings.anthropic_api_key)


@lru_cache
def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def complete(
    *,
    system: str,
    user: str,
    max_tokens: int = 1024,
    cache_system: bool = False,
) -> str | None:
    """Single-shot completion. Returns the text, or ``None`` if unconfigured/failed.

    ``cache_system=True`` marks the system prompt for prompt caching — worth it
    when the system block is large and reused (e.g. RAG context), a no-op for
    short prompts that fall under the cacheable minimum.
    """
    if not is_enabled():
        return None

    system_block: dict = {"type": "text", "text": system}
    if cache_system:
        system_block["cache_control"] = {"type": "ephemeral"}

    try:
        resp = _client().messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            thinking={"type": "disabled"},
            system=[system_block],
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in resp.content if b.type == "text").strip()
    except Exception:  # noqa: BLE001 — PoC: never let an LLM failure break the request
        logger.exception("Claude completion failed")
        return None
