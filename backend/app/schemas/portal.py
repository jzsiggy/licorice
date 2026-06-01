import uuid

from pydantic import BaseModel


class PortalAccessItem(BaseModel):
    deal_id: uuid.UUID
    deal_name: str
    role: str  # data_room_uploader | client


class PortalAccess(BaseModel):
    email: str
    items: list[PortalAccessItem]
