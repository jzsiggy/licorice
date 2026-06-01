"""Generate starter due-diligence checklists for a deal.

Claude tailors the list to the deal posture; a canonical M&A list is the
fallback when Claude is unavailable. The attorney prunes whatever is generated.
"""

import json
import logging

from app.llm.client import complete
from app.models.deal import DealType
from app.models.diligence import DDCategory

logger = logging.getLogger(__name__)

_VALID = {c.value for c in DDCategory}

# Canonical buy-side M&A diligence request list (also the no-Claude fallback).
_CANONICAL: list[dict] = [
    {"category": "corporate", "title": "Corporate organizational documents",
     "description": "Charter, bylaws, org chart, cap table, and minute books."},
    {"category": "corporate", "title": "Material contracts",
     "description": "Material customer, supplier, partnership, and JV agreements."},
    {"category": "financial", "title": "Financial statements",
     "description": "Audited and management financials for the last three years."},
    {"category": "financial", "title": "Indebtedness and financing",
     "description": "Loan agreements, credit facilities, guarantees, and liens."},
    {"category": "ip", "title": "Intellectual property schedule",
     "description": "Registered and unregistered IP, licenses in/out, and assignments."},
    {"category": "employment", "title": "Employment and benefits",
     "description": "Employee census, offer letters, benefit plans, key-person agreements."},
    {"category": "litigation", "title": "Litigation and disputes",
     "description": "Pending or threatened litigation, settlements, and demand letters."},
    {"category": "tax", "title": "Tax returns and matters",
     "description": "Federal and state returns for three years, audits, and liabilities."},
    {"category": "real_estate", "title": "Real property",
     "description": "Owned and leased property, leases, and title documents."},
]

_SYSTEM = (
    "You are an M&A attorney preparing a due-diligence request list. Produce a "
    "practical starter checklist of requests the deal team will send. Return ONLY "
    "a JSON array of objects with keys: category, title, description. category MUST "
    "be one of: corporate, financial, ip, employment, litigation, tax, real_estate. "
    "Keep titles short; descriptions one sentence. 10-16 items across categories."
)


def generate_dd_checklist(deal_type: DealType) -> list[dict]:
    posture = "buy-side (acquirer requesting from the target)" if deal_type == DealType.buy_side_mna else "sell-side (preparing the target's disclosure)"
    reply = complete(
        system=_SYSTEM,
        user=f"Generate the due-diligence checklist for a {posture} M&A transaction.",
        max_tokens=2000,
    )
    if reply:
        try:
            text = reply.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
            data = json.loads(text)
            items = [
                {
                    "category": it["category"],
                    "title": str(it["title"])[:500],
                    "description": str(it.get("description") or "")[:2000],
                }
                for it in data
                if isinstance(it, dict) and it.get("category") in _VALID and it.get("title")
            ]
            if items:
                return items
        except (json.JSONDecodeError, ValueError, KeyError, TypeError):
            logger.warning("Could not parse generated checklist; using canonical fallback")
    return _CANONICAL
