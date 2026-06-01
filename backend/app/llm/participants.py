"""Infer who the people on a deal email are, so they can be labeled as parties.

Best-effort: uses the email body (signatures), display names, and domains. When
Claude is unavailable or unsure, the caller falls back to the display name / raw
address and leaves the role blank for the attorney to fill in.
"""

import json
import logging

from app.llm.client import complete

logger = logging.getLogger(__name__)

_SYSTEM = (
    "You identify the people involved in an M&A deal email so an attorney can "
    "label them. You are given the email text and a list of participant email "
    "addresses. For each address, infer the person's (or organization's) name and "
    "their role on the deal. Roles are short, e.g. \"Buyer\", \"Seller\", "
    "\"Seller's counsel\", \"Buyer's counsel\", \"Financial advisor\", \"Lender\". "
    "Use signatures, display names, domains, and content. If you cannot tell a "
    "field, use null — do not guess. Reply with ONLY a JSON object mapping each "
    'email (lowercased) to {"name": <string|null>, "role": <string|null>}.'
)


def infer_participants(body: str, participants: list[dict]) -> dict[str, dict]:
    """participants: [{"email","name"}]. Returns {email_lower: {"name","role"}}."""
    if not participants:
        return {}

    listing = "\n".join(
        f"- {p['email']}" + (f" (display name: {p['name']})" if p.get("name") else "")
        for p in participants
    )
    user = f"EMAIL:\n{(body or '')[:6000]}\n\nPARTICIPANT ADDRESSES:\n{listing}"
    reply = complete(system=_SYSTEM, user=user, max_tokens=600)
    if not reply:
        return {}
    try:
        text = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        data = json.loads(text)
        # Normalize keys to lowercase emails.
        return {str(k).lower(): v for k, v in data.items() if isinstance(v, dict)}
    except (json.JSONDecodeError, ValueError):
        logger.warning("Could not parse participant inference: %r", reply[:200])
        return {}
