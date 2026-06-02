import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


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


# --- Portal (guest) data-room view, scoped to one request ---


class PortalItem(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None


class PortalUpload(BaseModel):
    """One uploaded document (latest version), with its version count, for an item."""

    document_id: uuid.UUID
    version_id: uuid.UUID
    version_no: int
    version_count: int
    filename: str
    content_type: str | None
    item_id: uuid.UUID | None
    created_at: datetime


class PortalRequestView(BaseModel):
    request_id: uuid.UUID
    request_name: str
    deal_id: uuid.UUID
    deal_name: str
    uploader_email: str
    items: list[PortalItem]
    uploads: list[PortalUpload]
