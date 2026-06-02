import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.document import VersionOrigin, VersionStatus


class Provenance(BaseModel):
    """Where a version came from, for display next to a document/version."""

    kind: str  # manual | email | data_room | assistant
    label: str
    actor: str | None = None  # email of the sender / uploading attorney


class DocumentOut(BaseModel):
    id: uuid.UUID
    deal_id: uuid.UUID
    title: str
    current_version_id: uuid.UUID | None
    folder_id: uuid.UUID | None
    version_count: int
    last_version_at: datetime | None
    latest_filename: str | None
    latest_content_type: str | None
    latest_provenance: Provenance | None


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    version_no: int
    filename: str
    content_type: str | None
    author_user_id: uuid.UUID | None
    status: VersionStatus
    origin: VersionOrigin
    source: str | None
    change_summary: str | None
    created_at: datetime
    provenance: Provenance | None = None


class FolderIn(BaseModel):
    name: str


class FolderOut(BaseModel):
    id: uuid.UUID
    name: str
    document_count: int
    # Set when this folder was auto-created for a document request.
    request_name: str | None = None


class UploadInitIn(BaseModel):
    """Request a presigned URL to upload a new document (or new version)."""

    title: str
    filename: str
    content_type: str = "application/octet-stream"
    # When set, the upload becomes a new version of an existing document.
    document_id: uuid.UUID | None = None
    # Folder to place a brand-new document in (ignored when document_id is set).
    folder_id: uuid.UUID | None = None


class UploadInitOut(BaseModel):
    upload_url: str
    s3_key: str
    document_id: uuid.UUID


class UploadCompleteIn(BaseModel):
    document_id: uuid.UUID
    s3_key: str
    filename: str
    content_type: str | None = None
    # Optional plain text (client may extract); server stores it for redline/embeddings.
    extracted_text: str | None = None


class RedlineSpan(BaseModel):
    op: str  # "equal" | "insert" | "delete"
    text: str


class RedlineOut(BaseModel):
    from_version_id: uuid.UUID
    to_version_id: uuid.UUID
    spans: list[RedlineSpan]
