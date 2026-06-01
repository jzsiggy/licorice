import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr

from app.models.diligence import DDCategory, DDStatus


class GrantIn(BaseModel):
    email: EmailStr
    name: str | None = None
    expires_days: int | None = None


class GrantOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str | None
    token: str
    portal_url: str
    expires_at: datetime | None
    revoked: bool
    created_at: datetime


class PortalEnvelope(BaseModel):
    role: str  # data_room_uploader | client — tells the portal UI what to render
    deal_name: str
    email: str


class PortalRequest(BaseModel):
    id: uuid.UUID
    category: DDCategory
    title: str
    description: str | None
    status: DDStatus
    uploader_note: str | None = None
    not_applicable: bool = False


class RequestUpdateIn(BaseModel):
    """The data-room uploader's response to a request: a note and/or N/A flag."""

    note: str | None = None
    not_applicable: bool | None = None


class PortalUpload(BaseModel):
    """One uploaded document (latest version), with its version count, for a request."""

    document_id: uuid.UUID
    version_id: uuid.UUID  # latest version
    version_no: int  # latest version number
    version_count: int
    filename: str
    content_type: str | None
    dd_item_id: uuid.UUID | None
    created_at: datetime  # latest version's timestamp


class PortalView(BaseModel):
    deal_name: str
    uploader_email: str
    requests: list[PortalRequest]
    uploads: list[PortalUpload]
