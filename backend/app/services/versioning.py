"""Single source of truth for creating a document version.

Both manual uploads (bytes already in object storage) and inbound-email
attachments (raw bytes) funnel through ``create_version`` so version numbering,
the AI summary, and embedding indexing behave identically. ``store_and_create``
adds storage + content-based version detection for the email path.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.summaries import summarize_change, summarize_document
from app.models.document import Document, DocumentVersion, VersionOrigin, VersionStatus
from app.models.embedding import SourceType
from app.services import storage
from app.services.doc_match import find_matching_document
from app.services.extract import extract_text
from app.services.indexing import index_source


def create_version(
    db: Session,
    *,
    document: Document,
    deal_id: uuid.UUID,
    filename: str,
    content_type: str | None,
    s3_key: str,
    text: str | None,
    origin: VersionOrigin,
    source: str | None = None,
    author_user_id: uuid.UUID | None = None,
    email_id: uuid.UUID | None = None,
    grant_id: uuid.UUID | None = None,
) -> DocumentVersion:
    """Append a published version to ``document``: number it, summarize it vs. the
    predecessor (or describe it if it's the first), persist, and index its text."""
    predecessor = db.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == document.id)
        .order_by(DocumentVersion.version_no.desc())
        .limit(1)
    ).first()
    next_no = (predecessor.version_no + 1) if predecessor else 1

    if predecessor and predecessor.extracted_text and text:
        change_summary = summarize_change(predecessor.extracted_text, text)
    elif text:
        change_summary = summarize_document(text)
    else:
        change_summary = None

    version = DocumentVersion(
        document_id=document.id,
        deal_id=deal_id,
        version_no=next_no,
        s3_key=s3_key,
        filename=filename,
        content_type=content_type,
        extracted_text=text,
        author_user_id=author_user_id,
        status=VersionStatus.published,
        origin=origin,
        source=source,
        change_summary=change_summary,
        email_id=email_id,
        grant_id=grant_id,
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id

    if text:
        index_source(
            db,
            deal_id=deal_id,
            source_type=SourceType.document_version,
            source_id=version.id,
            text=text,
        )
    return version


def store_and_create(
    db: Session,
    *,
    deal_id: uuid.UUID,
    data: bytes,
    filename: str,
    content_type: str | None,
    origin: VersionOrigin,
    source: str | None = None,
    author_user_id: uuid.UUID | None = None,
    email_id: uuid.UUID | None = None,
    grant_id: uuid.UUID | None = None,
    match_content: bool = False,
    match_folder_id: uuid.UUID | None = None,
    document: Document | None = None,
) -> DocumentVersion:
    """Store raw bytes and create a version. When ``document`` is given the version
    is appended to it explicitly (e.g. the uploader chose which document to revise).
    Otherwise, with ``match_content`` set, content decides whether this revises an
    existing document or starts a new one — ``match_folder_id`` confines that match
    to one folder (e.g. a data-room request's folder)."""
    text = extract_text(data, filename, content_type) or None

    if document is None and match_content:
        document = find_matching_document(db, deal_id, text, filename, folder_id=match_folder_id)
    if document is None:
        document = Document(deal_id=deal_id, title=filename or "Untitled")
        db.add(document)
        db.flush()

    key = f"deals/{deal_id}/documents/{document.id}/{uuid.uuid4().hex}-{filename}"
    storage.put_bytes(key, data, content_type)

    return create_version(
        db,
        document=document,
        deal_id=deal_id,
        filename=filename,
        content_type=content_type,
        s3_key=key,
        text=text,
        origin=origin,
        source=source,
        author_user_id=author_user_id,
        email_id=email_id,
        grant_id=grant_id,
    )
