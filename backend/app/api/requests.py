"""Document requests — named checklists of documents to collect, each with its own
data-room link(s). Replaces the M&A-specific due-diligence feature."""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId
from app.models.document import Document, DocumentVersion
from app.models.external import ExternalAccessGrant, ExternalRole
from app.models.folder import DocumentFolder
from app.models.requests import DocumentRequest, RequestItem
from app.schemas.dataroom import GrantIn, GrantOut
from app.schemas.requests import (
    DocumentRequestIn,
    DocumentRequestOut,
    RequestDoc,
    RequestItemIn,
    RequestItemOut,
    RequestRenameIn,
    SuggestIn,
    SuggestOut,
)
from app.services.checklists import suggest_request_items

router = APIRouter(prefix="/deals/{deal_id}/requests", tags=["requests"])


def _item_docs(db: Session, item: RequestItem) -> list[RequestDoc]:
    """Latest uploaded version per document linked to this item, with its description."""
    latest: dict[uuid.UUID, DocumentVersion] = {}
    for ver in item.documents:
        cur = latest.get(ver.document_id)
        if cur is None or ver.version_no > cur.version_no:
            latest[ver.document_id] = ver
    docs = []
    for ver in latest.values():
        doc = db.get(Document, ver.document_id)
        count = db.scalar(
            select(func.count()).select_from(DocumentVersion).where(
                DocumentVersion.document_id == ver.document_id
            )
        )
        docs.append(
            RequestDoc(
                document_id=ver.document_id, version_id=ver.id, version_no=ver.version_no,
                version_count=int(count or 0), title=doc.title if doc else ver.filename,
                filename=ver.filename, content_type=ver.content_type,
                description=ver.change_summary, created_at=ver.created_at,
            )
        )
    return docs


def _item_out(db: Session, item: RequestItem) -> RequestItemOut:
    return RequestItemOut(
        id=item.id, title=item.title, description=item.description, documents=_item_docs(db, item)
    )


def _request_out(db: Session, req: DocumentRequest) -> DocumentRequestOut:
    return DocumentRequestOut(
        id=req.id, deal_id=req.deal_id, name=req.name, folder_id=req.folder_id,
        items=[_item_out(db, i) for i in req.items], created_at=req.created_at,
    )


def _load_request(db: Session, deal_id: uuid.UUID, request_id: uuid.UUID) -> DocumentRequest:
    req = db.get(DocumentRequest, request_id)
    if req is None or req.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


@router.get("", response_model=list[DocumentRequestOut])
def list_requests(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    reqs = db.scalars(
        select(DocumentRequest).where(DocumentRequest.deal_id == deal_id).order_by(DocumentRequest.created_at)
    ).all()
    return [_request_out(db, r) for r in reqs]


@router.post("", response_model=DocumentRequestOut, status_code=status.HTTP_201_CREATED)
def create_request(deal_id: uuid.UUID, payload: DocumentRequestIn, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    # Auto-create the matching folder in the Documents tab.
    folder = DocumentFolder(deal_id=deal_id, name=payload.name.strip() or "Request")
    db.add(folder)
    db.flush()
    req = DocumentRequest(deal_id=deal_id, name=payload.name.strip() or "Request", folder_id=folder.id)
    db.add(req)
    db.flush()
    for it in payload.items:
        if it.title.strip():
            db.add(RequestItem(request_id=req.id, title=it.title.strip(), description=it.description))
    db.commit()
    db.refresh(req)
    return _request_out(db, req)


@router.post("/suggest", response_model=SuggestOut)
def suggest(deal_id: uuid.UUID, payload: SuggestIn, db: DbSession, org_id: CurrentOrgId):
    deal = load_deal(db, deal_id, org_id)
    items = suggest_request_items(deal.context, payload.name)
    return SuggestOut(items=[RequestItemIn(**i) for i in items])


@router.patch("/{request_id}", response_model=DocumentRequestOut)
def rename_request(
    deal_id: uuid.UUID, request_id: uuid.UUID, payload: RequestRenameIn, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    req = _load_request(db, deal_id, request_id)
    name = payload.name.strip()
    if name:
        req.name = name
    db.commit()
    db.refresh(req)
    return _request_out(db, req)


@router.delete("/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_request(deal_id: uuid.UUID, request_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Delete a request + its items. The folder and any uploaded documents remain."""
    load_deal(db, deal_id, org_id)
    req = _load_request(db, deal_id, request_id)
    db.delete(req)
    db.commit()


@router.post("/{request_id}/items", response_model=RequestItemOut, status_code=status.HTTP_201_CREATED)
def add_item(
    deal_id: uuid.UUID, request_id: uuid.UUID, payload: RequestItemIn, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    _load_request(db, deal_id, request_id)
    item = RequestItem(request_id=request_id, title=payload.title.strip(), description=payload.description)
    db.add(item)
    db.commit()
    db.refresh(item)
    return _item_out(db, item)


@router.delete("/{request_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    deal_id: uuid.UUID, request_id: uuid.UUID, item_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    _load_request(db, deal_id, request_id)
    item = db.get(RequestItem, item_id)
    if item is None or item.request_id != request_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    db.delete(item)
    db.commit()


# --- Per-request data-room links ---


def _grant_out(grant: ExternalAccessGrant) -> GrantOut:
    return GrantOut(
        id=grant.id, email=grant.email, name=grant.name, token=grant.token,
        portal_url=f"{settings.frontend_origin}/portal", expires_at=grant.expires_at,
        revoked=grant.revoked, created_at=grant.created_at,
    )


@router.get("/{request_id}/grants", response_model=list[GrantOut])
def list_grants(deal_id: uuid.UUID, request_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    _load_request(db, deal_id, request_id)
    grants = db.scalars(
        select(ExternalAccessGrant)
        .where(ExternalAccessGrant.request_id == request_id)
        .order_by(ExternalAccessGrant.created_at.desc())
    ).all()
    return [_grant_out(g) for g in grants]


@router.post("/{request_id}/grants", response_model=GrantOut, status_code=status.HTTP_201_CREATED)
def create_grant(
    deal_id: uuid.UUID, request_id: uuid.UUID, payload: GrantIn, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    _load_request(db, deal_id, request_id)
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=payload.expires_days) if payload.expires_days else None
    )
    grant = ExternalAccessGrant(
        deal_id=deal_id, request_id=request_id, role=ExternalRole.data_room_uploader,
        email=str(payload.email), name=payload.name, expires_at=expires_at,
    )
    db.add(grant)
    db.commit()
    db.refresh(grant)
    return _grant_out(grant)


@router.post("/{request_id}/grants/{grant_id}/revoke", response_model=GrantOut)
def revoke_grant(
    deal_id: uuid.UUID, request_id: uuid.UUID, grant_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    grant = db.get(ExternalAccessGrant, grant_id)
    if grant is None or grant.request_id != request_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Grant not found")
    grant.revoked = True
    db.commit()
    db.refresh(grant)
    return _grant_out(grant)
