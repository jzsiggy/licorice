import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.touchpoint import TouchpointType


class PartyRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    role: str


class TouchpointOut(BaseModel):
    id: uuid.UUID
    type: TouchpointType
    title: str
    body: str | None
    occurred_at: datetime
    # Present for email touchpoints so the UI can open the thread.
    thread_id: uuid.UUID | None = None


class ManualTouchpointIn(BaseModel):
    type: TouchpointType  # meeting | call | note (email arrives via webhook)
    title: str
    body: str | None = None
    occurred_at: datetime | None = None


class AttachmentRef(BaseModel):
    document_id: uuid.UUID
    version_id: uuid.UUID
    version_no: int
    title: str
    filename: str
    is_new_version: bool  # True when it stacked onto an existing document


class EmailMessageOut(BaseModel):
    id: uuid.UUID
    from_email: str
    from_name: str | None
    subject: str | None
    body_text: str | None
    received_at: datetime
    recipients: list = []
    attachments: list[AttachmentRef] = []


class ThreadDetailOut(BaseModel):
    id: uuid.UUID
    subject: str
    summary: str | None
    last_message_at: datetime | None
    parties: list[PartyRef]
    messages: list[EmailMessageOut]
