"""The external-guest portal — one entry point at /portal, access by email.

A signed-in guest sees every deal they've been granted access to and acts within
the role they were granted (upload to a data room, chat as a client). No internal
firm data crosses these endpoints.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select

from app.core.db import DbSession
from app.core.portal import PortalEmail, grants_for_email, resolve_grant
from app.models.client_chat import (
    ChatRole,
    ClientChatMessage,
    ClientChatSession,
    MessageStatus,
)
from app.models.deal import Deal
from app.models.diligence import DDItem, DDStatus
from app.models.document import Document, DocumentVersion, VersionOrigin
from app.models.external import ExternalRole
from app.schemas.client_chat import (
    ChatRenameIn,
    ChatSendIn,
    ChatSession,
    ChatSessionIn,
    ClientMessage,
)
from app.schemas.dataroom import PortalRequest, PortalUpload, PortalView, RequestUpdateIn
from app.schemas.document import RedlineOut, VersionOut
from app.schemas.portal import PortalAccess, PortalAccessItem
from app.services.dd_review import review_upload
from app.services.doc_view import compute_redline, is_diligence_document, version_dtos
from app.services.extract import is_supported
from app.services.retrieval import client_answer
from app.services.storage import get_object_bytes
from app.services.versioning import store_and_create

router = APIRouter(prefix="/portal", tags=["portal"])


@router.get("/access", response_model=PortalAccess)
def my_access(db: DbSession, email: PortalEmail):
    """Everything this signed-in email can reach, across deals."""
    items = []
    for g in grants_for_email(db, email):
        deal = db.get(Deal, g.deal_id)
        if deal:
            items.append(
                PortalAccessItem(deal_id=deal.id, deal_name=deal.name, role=g.role.value)
            )
    return PortalAccess(email=email, items=items)


# --- Data room (uploader role) ---


def _item_for_document(db, document_id: uuid.UUID, deal_id: uuid.UUID) -> DDItem | None:
    return db.scalars(
        select(DDItem)
        .join(DDItem.documents)
        .where(DDItem.deal_id == deal_id, DocumentVersion.document_id == document_id)
    ).first()


@router.get("/deals/{deal_id}/data-room", response_model=PortalView)
def data_room(deal_id: uuid.UUID, db: DbSession, email: PortalEmail):
    grant = resolve_grant(db, email, deal_id, ExternalRole.data_room_uploader)
    deal = db.get(Deal, deal_id)
    requests = db.scalars(
        select(DDItem).where(DDItem.deal_id == deal_id).order_by(DDItem.category)
    ).all()
    # The documents this uploader has contributed (grouped from their versions).
    versions = db.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.grant_id == grant.id)
        .order_by(DocumentVersion.created_at.desc())
    ).all()
    seen: set[uuid.UUID] = set()
    uploads = []
    for v in versions:
        if v.document_id in seen:  # versions are newest-first → first hit is latest
            continue
        seen.add(v.document_id)
        item = _item_for_document(db, v.document_id, deal_id)
        count = db.scalar(
            select(func.count())
            .select_from(DocumentVersion)
            .where(DocumentVersion.document_id == v.document_id)
        )
        uploads.append(
            PortalUpload(
                document_id=v.document_id, version_id=v.id, version_no=v.version_no,
                version_count=int(count or 0), filename=v.filename, content_type=v.content_type,
                dd_item_id=item.id if item else None, created_at=v.created_at,
            )
        )
    return PortalView(
        deal_name=deal.name,
        uploader_email=email,
        requests=[
            PortalRequest(
                id=i.id, category=i.category, title=i.title,
                description=i.description, status=i.status,
                uploader_note=i.uploader_note, not_applicable=i.not_applicable,
            )
            for i in requests
        ],
        uploads=uploads,
    )


def _request_out(item: DDItem) -> PortalRequest:
    return PortalRequest(
        id=item.id, category=item.category, title=item.title, description=item.description,
        status=item.status, uploader_note=item.uploader_note, not_applicable=item.not_applicable,
    )


@router.patch("/deals/{deal_id}/requests/{item_id}", response_model=PortalRequest)
def update_request(
    deal_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: RequestUpdateIn,
    db: DbSession,
    email: PortalEmail,
):
    """The uploader annotates a request: set a note and/or mark it not applicable."""
    resolve_grant(db, email, deal_id, ExternalRole.data_room_uploader)
    item = db.get(DDItem, item_id)
    if item is None or item.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    data = payload.model_dump(exclude_unset=True)
    if "note" in data:
        item.uploader_note = (data["note"] or "").strip() or None
    if "not_applicable" in data:
        item.not_applicable = bool(data["not_applicable"])
    db.commit()
    db.refresh(item)
    return _request_out(item)


@router.post("/deals/{deal_id}/uploads", response_model=PortalUpload, status_code=status.HTTP_201_CREATED)
async def data_room_upload(
    deal_id: uuid.UUID,
    db: DbSession,
    email: PortalEmail,
    dd_item_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    document_id: Annotated[uuid.UUID | None, Form()] = None,
):
    """Upload a responsive document. With ``document_id`` the upload is a new version
    of that specific document (the uploader clicked it); otherwise it's a new document
    (content-matched to an existing one only when it's clearly a revision)."""
    grant = resolve_grant(db, email, deal_id, ExternalRole.data_room_uploader)
    if not is_supported(file.filename, file.content_type):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Unsupported file type. Allowed: text, CSV, PDF, Word (.docx), Excel (.xlsx).",
        )
    item = db.get(DDItem, dd_item_id)
    if item is None or item.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")

    target = None
    if document_id is not None:
        target = db.get(Document, document_id)
        if target is None or target.deal_id != deal_id or not is_diligence_document(db, document_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    deal = db.get(Deal, deal_id)
    data = await file.read()
    version = store_and_create(
        db,
        deal_id=deal_id,
        data=data,
        filename=file.filename or "upload",
        content_type=file.content_type,
        origin=VersionOrigin.uploaded,
        source="data room",
        grant_id=grant.id,
        document=target,
        match_content=target is None,
    )
    if version not in item.documents:
        item.documents.append(version)
    if item.status == DDStatus.open:
        item.status = DDStatus.in_review
    review_upload(db, deal, item, version)
    db.commit()
    db.refresh(version)
    count = db.scalar(
        select(func.count())
        .select_from(DocumentVersion)
        .where(DocumentVersion.document_id == version.document_id)
    )
    return PortalUpload(
        document_id=version.document_id, version_id=version.id, version_no=version.version_no,
        version_count=int(count or 0), filename=version.filename, content_type=version.content_type,
        dd_item_id=item.id, created_at=version.created_at,
    )


# --- Data room document preview (versions, file bytes, redline) ---


def _portal_diligence_doc(db, email, deal_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    """Authorize the uploader and ensure the document is a previewable data-room doc."""
    resolve_grant(db, email, deal_id, ExternalRole.data_room_uploader)
    doc = db.get(Document, document_id)
    if doc is None or doc.deal_id != deal_id or not is_diligence_document(db, document_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return doc


@router.get("/deals/{deal_id}/documents/{document_id}/versions", response_model=list[VersionOut])
def portal_versions(
    deal_id: uuid.UUID, document_id: uuid.UUID, db: DbSession, email: PortalEmail
):
    _portal_diligence_doc(db, email, deal_id, document_id)
    return version_dtos(db, document_id, deal_id)


@router.get("/deals/{deal_id}/documents/{document_id}/redline", response_model=RedlineOut)
def portal_redline(
    deal_id: uuid.UUID,
    document_id: uuid.UUID,
    to_version_id: uuid.UUID,
    db: DbSession,
    email: PortalEmail,
    from_version_id: uuid.UUID | None = None,
):
    _portal_diligence_doc(db, email, deal_id, document_id)
    result = compute_redline(db, document_id, deal_id, to_version_id, from_version_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return result


@router.get("/deals/{deal_id}/file/{version_id}")
def portal_file(deal_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, email: PortalEmail):
    """Stream a data-room version's bytes inline for the portal document preview."""
    version = db.get(DocumentVersion, version_id)
    if version is None or version.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    _portal_diligence_doc(db, email, deal_id, version.document_id)
    if not version.s3_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No file for this version")
    data = get_object_bytes(version.s3_key)
    return Response(
        content=data,
        media_type=version.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{version.filename}"'},
    )


# --- Client chat (client role) ---


def _load_session(db, grant_id, session_id: uuid.UUID) -> ClientChatSession:
    session = db.get(ClientChatSession, session_id)
    if session is None or session.grant_id != grant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return session


def _client_view(msg: ClientChatMessage) -> ClientMessage:
    visible = msg.role == ChatRole.client or msg.status == MessageStatus.approved
    return ClientMessage(
        id=msg.id, role=msg.role, content=msg.content if visible else "",
        status=msg.status, created_at=msg.created_at,
    )


@router.get("/deals/{deal_id}/chat/sessions", response_model=list[ChatSession])
def chat_sessions(deal_id: uuid.UUID, db: DbSession, email: PortalEmail):
    grant = resolve_grant(db, email, deal_id, ExternalRole.client)
    return db.scalars(
        select(ClientChatSession)
        .where(ClientChatSession.grant_id == grant.id)
        .order_by(ClientChatSession.created_at.desc())
    ).all()


@router.post(
    "/deals/{deal_id}/chat/sessions", response_model=ChatSession, status_code=status.HTTP_201_CREATED
)
def chat_create_session(
    deal_id: uuid.UUID, payload: ChatSessionIn, db: DbSession, email: PortalEmail
):
    grant = resolve_grant(db, email, deal_id, ExternalRole.client)
    session = ClientChatSession(deal_id=deal_id, grant_id=grant.id, title=payload.title)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.patch("/deals/{deal_id}/chat/sessions/{session_id}", response_model=ChatSession)
def chat_rename_session(
    deal_id: uuid.UUID,
    session_id: uuid.UUID,
    payload: ChatRenameIn,
    db: DbSession,
    email: PortalEmail,
):
    grant = resolve_grant(db, email, deal_id, ExternalRole.client)
    session = _load_session(db, grant.id, session_id)
    session.title = payload.title.strip() or session.title
    db.commit()
    db.refresh(session)
    return session


@router.delete("/deals/{deal_id}/chat/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def chat_delete_session(
    deal_id: uuid.UUID, session_id: uuid.UUID, db: DbSession, email: PortalEmail
):
    grant = resolve_grant(db, email, deal_id, ExternalRole.client)
    session = _load_session(db, grant.id, session_id)
    db.delete(session)  # messages cascade
    db.commit()


@router.get(
    "/deals/{deal_id}/chat/sessions/{session_id}/messages", response_model=list[ClientMessage]
)
def chat_history(deal_id: uuid.UUID, session_id: uuid.UUID, db: DbSession, email: PortalEmail):
    grant = resolve_grant(db, email, deal_id, ExternalRole.client)
    session = _load_session(db, grant.id, session_id)
    return [_client_view(m) for m in session.messages]


@router.post(
    "/deals/{deal_id}/chat/sessions/{session_id}/messages",
    response_model=ClientMessage,
    status_code=status.HTTP_201_CREATED,
)
def chat_send(
    deal_id: uuid.UUID,
    session_id: uuid.UUID,
    payload: ChatSendIn,
    db: DbSession,
    email: PortalEmail,
):
    grant = resolve_grant(db, email, deal_id, ExternalRole.client)
    deal = db.get(Deal, deal_id)
    session = _load_session(db, grant.id, session_id)

    db.add(
        ClientChatMessage(
            session_id=session.id, deal_id=deal_id, role=ChatRole.client,
            content=payload.content, status=MessageStatus.sent,
        )
    )
    db.flush()

    result = client_answer(db, deal, payload.content)
    if result is None:
        answer, sensitivity, advisory = "Thanks — your attorney will follow up on this.", 100, True
    else:
        answer, sensitivity, advisory = result["answer"], result["sensitivity"], result["advisory"]

    hold = advisory or sensitivity >= deal.review_gate_threshold
    msg = ClientChatMessage(
        session_id=session.id, deal_id=deal_id, role=ChatRole.assistant, content=answer,
        sensitivity_score=sensitivity,
        status=MessageStatus.pending_review if hold else MessageStatus.approved,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _client_view(msg)
