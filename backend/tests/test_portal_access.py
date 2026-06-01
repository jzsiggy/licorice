"""Portal access is resolved by the signed-in email, not a link token."""

import uuid

from app.core.db import SessionLocal
from app.core.portal import find_grant, grants_for_email
from app.models.deal import Deal, DealType
from app.models.external import ExternalAccessGrant, ExternalRole


def _deal(db) -> Deal:
    deal = Deal(
        org_id="firm-test", name="D", type=DealType.buy_side_mna,
        project_email=f"{uuid.uuid4().hex}@x.com",
    )
    db.add(deal)
    db.flush()
    return deal


def test_access_resolved_by_email():
    db = SessionLocal()
    try:
        # Unique per run (the test DB persists; emails accumulate otherwise).
        email = f"guest-{uuid.uuid4().hex}@other.com"
        deal_a = _deal(db)
        deal_b = _deal(db)
        # Uploader on deal A, client on deal B — both for the same person.
        # Mixed-case on one to exercise case-insensitive matching.
        db.add(ExternalAccessGrant(deal_id=deal_a.id, role=ExternalRole.data_room_uploader,
                                   email=email.upper()))
        db.add(ExternalAccessGrant(deal_id=deal_b.id, role=ExternalRole.client,
                                   email=email))
        # A revoked grant must not grant access.
        db.add(ExternalAccessGrant(deal_id=deal_a.id, role=ExternalRole.client,
                                   email=email, revoked=True))
        db.commit()
        # The access list shows the two active grants (case-insensitive match).
        active = grants_for_email(db, email)
        pairs = {(g.deal_id, g.role) for g in active}
        assert (deal_a.id, ExternalRole.data_room_uploader) in pairs
        assert (deal_b.id, ExternalRole.client) in pairs
        assert len(active) == 2  # revoked excluded

        # Per-(deal, role) resolution.
        assert find_grant(db, email, deal_a.id, ExternalRole.data_room_uploader) is not None
        assert find_grant(db, email, deal_b.id, ExternalRole.client) is not None
        # No grant for a role/deal you weren't invited to.
        assert find_grant(db, email, deal_a.id, ExternalRole.client) is None
        assert find_grant(db, "stranger@nowhere.com", deal_a.id, ExternalRole.data_room_uploader) is None
    finally:
        db.close()
