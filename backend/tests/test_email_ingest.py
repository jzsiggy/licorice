import uuid

from app.core.db import SessionLocal
from app.models.deal import Contact, Deal, DealType, Party
from app.services.email_ingest import ingest_email, normalize_subject


def test_normalize_subject_strips_prefixes():
    assert normalize_subject("Re: Indemnity cap") == "indemnity cap"
    assert normalize_subject("RE: Fwd:  Indemnity   cap") == "indemnity cap"
    assert normalize_subject("FW: Re: Hello") == "hello"
    assert normalize_subject(None) == "(no subject)"


def _seed_deal(db) -> tuple[Deal, Party]:
    deal = Deal(
        org_id="firm-test",
        name="D",
        type=DealType.sell_side_mna,
        project_email=f"{uuid.uuid4().hex}@deals.licorice.ai",
    )
    db.add(deal)
    db.flush()
    party = Party(deal_id=deal.id, name="Target Co", role="seller")
    db.add(party)
    db.flush()
    db.add(Contact(deal_id=deal.id, party_id=party.id, name="Jane", email="jane@target.com"))
    db.commit()
    return deal, party


def test_threading_party_match_and_idempotency():
    db = SessionLocal()
    try:
        deal, party = _seed_deal(db)

        def mk(**kw) -> dict:
            # `to` is the deal inbox so it's never turned into a party.
            base = {
                "from_": {"email": "jane@target.com", "name": "Jane"},
                "to": [{"email": deal.project_email, "name": None}],
                "cc": [],
                "subject": "Indemnity cap",
                "text": "body",
                "attachments": [],
            }
            base.update(kw)
            return base

        # First message: matched to the existing party via the sender's contact.
        e1 = ingest_email(db, deal, mk(message_id="<a@x>", subject="Indemnity cap"))
        assert [p.id for p in e1.parties] == [party.id]

        # Reply via In-Reply-To: same thread.
        e2 = ingest_email(
            db, deal, mk(message_id="<b@x>", subject="Re: Indemnity cap", in_reply_to="<a@x>")
        )
        assert e2.thread_id == e1.thread_id

        # Same normalized subject, no reply header: still groups into the thread.
        e3 = ingest_email(db, deal, mk(message_id="<c@x>", subject="RE: Indemnity cap"))
        assert e3.thread_id == e1.thread_id

        # Different subject: new thread.
        e4 = ingest_email(db, deal, mk(message_id="<d@x>", subject="Data room"))
        assert e4.thread_id != e1.thread_id

        # Idempotency: re-ingesting the same message_id returns the existing row.
        again = ingest_email(db, deal, mk(message_id="<a@x>", subject="Indemnity cap"))
        assert again.id == e1.id

        # Unknown sender becomes a NEW party (auto-added) — distinct from Target Co.
        e5 = ingest_email(
            db, deal, mk(message_id="<e@x>", subject="Unrelated", from_={"email": "stranger@nowhere.com"})
        )
        assert len(e5.parties) == 1
        new_party = e5.parties[0]
        assert new_party.id != party.id
        assert any(c.email == "stranger@nowhere.com" for c in new_party.contacts)
    finally:
        db.close()
