import uuid
from datetime import datetime

from pydantic import BaseModel


class RequestDoc(BaseModel):
    """An uploaded document satisfying a request item (latest version)."""

    document_id: uuid.UUID
    version_id: uuid.UUID
    version_no: int
    version_count: int
    title: str
    filename: str
    content_type: str | None
    description: str | None  # the AI "what this document is" summary
    created_at: datetime


class RequestItemIn(BaseModel):
    title: str
    description: str | None = None


class RequestItemOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    documents: list[RequestDoc]


class DocumentRequestIn(BaseModel):
    name: str
    items: list[RequestItemIn] = []


class RequestRenameIn(BaseModel):
    name: str


class DocumentRequestOut(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    name: str
    folder_id: uuid.UUID | None
    items: list[RequestItemOut]
    created_at: datetime


class SuggestIn(BaseModel):
    name: str | None = None


class SuggestOut(BaseModel):
    items: list[RequestItemIn]
