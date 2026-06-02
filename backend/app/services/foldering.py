"""Assign documents to folders — used by manual uploads and email capture so a
document never sits 'unfiled': it goes to the folder it's uploaded to, or AI picks
an existing folder / proposes a new one from its content."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.llm.folder_route import route_to_folder
from app.models.document import Document
from app.models.folder import DocumentFolder


def find_or_create_folder(db: Session, deal_id: uuid.UUID, name: str) -> DocumentFolder:
    existing = db.scalars(
        select(DocumentFolder).where(
            DocumentFolder.deal_id == deal_id,
            func.lower(DocumentFolder.name) == name.lower(),
        )
    ).first()
    if existing:
        return existing
    folder = DocumentFolder(deal_id=deal_id, name=name)
    db.add(folder)
    db.flush()
    return folder


def auto_assign_folder(db: Session, deal_id: uuid.UUID, document: Document, text: str | None, filename: str) -> None:
    """Give an unfiled document a folder: AI routes to an existing one or names a new
    one. No-op if the document already has a folder (i.e. it was uploaded to one)."""
    if document.folder_id is not None:
        return
    existing_names = list(
        db.scalars(select(DocumentFolder.name).where(DocumentFolder.deal_id == deal_id)).all()
    )
    name = route_to_folder(text or "", filename, existing_names)
    document.folder_id = find_or_create_folder(db, deal_id, name).id
