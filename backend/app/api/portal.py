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
from app.core.portal import PortalEmail, grants_for_email, resolve_grant, resolve_request_grant
from app.models.client_chat import (
    ChatRole,
    ClientChatMessage,
    ClientChatSession,
    MessageStatus,
)
from app.models.deal import Deal
from app.models.document import Document, DocumentVersion, VersionOrigin
from app.models.external import ExternalRole
from app.models.requests import DocumentRequest, RequestItem
from app.schemas.client_chat import (
    ChatRenameIn,
    ChatSendIn,
    ChatSession,
    ChatSessionIn,
    ClientMessage,
)
from app.schemas.dataroom import PortalItem, PortalRequestView, PortalUpload
from app.schemas.document import RedlineOut, VersionOut
from app.schemas.portal import PortalAccess, PortalAccessItem
from app.services.doc_view import compute_redline, version_dtos
from app.services.extract import is_supported
from app.services.retrieval import client_answer
from app.services.storage import get_object_bytes
from app.services.versioning import store_and_create

router = APIRouter(prefix="/portal", tags=["portal"])


@router.get("/access", response_model=PortalAccess)
def my_access(db: DbSession, email: PortalEmail):
    """Everything this signed-in email can reach. Uploader links are per-request."""
    items = []
    for g in grants_for_email(db, email):
        deal = db.get(Deal, g.deal_id)
        if deal is None:
            continue
        request_id = request_name = None
        if g.request_id:
            req = db.get(DocumentRequest, g.request_id)
            if req is None:
                continue  # request deleted → link no longer resolves
            request_id, request_name = req.id, req.name
        items.append(
            PortalAccessItem(
                deal_id=deal.id, deal_name=deal.name, role=g.role.value,
                request_id=request_id, request_name=request_name,
            )
        )
    return PortalAccess(email=email, items=items)


# --- Data room (uploader role, scoped to one request) ---


def _upload_dto(db, ver: DocumentVersion, item_id: uuid.UUID | None) -> PortalUpload:
    count = db.scalar(
        select(func.count()).select_from(DocumentVersion).where(
            DocumentVersion.document_id == ver.document_id
        )
    )
    return PortalUpload(
        document_id=ver.document_id, version_id=ver.id, version_no=ver.version_no,
        version_count=int(count or 0), filename=ver.filename, content_type=ver.content_type,
        item_id=item_id, created_at=ver.created_at,
    )


@router.get("/deals/{deal_id}/requests/{request_id}", response_model=PortalRequestView)
def request_view(deal_id: uuid.UUID, request_id: uuid.UUID, db: DbSession, email: PortalEmail):
    grant = resolve_request_grant(db, email, request_id)
    req = db.get(DocumentRequest, request_id)
    if req is None or req.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    deal = db.get(Deal, deal_id)

    # This uploader's contributions, mapped to the item they were uploaded against.
    item_by_version: dict[uuid.UUID, uuid.UUID] = {}
    for item in req.items:
        for ver in item.documents:
            item_by_version[ver.id] = item.id
    versions = db.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.grant_id == grant.id)
        .order_by(DocumentVersion.created_at.desc())
    ).all()
    seen: set[uuid.UUID] = set()
    uploads = []
    for v in versions:
        if v.document_id in seen:
            continue
        seen.add(v.document_id)
        uploads.append(_upload_dto(db, v, item_by_version.get(v.id)))

    return PortalRequestView(
        request_id=req.id, request_name=req.name, deal_id=deal.id, deal_name=deal.name,
        uploader_email=email,
        items=[PortalItem(id=i.id, title=i.title, description=i.description) for i in req.items],
        uploads=uploads,
    )


@router.post(
    "/deals/{deal_id}/requests/{request_id}/uploads",
    response_model=PortalUpload,
    status_code=status.HTTP_201_CREATED,
)
async def request_upload(
    deal_id: uuid.UUID,
    request_id: uuid.UUID,
    db: DbSession,
    email: PortalEmail,
    item_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    document_id: Annotated[uuid.UUID | None, Form()] = None,
):
    """Upload a document for a request item. ``document_id`` adds a new version of an
    existing uploaded document. No findings — the document gets an AI description."""
    grant = resolve_request_grant(db, email, request_id)
    if not is_supported(file.filename, file.content_type):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Unsupported file type. Allowed: text, CSV, PDF, Word (.docx), Excel (.xlsx).",
        )
    req = db.get(DocumentRequest, request_id)
    if req is None or req.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    item = db.get(RequestItem, item_id)
    if item is None or item.request_id != request_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request item not found")

    target = None
    if document_id is not None:
        target = db.get(Document, document_id)
        if target is None or target.deal_id != deal_id or target.folder_id != req.folder_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    data = await file.read()
    # When the uploader didn't pick an existing document, let content decide whether
    # this revises one already in the request's folder (a re-upload / revision) or is
    # a new document. Matching is confined to this request's folder so it can't merge
    # into the firm's other documents.
    version = store_and_create(
        db, deal_id=deal_id, data=data, filename=file.filename or "upload",
        content_type=file.content_type, origin=VersionOrigin.uploaded, source="data room",
        grant_id=grant.id, document=target,
        match_content=target is None, match_folder_id=req.folder_id,
    )
    # Land the document in the request's folder, and link the version to the item.
    document = db.get(Document, version.document_id)
    if document is not None and document.folder_id is None:
        document.folder_id = req.folder_id
    if version not in item.documents:
        item.documents.append(version)
    db.commit()
    db.refresh(version)
    return _upload_dto(db, version, item.id)


# --- Data room document preview (versions, file bytes, redline) ---


def _portal_request_doc(db, email, request_id: uuid.UUID, document_id: uuid.UUID) -> tuple:
    """Authorize the uploader for the request and confirm the document belongs to it
    (its folder is the request's folder). Returns (request, document)."""
    resolve_request_grant(db, email, request_id)
    req = db.get(DocumentRequest, request_id)
    doc = db.get(Document, document_id)
    if req is None or doc is None or doc.deal_id != req.deal_id or doc.folder_id != req.folder_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return req, doc


@router.get(
    "/deals/{deal_id}/requests/{request_id}/documents/{document_id}/versions",
    response_model=list[VersionOut],
)
def portal_versions(
    deal_id: uuid.UUID, request_id: uuid.UUID, document_id: uuid.UUID, db: DbSession, email: PortalEmail
):
    _portal_request_doc(db, email, request_id, document_id)
    return version_dtos(db, document_id, deal_id)


@router.get(
    "/deals/{deal_id}/requests/{request_id}/documents/{document_id}/redline",
    response_model=RedlineOut,
)
def portal_redline(
    deal_id: uuid.UUID,
    request_id: uuid.UUID,
    document_id: uuid.UUID,
    to_version_id: uuid.UUID,
    db: DbSession,
    email: PortalEmail,
    from_version_id: uuid.UUID | None = None,
):
    _portal_request_doc(db, email, request_id, document_id)
    result = compute_redline(db, document_id, deal_id, to_version_id, from_version_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return result


@router.get("/deals/{deal_id}/requests/{request_id}/file/{version_id}")
def portal_file(
    deal_id: uuid.UUID, request_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, email: PortalEmail
):
    """Stream a request document's bytes inline for the portal preview."""
    version = db.get(DocumentVersion, version_id)
    if version is None or version.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    _portal_request_doc(db, email, request_id, version.document_id)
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
