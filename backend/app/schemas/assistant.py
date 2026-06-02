import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.assistant import MessageRole


class ConversationIn(BaseModel):
    title: str = "New conversation"


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    role: MessageRole
    content: str
    sources: list | None
    created_at: datetime


class AskIn(BaseModel):
    content: str
    # Document versions attached to this question, brought in as top context.
    attachment_version_ids: list[uuid.UUID] = []


class DraftIn(BaseModel):
    instruction: str
    title: str = "Assistant draft"
