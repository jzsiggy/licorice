import random
import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId, CurrentUser
from app.models.deal import Contact, Deal, Party
from app.schemas.deal import (
    ContactIn,
    ContactOut,
    DealIn,
    DealOut,
    DealUpdate,
    PartyIn,
    PartyOut,
    PartyUpdate,
)

router = APIRouter(prefix="/deals", tags=["deals"])

# Persona names assigned to each project's AI assistant on creation.
_ASSISTANT_NAMES = [
    "Ava", "Theo", "Mara", "Cleo", "Ravi", "Nora", "Silas", "Iris", "Felix", "Juno",
    "Otis", "Vera", "Hugo", "Lena", "Ezra", "Mabel", "Cyrus", "Wren", "Dahlia", "Bruno",
    "Etta", "Soren", "Liv", "Caspian", "Greta", "Milo", "Sage", "Rumi", "Odette", "Niko",
]


def _project_email(assistant_name: str) -> str:
    """Inbound address: the assistant's name + a short random suffix."""
    slug = "".join(c for c in assistant_name.lower() if c.isalnum())[:24] or "assistant"
    return f"{slug}-{uuid.uuid4().hex[:4]}@{settings.inbound_email_domain}"


@router.post("", response_model=DealOut, status_code=status.HTTP_201_CREATED)
def create_deal(payload: DealIn, db: DbSession, org_id: CurrentOrgId):
    assistant_name = random.choice(_ASSISTANT_NAMES)
    deal = Deal(
        org_id=org_id,
        name=payload.name,
        context=payload.context,
        assistant_name=assistant_name,
        project_email=_project_email(assistant_name),
    )
    db.add(deal)
    db.commit()
    db.refresh(deal)
    return deal


@router.get("", response_model=list[DealOut])
def list_deals(db: DbSession, org_id: CurrentOrgId):
    return db.scalars(
        select(Deal).where(Deal.org_id == org_id).order_by(Deal.created_at.desc())
    ).all()


@router.get("/{deal_id}", response_model=DealOut)
def get_deal(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    return load_deal(db, deal_id, org_id)


@router.patch("/{deal_id}", response_model=DealOut)
def update_deal(deal_id: uuid.UUID, payload: DealUpdate, db: DbSession, org_id: CurrentOrgId):
    deal = load_deal(db, deal_id, org_id)
    fields = payload.model_dump(exclude_unset=True)
    if "review_gate_threshold" in fields and fields["review_gate_threshold"] is not None:
        fields["review_gate_threshold"] = max(0, min(100, fields["review_gate_threshold"]))
    for field, value in fields.items():
        setattr(deal, field, value)
    db.commit()
    db.refresh(deal)
    return deal


# --- Parties ---


@router.get("/{deal_id}/parties", response_model=list[PartyOut])
def list_parties(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    return db.scalars(
        select(Party).where(Party.deal_id == deal_id).options(selectinload(Party.contacts))
    ).all()


@router.post("/{deal_id}/parties", response_model=PartyOut, status_code=status.HTTP_201_CREATED)
def create_party(deal_id: uuid.UUID, payload: PartyIn, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    party = Party(deal_id=deal_id, name=payload.name, role=payload.role)
    db.add(party)
    db.commit()
    db.refresh(party)
    return party


@router.patch("/{deal_id}/parties/{party_id}", response_model=PartyOut)
def update_party(
    deal_id: uuid.UUID,
    party_id: uuid.UUID,
    payload: PartyUpdate,
    db: DbSession,
    org_id: CurrentOrgId,
):
    """Label / relabel a party (e.g. one auto-created from a captured email)."""
    load_deal(db, deal_id, org_id)
    party = db.get(Party, party_id)
    if party is None or party.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Party not found")
    if payload.name is not None:
        party.name = payload.name
    if payload.role is not None:
        party.role = payload.role
    db.commit()
    db.refresh(party)
    return db.scalars(
        select(Party).where(Party.id == party_id).options(selectinload(Party.contacts))
    ).first()


@router.post(
    "/{deal_id}/parties/{party_id}/contacts",
    response_model=ContactOut,
    status_code=status.HTTP_201_CREATED,
)
def add_contact(
    deal_id: uuid.UUID,
    party_id: uuid.UUID,
    payload: ContactIn,
    db: DbSession,
    org_id: CurrentOrgId,
):
    load_deal(db, deal_id, org_id)
    party = db.get(Party, party_id)
    if party is None or party.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Party not found")
    contact = Contact(
        deal_id=deal_id,
        party_id=party_id,
        name=payload.name,
        email=str(payload.email),
        title=payload.title,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact
