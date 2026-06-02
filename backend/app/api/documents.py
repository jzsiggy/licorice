import uuid

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId, CurrentUser
from app.models.document import Document, DocumentVersion, VersionOrigin, VersionStatus
from app.models.folder import DocumentFolder
from app.schemas.document import (
    DocumentOut,
    RedlineOut,
    UploadCompleteIn,
    UploadInitIn,
    UploadInitOut,
    VersionOut,
)
from app.models.embedding import SourceType
from app.services.doc_match import find_matching_document
from app.services.doc_view import compute_redline, document_dto, version_dtos
from app.services.extract import extract_text, is_supported
from app.services.foldering import auto_assign_folder
from app.services.indexing import index_source
from app.services.storage import get_object_bytes, presign_download, presign_upload
from app.services.versioning import create_version

UNSUPPORTED_MSG = (
    "Unsupported file type. Allowed: text, CSV, PDF, Word (.docx), Excel (.xlsx)."
)

router = APIRouter(prefix="/deals/{deal_id}/documents", tags=["documents"])


@router.get("", response_model=list[DocumentOut])
def list_documents(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    documents = db.scalars(
        select(Document).where(Document.deal_id == deal_id).order_by(Document.created_at)
    ).all()
    return [document_dto(db, d) for d in documents]


@router.post("/upload-init", response_model=UploadInitOut)
def upload_init(
    deal_id: uuid.UUID, payload: UploadInitIn, db: DbSession, org_id: CurrentOrgId
):
    """Create (or reuse) a document and return a presigned PUT URL for the bytes."""
    load_deal(db, deal_id, org_id)
    if not is_supported(payload.filename, payload.content_type):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, UNSUPPORTED_MSG)

    if payload.document_id is not None:
        document = db.get(Document, payload.document_id)
        if document is None or document.deal_id != deal_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    else:
        folder_id = None
        if payload.folder_id is not None:
            folder = db.get(DocumentFolder, payload.folder_id)
            if folder is None or folder.deal_id != deal_id:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
            folder_id = folder.id
        document = Document(deal_id=deal_id, title=payload.title, folder_id=folder_id)
        db.add(document)
        db.commit()
        db.refresh(document)

    s3_key = f"deals/{deal_id}/documents/{document.id}/{uuid.uuid4().hex}-{payload.filename}"
    url = presign_upload(s3_key, payload.content_type)
    return UploadInitOut(upload_url=url, s3_key=s3_key, document_id=document.id)


@router.post("/upload-complete", response_model=VersionOut, status_code=status.HTTP_201_CREATED)
def upload_complete(
    deal_id: uuid.UUID,
    payload: UploadCompleteIn,
    db: DbSession,
    org_id: CurrentOrgId,
    user: CurrentUser,
):
    """Register the uploaded bytes as an immutable new version."""
    load_deal(db, deal_id, org_id)
    document = db.get(Document, payload.document_id)
    if document is None or document.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    # The browser only sends text for .txt; extract server-side for PDF/Word.
    text = payload.extracted_text
    if not text:
        try:
            data = get_object_bytes(payload.s3_key)
            text = extract_text(data, payload.filename, payload.content_type)
        except Exception:  # noqa: BLE001
            text = None

    # A "+ New version" upload targets a document that already has versions — append
    # to it. A plain upload creates a fresh placeholder (no versions yet); for those,
    # let content decide whether this is actually a revision/re-upload of an existing
    # document so it collapses into a new version instead of a duplicate document.
    has_versions = db.scalar(
        select(func.count())
        .select_from(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
    )
    if not has_versions:
        # Scope to the chosen folder when one was picked; deal-wide for "All".
        match = find_matching_document(
            db, deal_id, text, payload.filename,
            folder_id=document.folder_id, exclude_id=document.id,
        )
        if match is not None and match.id != document.id:
            placeholder, document = document, match
            version = create_version(
                db, document=document, deal_id=deal_id, filename=payload.filename,
                content_type=payload.content_type, s3_key=payload.s3_key, text=text,
                origin=VersionOrigin.uploaded, author_user_id=user.id,
            )
            db.delete(placeholder)  # empty placeholder the presign flow created
            db.commit()
            db.refresh(version)
            return version

    version = create_version(
        db,
        document=document,
        deal_id=deal_id,
        filename=payload.filename,
        content_type=payload.content_type,
        s3_key=payload.s3_key,
        text=text,
        origin=VersionOrigin.uploaded,
        author_user_id=user.id,
    )
    # If no folder was chosen, AI-file it into an existing/new folder (never unfiled).
    auto_assign_folder(db, deal_id, document, text, payload.filename)
    db.commit()
    db.refresh(version)
    return version


@router.get("/{document_id}/versions", response_model=list[VersionOut])
def list_versions(
    deal_id: uuid.UUID, document_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    return version_dtos(db, document_id, deal_id)


@router.get("/versions/{version_id}/file")
def version_file(
    deal_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    """Stream a version's bytes inline (for the in-app document preview)."""
    load_deal(db, deal_id, org_id)
    version = _load_version(db, version_id, deal_id)
    if not version.s3_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No file for this version")
    data = get_object_bytes(version.s3_key)
    return Response(
        content=data,
        media_type=version.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{version.filename}"'},
    )


@router.get("/versions/{version_id}/download-url")
def version_download_url(
    deal_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    version = db.get(DocumentVersion, version_id)
    if version is None or version.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return {"url": presign_download(version.s3_key)}


@router.get("/versions/{version_id}/text")
def version_text(
    deal_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    """Extracted text of a version (used to view assistant drafts in-app)."""
    load_deal(db, deal_id, org_id)
    version = db.get(DocumentVersion, version_id)
    if version is None or version.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return {"text": version.extracted_text or ""}


@router.post("/versions/{version_id}/publish", response_model=VersionOut)
def publish_version(
    deal_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    """Publish an assistant draft: flip to published (keeping origin) and index it."""
    load_deal(db, deal_id, org_id)
    version = db.get(DocumentVersion, version_id)
    if version is None or version.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    version.status = VersionStatus.published
    if version.extracted_text:
        index_source(
            db,
            deal_id=deal_id,
            source_type=SourceType.document_version,
            source_id=version.id,
            text=version.extracted_text,
        )
    db.commit()
    db.refresh(version)
    return version


def _load_version(db: Session, version_id: uuid.UUID, deal_id: uuid.UUID) -> DocumentVersion:
    version = db.get(DocumentVersion, version_id)
    if version is None or version.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return version


@router.get("/{document_id}/redline", response_model=RedlineOut)
def document_redline(
    deal_id: uuid.UUID,
    document_id: uuid.UUID,
    to_version_id: uuid.UUID,
    db: DbSession,
    org_id: CurrentOrgId,
    from_version_id: uuid.UUID | None = None,
):
    """Redline between two versions. Defaults the 'from' side to the predecessor."""
    load_deal(db, deal_id, org_id)
    result = compute_redline(db, document_id, deal_id, to_version_id, from_version_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return result
