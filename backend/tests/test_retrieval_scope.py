"""Retrieval must never cross deal boundaries — a correctness invariant."""

import uuid

from app.core.db import SessionLocal
from app.models.deal import Deal, DealType
from app.models.embedding import SourceType
from app.services.indexing import index_source
from app.services.retrieval import retrieve


def _deal(db, org_id) -> Deal:
    deal = Deal(
        org_id=org_id,
        name="D",
        type=DealType.buy_side_mna,
        project_email=f"{uuid.uuid4().hex}@deals.licorice.ai",
    )
    db.add(deal)
    db.flush()
    return deal


def test_retrieval_is_scoped_to_one_deal():
    db = SessionLocal()
    try:
        deal_a = _deal(db, "firm-test")
        deal_b = _deal(db, "firm-test")

        index_source(
            db,
            deal_id=deal_a.id,
            source_type=SourceType.touchpoint,
            source_id=uuid.uuid4(),
            text="The indemnification cap is fifteen percent of the purchase price.",
        )
        index_source(
            db,
            deal_id=deal_b.id,
            source_type=SourceType.touchpoint,
            source_id=uuid.uuid4(),
            text="The earnout is five million dollars over three years.",
        )
        db.commit()

        # Query deal A — results must come only from deal A, even though deal B
        # has indexed content in the same table.
        hits = retrieve(db, deal_a.id, "what is the indemnification cap", k=10)
        assert hits, "expected at least one hit for deal A"
        assert all(h.deal_id == deal_a.id for h in hits)
    finally:
        db.close()
