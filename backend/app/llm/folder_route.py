"""Decide which folder an emailed document belongs in.

Given the document's text and the deal's existing folder names, Claude either
picks an existing folder or proposes a concise new one. Falls back to a generic
"Correspondence" folder when Claude is off or unsure.
"""

import json
import logging

from app.llm.client import complete

logger = logging.getLogger(__name__)

DEFAULT_FOLDER = "Correspondence"

_SYSTEM = (
    "You file documents on an M&A deal into folders for the attorneys. Given a "
    "document excerpt and the list of existing folder names, decide where it goes. "
    "Strongly prefer an existing folder when one fits. Only propose a new folder "
    "when the document clearly belongs to a distinct, recurring category (e.g. "
    "\"Purchase Agreement\", \"Disclosure Schedules\", \"Financing\", \"NDAs\"). "
    "New folder names are short Title Case noun phrases. Reply with ONLY a JSON "
    'object: {"folder": <name>, "is_new": <true|false>}.'
)


def route_to_folder(text: str, filename: str, existing: list[str]) -> str:
    """Return the folder name to file this document under (existing or new)."""
    listing = "\n".join(f"- {n}" for n in existing) or "(none yet)"
    user = (
        f"FILENAME: {filename}\n\nEXISTING FOLDERS:\n{listing}\n\n"
        f"DOCUMENT EXCERPT:\n{(text or '')[:4000]}"
    )
    reply = complete(system=_SYSTEM, user=user, max_tokens=120)
    if not reply:
        return DEFAULT_FOLDER
    try:
        cleaned = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        data = json.loads(cleaned)
        name = str(data.get("folder") or "").strip()
        return name or DEFAULT_FOLDER
    except (json.JSONDecodeError, ValueError):
        logger.warning("Could not parse folder routing: %r", reply[:200])
        return DEFAULT_FOLDER
