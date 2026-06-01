import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId
from app.models.client_chat import ChatRole, ClientChatMessage, MessageStatus
from app.models.external import ExternalAccessGrant, ExternalRole
from app.schemas.client_chat import ApproveIn, PendingAnswer
from app.schemas.dataroom import GrantIn, GrantOut

# Attorney side: invite clients + the review gate. Clients sign in at /portal with
# the invited email; the chat itself lives in api/portal.py.
router = APIRouter(prefix="/deals/{deal_id}/client", tags=["client-chat"])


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
        role=ExternalRole.client,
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
            ExternalAccessGrant.role == ExternalRole.client,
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


def _preceding_question(db: Session, msg: ClientChatMessage) -> str:
    q = db.scalars(
        select(ClientChatMessage)
        .where(
            ClientChatMessage.session_id == msg.session_id,
            ClientChatMessage.role == ChatRole.client,
            ClientChatMessage.created_at <= msg.created_at,
        )
        .order_by(ClientChatMessage.created_at.desc())
        .limit(1)
    ).first()
    return q.content if q else ""


@router.get("/pending", response_model=list[PendingAnswer])
def list_pending(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Drafted client answers held for attorney approval."""
    load_deal(db, deal_id, org_id)
    msgs = db.scalars(
        select(ClientChatMessage)
        .where(
            ClientChatMessage.deal_id == deal_id,
            ClientChatMessage.role == ChatRole.assistant,
            ClientChatMessage.status == MessageStatus.pending_review,
        )
        .order_by(ClientChatMessage.created_at.desc())
    ).all()
    return [
        PendingAnswer(
            id=m.id, session_id=m.session_id, question=_preceding_question(db, m),
            content=m.content, sensitivity_score=m.sensitivity_score, created_at=m.created_at,
        )
        for m in msgs
    ]


@router.post("/messages/{message_id}/approve", response_model=PendingAnswer)
def approve_message(
    deal_id: uuid.UUID, message_id: uuid.UUID, payload: ApproveIn, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    msg = db.get(ClientChatMessage, message_id)
    if msg is None or msg.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Message not found")
    if payload.content is not None:
        msg.content = payload.content
    msg.status = MessageStatus.approved
    db.commit()
    db.refresh(msg)
    return PendingAnswer(
        id=msg.id, session_id=msg.session_id, question=_preceding_question(db, msg),
        content=msg.content, sensitivity_score=msg.sensitivity_score, created_at=msg.created_at,
    )
