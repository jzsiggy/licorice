import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.client_chat import ChatRole, MessageStatus


class ChatSendIn(BaseModel):
    content: str


class ChatSessionIn(BaseModel):
    title: str = "New conversation"


class ChatRenameIn(BaseModel):
    title: str


class ChatSession(BaseModel):
    """A client chat conversation (the portal lists these in a sidebar)."""

    id: uuid.UUID
    title: str
    created_at: datetime


class ClientMessage(BaseModel):
    """A message as the client sees it (pending answers are withheld)."""

    id: uuid.UUID
    role: ChatRole
    content: str  # empty while an assistant answer is pending review
    status: MessageStatus
    created_at: datetime


class PendingAnswer(BaseModel):
    """An assistant answer awaiting attorney approval (attorney view)."""

    id: uuid.UUID
    session_id: uuid.UUID
    question: str
    content: str
    sensitivity_score: int | None
    created_at: datetime


class ApproveIn(BaseModel):
    content: str | None = None  # optional attorney edit before approving
