"""Attorney-side document folders (custom, named, deal-scoped)."""

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId
from app.models.document import Document
from app.models.folder import DocumentFolder
from app.models.requests import DocumentRequest
from app.schemas.document import FolderIn, FolderOut

router = APIRouter(prefix="/deals/{deal_id}/folders", tags=["folders"])


def _out(db, folder: DocumentFolder) -> FolderOut:
    count = db.scalar(
        select(func.count()).select_from(Document).where(Document.folder_id == folder.id)
    )
    # A folder auto-created for a document request is flagged so the UI can label it.
    req = db.scalars(
        select(DocumentRequest).where(DocumentRequest.folder_id == folder.id)
    ).first()
    return FolderOut(
        id=folder.id, name=folder.name, document_count=int(count or 0),
        request_name=req.name if req else None,
    )


@router.get("", response_model=list[FolderOut])
def list_folders(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    folders = db.scalars(
        select(DocumentFolder)
        .where(DocumentFolder.deal_id == deal_id)
        .order_by(DocumentFolder.created_at)
    ).all()
    return [_out(db, f) for f in folders]


@router.post("", response_model=FolderOut, status_code=status.HTTP_201_CREATED)
def create_folder(deal_id: uuid.UUID, payload: FolderIn, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Folder name is required")
    folder = DocumentFolder(deal_id=deal_id, name=name)
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return _out(db, folder)


def _load_folder(db, folder_id: uuid.UUID, deal_id: uuid.UUID) -> DocumentFolder:
    folder = db.get(DocumentFolder, folder_id)
    if folder is None or folder.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Folder not found")
    return folder


@router.patch("/{folder_id}", response_model=FolderOut)
def rename_folder(
    deal_id: uuid.UUID, folder_id: uuid.UUID, payload: FolderIn, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    folder = _load_folder(db, folder_id, deal_id)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Folder name is required")
    folder.name = name
    db.commit()
    db.refresh(folder)
    return _out(db, folder)


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(deal_id: uuid.UUID, folder_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    """Delete a folder; its documents become unfiled (folder_id set null)."""
    load_deal(db, deal_id, org_id)
    folder = _load_folder(db, folder_id, deal_id)
    db.delete(folder)
    db.commit()
