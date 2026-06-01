"""LLM-backed summaries with deterministic fallbacks for when Claude is off."""

from app.llm.client import complete
from app.services.redline import redline

_CHANGE_SYSTEM = (
    "You compare two versions of a legal document on an M&A deal. In 1-3 sentences, "
    "say what substantively changed between them and why it matters to the deal "
    "(e.g. shifted terms, added/removed obligations). Ignore pure formatting. "
    "Output only the summary, no preamble."
)


def summarize_change(old_text: str, new_text: str) -> str | None:
    """Plain-language 'what changed and why it matters' for a new version.

    Returns None when the versions are identical or Claude is off. Sends both
    full versions (capped) so the model has the context around each edit — a
    bare span-diff loses the surrounding clause and produces useless summaries.
    """
    spans = redline(old_text or "", new_text or "")
    if not any(s["op"] != "equal" and s["text"].strip() for s in spans):
        return None

    cap = 8000
    user = (
        "PREVIOUS VERSION:\n" + (old_text or "")[:cap] + "\n\n"
        "NEW VERSION:\n" + (new_text or "")[:cap]
    )
    return complete(system=_CHANGE_SYSTEM, user=user, max_tokens=400)


_DOC_SYSTEM = (
    "You summarize a legal document on an M&A deal in 1-2 sentences: what kind of "
    "document it is and its key terms. Output only the summary, no preamble."
)


def summarize_document(text: str) -> str | None:
    """A short 'what this document is' summary, used for a first version."""
    if not (text or "").strip():
        return None
    return complete(system=_DOC_SYSTEM, user=text[:8000], max_tokens=300)

_THREAD_SYSTEM = (
    "You summarize email threads on an M&A deal for the attorneys working it. "
    "Write 2-4 sentences capturing what was discussed, decisions or proposals made, "
    "and any open items or asks. Be factual and concise. Do not add a preamble; "
    "output only the summary."
)


def summarize_email_thread(subject: str, messages: list[dict]) -> str:
    """messages: ordered list of {"from": str, "body": str, "received_at": str}."""
    if not messages:
        return ""

    transcript = "\n\n".join(
        f"From: {m.get('from', 'unknown')}\n{(m.get('body') or '').strip()}"
        for m in messages
    )
    user = f"Subject: {subject}\n\nThread ({len(messages)} message(s)):\n\n{transcript}"

    summary = complete(system=_THREAD_SYSTEM, user=user, max_tokens=512)
    if summary:
        return summary

    # Fallback when Claude isn't configured: a simple extractive recap.
    latest = (messages[-1].get("body") or "").strip().replace("\n", " ")
    snippet = latest[:280] + ("…" if len(latest) > 280 else "")
    return f"{len(messages)} message(s) on “{subject}”. Latest: {snippet}"
