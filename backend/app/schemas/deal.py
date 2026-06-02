import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class ContactIn(BaseModel):
    name: str
    email: EmailStr
    title: str | None = None


class ContactOut(ContactIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    party_id: uuid.UUID


class PartyIn(BaseModel):
    name: str
    role: str


class PartyUpdate(BaseModel):
    name: str | None = None
    role: str | None = None


class PartyOut(PartyIn):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    deal_id: uuid.UUID
    contacts: list[ContactOut] = []


class DealIn(BaseModel):
    name: str
    context: str | None = None


class DealUpdate(BaseModel):
    context: str | None = None  # open-ended "what this project is"
    review_gate_threshold: int | None = None  # 0-100 client-chat caution level


class DealOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    org_id: str
    name: str
    assistant_name: str | None
    context: str | None
    project_email: str
    review_gate_threshold: int
    created_at: datetime
