"""Shared read-side helpers for documents, used by both the attorney API and the
external portal so the document thumbnail + preview behave identically on both.

- ``version_provenance`` — where a version came from (email/sender, manual/attorney,
  data-room/uploader, assistant).
- ``version_dtos`` — a document's versions as ``VersionOut`` with provenance.
- ``compute_redline`` — redline between two versions (defaults to the predecessor).
- ``document_dto`` — a ``DocumentOut`` enriched for thumbnails (type, version count,
  last-version date, kind, latest provenance).
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentVersion, VersionOrigin
from app.models.email import Email
from app.models.external import ExternalAccessGrant
from app.models.org import User
from app.schemas.document import DocumentOut, Provenance, RedlineOut, VersionOut
from app.services.redline import redline


def version_provenance(db: Session, v: DocumentVersion) -> Provenance:
    source = (v.source or "").lower()
    if v.origin == VersionOrigin.assistant:
        return Provenance(kind="assistant", label="Assistant draft")
    if source == "data room":
        grant = db.get(ExternalAccessGrant, v.grant_id) if v.grant_id else None
        actor = grant.email if grant else None
        return Provenance(
            kind="data_room",
            label="Data room upload" + (f" · {actor}" if actor else ""),
            actor=actor,
        )
    if source == "email":
        email = db.get(Email, v.email_id) if v.email_id else None
        actor = email.from_email if email else None
        return Provenance(
            kind="email", label="Emailed" + (f" · {actor}" if actor else ""), actor=actor
        )
    user = db.get(User, v.author_user_id) if v.author_user_id else None
    actor = user.email if user else None
    return Provenance(
        kind="manual", label="Manual upload" + (f" · {actor}" if actor else ""), actor=actor
    )


def _ordered_versions(db: Session, document_id: uuid.UUID, deal_id) -> list[DocumentVersion]:
    return list(
        db.scalars(
            select(DocumentVersion)
            .where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.deal_id == deal_id,
            )
            .order_by(DocumentVersion.version_no)
        ).all()
    )


def version_dtos(db: Session, document_id: uuid.UUID, deal_id) -> list[VersionOut]:
    out = []
    for v in _ordered_versions(db, document_id, deal_id):
        dto = VersionOut.model_validate(v)
        dto.provenance = version_provenance(db, v)
        out.append(dto)
    return out


def compute_redline(
    db: Session,
    document_id: uuid.UUID,
    deal_id,
    to_version_id: uuid.UUID,
    from_version_id: uuid.UUID | None,
) -> RedlineOut | None:
    to_version = db.get(DocumentVersion, to_version_id)
    if to_version is None or to_version.deal_id != deal_id or to_version.document_id != document_id:
        return None
    if from_version_id is None:
        from_version = db.scalars(
            select(DocumentVersion)
            .where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.version_no < to_version.version_no,
            )
            .order_by(DocumentVersion.version_no.desc())
            .limit(1)
        ).first()
    else:
        from_version = db.get(DocumentVersion, from_version_id)
        if from_version is None or from_version.document_id != document_id:
            return None
    old_text = from_version.extracted_text if from_version else ""
    spans = redline(old_text or "", to_version.extracted_text or "")
    return RedlineOut(
        from_version_id=from_version.id if from_version else to_version.id,
        to_version_id=to_version.id,
        spans=spans,
    )


def is_diligence_document(db: Session, document_id: uuid.UUID) -> bool:
    """True when any of the document's versions came through the data room."""
    from sqlalchemy import func

    n = db.scalar(
        select(func.count())
        .select_from(DocumentVersion)
        .where(
            DocumentVersion.document_id == document_id,
            func.lower(DocumentVersion.source) == "data room",
        )
    )
    return bool(n)


def document_dto(db: Session, document: Document) -> DocumentOut:
    versions = _ordered_versions(db, document.id, document.deal_id)
    latest = versions[-1] if versions else None
    kind = "diligence" if any((v.source or "").lower() == "data room" for v in versions) else "folder"
    return DocumentOut(
        id=document.id,
        deal_id=document.deal_id,
        title=document.title,
        current_version_id=document.current_version_id,
        folder_id=document.folder_id,
        kind=kind,
        version_count=len(versions),
        last_version_at=latest.created_at if latest else None,
        latest_filename=latest.filename if latest else None,
        latest_content_type=latest.content_type if latest else None,
        latest_provenance=version_provenance(db, latest) if latest else None,
    )
