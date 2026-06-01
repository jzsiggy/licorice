"""ORM models. Importing this package registers every table on Base.metadata."""

from app.models.assistant import AssistantConversation, AssistantMessage, MessageRole
from app.models.client_chat import (
    ChatRole,
    ClientChatMessage,
    ClientChatSession,
    MessageStatus,
)
from app.models.deal import Contact, Deal, DealType, Party
from app.models.diligence import (
    CandidateStatus,
    DDCategory,
    DDFinding,
    DDFindingCandidate,
    DDItem,
    DDStatus,
    Priority,
    Severity,
    dd_item_documents,
)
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
    "DealType",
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
