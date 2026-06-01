import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId
from app.models.document import Document, DocumentVersion
from app.models.email import Email, EmailThread
from app.models.embedding import SourceType
from app.models.touchpoint import Touchpoint, TouchpointType
from app.services.indexing import index_source
from app.schemas.timeline import (
    AttachmentRef,
    EmailMessageOut,
    ManualTouchpointIn,
    PartyRef,
    ThreadDetailOut,
    TouchpointOut,
)

router = APIRouter(prefix="/deals/{deal_id}", tags=["timeline"])


@router.get("/touchpoints", response_model=list[TouchpointOut])
def list_touchpoints(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Unified, reverse-chronological activity timeline for the deal."""
    load_deal(db, deal_id, org_id)
    touchpoints = db.scalars(
        select(Touchpoint)
        .where(Touchpoint.deal_id == deal_id)
        .order_by(Touchpoint.occurred_at.desc())
    ).all()

    # Map email touchpoints back to their thread so the UI can open it.
    threads = db.scalars(
        select(EmailThread).where(EmailThread.deal_id == deal_id)
    ).all()
    thread_by_tp = {t.touchpoint_id: t.id for t in threads if t.touchpoint_id}

    return [
        TouchpointOut(
            id=tp.id,
            type=tp.type,
            title=tp.title,
            body=tp.body,
            occurred_at=tp.occurred_at,
            thread_id=thread_by_tp.get(tp.id),
        )
        for tp in touchpoints
    ]


@router.post("/touchpoints", response_model=TouchpointOut, status_code=status.HTTP_201_CREATED)
def create_touchpoint(
    deal_id: uuid.UUID, payload: ManualTouchpointIn, db: DbSession, org_id: CurrentOrgId
):
    """Manually log a meeting, call, or note (email arrives via the webhook)."""
    load_deal(db, deal_id, org_id)
    if payload.type == TouchpointType.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Email touchpoints are captured automatically")
    tp = Touchpoint(
        deal_id=deal_id,
        type=payload.type,
        title=payload.title,
        body=payload.body,
        occurred_at=payload.occurred_at or datetime.now(timezone.utc),
    )
    db.add(tp)
    db.flush()
    index_source(
        db,
        deal_id=deal_id,
        source_type=SourceType.touchpoint,
        source_id=tp.id,
        text=f"{tp.title}\n\n{tp.body or ''}",
    )
    db.commit()
    db.refresh(tp)
    return TouchpointOut(
        id=tp.id, type=tp.type, title=tp.title, body=tp.body, occurred_at=tp.occurred_at
    )


@router.get("/threads/{thread_id}", response_model=ThreadDetailOut)
def get_thread(
    deal_id: uuid.UUID, thread_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    thread = db.get(EmailThread, thread_id)
    if thread is None or thread.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Thread not found")

    messages = db.scalars(
        select(Email).where(Email.thread_id == thread_id).order_by(Email.received_at)
    ).all()

    # Aggregate the distinct parties matched across the thread's messages.
    parties = {}
    for m in messages:
        for p in m.parties:
            parties[p.id] = p

    # Documents captured from each message's attachments.
    versions = db.scalars(
        select(DocumentVersion).where(
            DocumentVersion.email_id.in_([m.id for m in messages] or [None])
        )
    ).all()
    titles = {
        d.id: d.title
        for d in db.scalars(
            select(Document).where(Document.id.in_([v.document_id for v in versions] or [None]))
        ).all()
    }
    attachments_by_email: dict = {}
    for v in versions:
        attachments_by_email.setdefault(v.email_id, []).append(
            AttachmentRef(
                document_id=v.document_id,
                version_id=v.id,
                version_no=v.version_no,
                title=titles.get(v.document_id, v.filename),
                filename=v.filename,
                is_new_version=v.version_no > 1,
            )
        )

    return ThreadDetailOut(
        id=thread.id,
        subject=thread.subject,
        summary=thread.summary,
        last_message_at=thread.last_message_at,
        parties=[PartyRef.model_validate(p) for p in parties.values()],
        messages=[
            EmailMessageOut(
                id=m.id,
                from_email=m.from_email,
                from_name=m.from_name,
                subject=m.subject,
                body_text=m.body_text,
                received_at=m.received_at,
                recipients=m.recipients,
                attachments=attachments_by_email.get(m.id, []),
            )
            for m in messages
        ],
    )
