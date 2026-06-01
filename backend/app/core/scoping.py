"""Deal scoping helpers.

For the PoC, tenancy is plain ``org_id`` / ``deal_id`` filtering in application
code (no Postgres RLS). ``load_deal`` is the single chokepoint that guarantees a
deal belongs to the caller's organization, so the assistant, due-diligence, and
chatbot features only ever operate on one deal's data.
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.deal import Deal


def load_deal(db: Session, deal_id: uuid.UUID | str, org_id: uuid.UUID | str) -> Deal:
    deal = db.get(Deal, deal_id)
    if deal is None or str(deal.org_id) != str(org_id):
        # 404 (not 403) so we don't reveal that a deal exists in another org.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Deal not found")
    return deal
