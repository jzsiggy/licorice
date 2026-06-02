"""ORM models. Importing this package registers every table on Base.metadata."""

from app.models.assistant import AssistantConversation, AssistantMessage, MessageRole
from app.models.client_chat import (
    ChatRole,
    ClientChatMessage,
    ClientChatSession,
    MessageStatus,
)
from app.models.deal import Contact, Deal, Party
from app.models.requests import DocumentRequest, RequestItem, request_item_documents
from app.models.external import ExternalAccessGrant, ExternalRole
from app.models.document import (
    Document,
    DocumentVersion,
    VersionOrigin,
    VersionStatus,
)
from app.models.email import Email, EmailThread, email_parties
from app.models.embedding import Embedding, SourceType
from app.models.folder import DocumentFolder
from app.models.org import User
from app.models.touchpoint import Touchpoint, TouchpointType

__all__ = [
    "User",
    "Deal",
    "Party",
    "Contact",
    "Document",
    "DocumentVersion",
    "DocumentFolder",
    "VersionStatus",
    "VersionOrigin",
    "Touchpoint",
    "TouchpointType",
    "EmailThread",
    "Email",
    "email_parties",
]
