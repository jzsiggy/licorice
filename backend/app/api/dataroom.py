import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.core.config import settings
from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId
from app.models.external import ExternalAccessGrant, ExternalRole
from app.schemas.dataroom import GrantIn, GrantOut

# Attorney side: invite the other side to the data room. Guests then sign in at
# /portal with that email — there's no per-link token credential (see api/portal.py).
router = APIRouter(prefix="/deals/{deal_id}/data-room", tags=["data-room"])


def _grant_out(grant: ExternalAccessGrant) -> GrantOut:
    return GrantOut(
        id=grant.id,
        email=grant.email,
        name=grant.name,
        token=grant.token,
        portal_url=f"{settings.frontend_origin}/portal",
        expires_at=grant.expires_at,
        revoked=grant.revoked,
        created_at=grant.created_at,
    )


@router.post("/grants", response_model=GrantOut, status_code=status.HTTP_201_CREATED)
def create_grant(deal_id: uuid.UUID, payload: GrantIn, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=payload.expires_days)
        if payload.expires_days
        else None
    )
    grant = ExternalAccessGrant(
        deal_id=deal_id,
        role=ExternalRole.data_room_uploader,
        email=str(payload.email),
        name=payload.name,
        expires_at=expires_at,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return _grant_out(grant)


@router.get("/grants", response_model=list[GrantOut])
def list_grants(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    grants = db.scalars(
        select(ExternalAccessGrant)
        .where(
            ExternalAccessGrant.deal_id == deal_id,
            ExternalAccessGrant.role == ExternalRole.data_room_uploader,
        )
        .order_by(ExternalAccessGrant.created_at.desc())
    ).all()
    return [_grant_out(g) for g in grants]


@router.post("/grants/{grant_id}/revoke", response_model=GrantOut)
def revoke_grant(deal_id: uuid.UUID, grant_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    grant = db.get(ExternalAccessGrant, grant_id)
    if grant is None or grant.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Grant not found")
    grant.revoked = True
    db.commit()
    db.refresh(grant)
    return _grant_out(grant)
