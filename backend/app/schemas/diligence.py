import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.diligence import CandidateStatus, DDCategory, DDStatus, Priority, Severity


class DocRef(BaseModel):
    document_id: uuid.UUID
    version_id: uuid.UUID
    version_no: int
    title: str
    filename: str


class DDItemIn(BaseModel):
    category: DDCategory
    title: str
    description: str | None = None
    priority: Priority = Priority.medium
    assignee: str | None = None


class DDItemUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    status: DDStatus | None = None
    priority: Priority | None = None
    assignee: str | None = None


class DDItemOut(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    category: DDCategory
    title: str
    description: str | None
    status: DDStatus
    priority: Priority
    assignee: str | None
    uploader_note: str | None
    not_applicable: bool
    documents: list[DocRef]
    pending_candidates: int
    finding_count: int
    created_at: datetime


class CandidateOut(BaseModel):
    id: uuid.UUID
    dd_item_id: uuid.UUID
    document_version_id: uuid.UUID | None
    document_id: uuid.UUID | None
    severity: Severity
    note: str
    location: str | None
    status: CandidateStatus
    created_at: datetime


class AcceptIn(BaseModel):
    # Attorney may override the AI's advisory severity / note before accepting.
    severity: Severity | None = None
    note: str | None = None


class FindingOut(BaseModel):
    id: uuid.UUID
    dd_item_id: uuid.UUID
    item_title: str
    category: DDCategory
    severity: Severity
    note: str
    location: str | None
    document_id: uuid.UUID | None
    document_version_id: uuid.UUID | None
    created_at: datetime
