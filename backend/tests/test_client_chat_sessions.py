import uuid

from app.core.db import SessionLocal
from app.models.client_chat import ChatRole, ClientChatMessage, ClientChatSession, MessageStatus
from app.models.deal import Deal, DealType
from app.models.external import ExternalAccessGrant, ExternalRole


def test_multiple_titled_sessions_per_grant():
    db = SessionLocal()
    try:
        deal = Deal(
            org_id="firm-test",
            name="D",
            type=DealType.sell_side_mna,
            project_email=f"{uuid.uuid4().hex}@deals.licorice.ai",
        )
        db.add(deal)
        db.flush()
        grant = ExternalAccessGrant(
            deal_id=deal.id, role=ExternalRole.client, email=f"{uuid.uuid4().hex}@client.com"
        )
        db.add(grant)
        db.flush()

        s1 = ClientChatSession(deal_id=deal.id, grant_id=grant.id, title="Closing timeline")
        s2 = ClientChatSession(deal_id=deal.id, grant_id=grant.id, title="What is escrow?")
        db.add_all([s1, s2])
        db.flush()
        db.add(
            ClientChatMessage(
                session_id=s1.id, deal_id=deal.id, role=ChatRole.client,
                content="When do we close?", status=MessageStatus.sent,
            )
        )
        db.commit()

        from sqlalchemy import select

        sessions = db.scalars(
            select(ClientChatSession).where(ClientChatSession.grant_id == grant.id)
        ).all()
        assert {s.title for s in sessions} == {"Closing timeline", "What is escrow?"}
        # Messages stay scoped to their own session.
        assert len(s1.messages) == 1
        assert len(s2.messages) == 0
    finally:
        db.rollback()
        db.close()
