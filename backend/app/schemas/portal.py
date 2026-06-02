import uuid

from pydantic import BaseModel


class PortalAccessItem(BaseModel):
    deal_id: uuid.UUID
    deal_name: str
    role: str  # data_room_uploader | client
    # Set for data-room uploader links (the request the link grants access to).
    request_id: uuid.UUID | None = None
    request_name: str | None = None


class PortalAccess(BaseModel):
    email: str
    items: list[PortalAccessItem]
