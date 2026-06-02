"""Suggest the items (documents to collect) for a document request.

Claude proposes a checklist tailored to the project context and the request's name;
a small generic fallback is used when Claude is unavailable. The user edits whatever
is returned.
"""

import json
import logging

from app.llm.client import complete

logger = logging.getLogger(__name__)

# Generic fallback when Claude is off / context is empty.
_FALLBACK: list[dict] = [
    {"title": "Identification & authority", "description": "IDs, signatory authority, or entity formation documents."},
    {"title": "Core agreement(s)", "description": "The main contract(s) or instrument(s) relevant to this matter."},
    {"title": "Financial records", "description": "Statements, invoices, or schedules as applicable."},
    {"title": "Correspondence", "description": "Relevant prior correspondence or notices."},
    {"title": "Supporting exhibits", "description": "Any schedules, annexes, or supporting evidence."},
]

_SYSTEM = (
    "You help a lawyer assemble a checklist of documents to REQUEST from another party "
    "for a project. Given the project's context and the name/purpose of this request, "
    "list the specific documents to ask for. It can be any practice area or a research "
    "matter — tailor it. Return ONLY a JSON array of objects with keys: title (short), "
    "description (one sentence). 5-12 items."
)


def suggest_request_items(context: str | None, request_name: str | None) -> list[dict]:
    prompt_bits = []
    if context and context.strip():
        prompt_bits.append(f"Project context: {context.strip()}")
    if request_name and request_name.strip():
        prompt_bits.append(f"Request: {request_name.strip()}")
    if not prompt_bits:
        return _FALLBACK

    reply = complete(system=_SYSTEM, user="\n".join(prompt_bits), max_tokens=1500)
    if reply:
        try:
            text = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
            data = json.loads(text)
            items = [
                {"title": str(it["title"])[:500], "description": str(it.get("description") or "")[:2000]}
                for it in data
                if isinstance(it, dict) and it.get("title")
            ]
            if items:
                return items
        except (json.JSONDecodeError, ValueError, KeyError, TypeError):
            logger.warning("Could not parse suggested request items; using fallback")
    return _FALLBACK
