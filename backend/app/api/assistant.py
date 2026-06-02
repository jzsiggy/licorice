import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.core.db import DbSession
from app.core.scoping import load_deal
from app.core.security import CurrentOrgId, CurrentUser
from app.llm.client import complete
from app.models.assistant import AssistantConversation, AssistantMessage, MessageRole
from app.models.document import Document, DocumentVersion, VersionOrigin, VersionStatus
from app.schemas.assistant import (
    AskIn,
    ConversationIn,
    ConversationOut,
    DraftIn,
    MessageOut,
)
from app.schemas.document import VersionOut
from app.services.retrieval import answer as retrieval_answer
from app.services.retrieval import retrieve

router = APIRouter(prefix="/deals/{deal_id}/assistant", tags=["assistant"])


def _load_conversation(db, deal_id, conversation_id) -> AssistantConversation:
    convo = db.get(AssistantConversation, conversation_id)
    if convo is None or convo.deal_id != deal_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return convo


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    deal_id: uuid.UUID, payload: ConversationIn, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    convo = AssistantConversation(deal_id=deal_id, title=payload.title)
    db.add(convo)
    db.commit()
    db.refresh(convo)
    return convo


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def rename_conversation(
    deal_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: ConversationIn,
    db: DbSession,
    org_id: CurrentOrgId,
):
    load_deal(db, deal_id, org_id)
    convo = _load_conversation(db, deal_id, conversation_id)
    convo.title = payload.title.strip() or convo.title
    db.commit()
    db.refresh(convo)
    return convo


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    deal_id: uuid.UUID, conversation_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    convo = _load_conversation(db, deal_id, conversation_id)
    db.delete(convo)  # messages cascade
    db.commit()


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(deal_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId):
    load_deal(db, deal_id, org_id)
    return db.scalars(
        select(AssistantConversation)
        .where(AssistantConversation.deal_id == deal_id)
        .order_by(AssistantConversation.created_at.desc())
    ).all()


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(
    deal_id: uuid.UUID, conversation_id: uuid.UUID, db: DbSession, org_id: CurrentOrgId
):
    load_deal(db, deal_id, org_id)
    _load_conversation(db, deal_id, conversation_id)
    return db.scalars(
        select(AssistantMessage)
        .where(AssistantMessage.conversation_id == conversation_id)
        .order_by(AssistantMessage.created_at)
    ).all()


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def ask(
    deal_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: AskIn,
    db: DbSession,
    org_id: CurrentOrgId,
):
    """Store the question, run deal-scoped RAG, store and return the answer."""
    deal = load_deal(db, deal_id, org_id)
    _load_conversation(db, deal_id, conversation_id)

    db.add(
        AssistantMessage(
            conversation_id=conversation_id, role=MessageRole.user, content=payload.content
        )
    )
    db.flush()

    result = retrieval_answer(
        db, deal, payload.content, attachment_version_ids=payload.attachment_version_ids
    )
    msg = AssistantMessage(
        conversation_id=conversation_id,
        role=MessageRole.assistant,
        content=result["answer"],
        sources=result["sources"],
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


_DRAFT_SYSTEM = (
    "You are drafting a legal document for an M&A deal at an attorney's request. "
    "Use the deal context provided for facts (parties, prior terms, correspondence). "
    "Produce a clean, professional draft. Output only the document text — no "
    "preamble, no commentary. The attorney will review and revise before use."
)


@router.post("/draft", response_model=VersionOut, status_code=status.HTTP_201_CREATED)
def generate_draft(
    deal_id: uuid.UUID,
    payload: DraftIn,
    db: DbSession,
    org_id: CurrentOrgId,
    user: CurrentUser,
):
    """Generate a draft held in draft state (origin=assistant) for attorney review."""
    deal = load_deal(db, deal_id, org_id)

    hits = retrieve(db, deal_id, payload.instruction)
    context = "\n\n".join(f"{h.text}" for h in hits) or "(no prior deal content)"
    user_prompt = (
        f"Project: {deal.name}. Context: {deal.context or 'n/a'}.\n\n"
        f"Relevant deal context:\n{context}\n\n"
        f"Drafting instruction: {payload.instruction}"
    )
    text = complete(system=_DRAFT_SYSTEM, user=user_prompt, max_tokens=4096, cache_system=True)
    if text is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Draft generation requires ANTHROPIC_API_KEY to be configured.",
        )

    document = Document(deal_id=deal_id, title=payload.title)
    db.add(document)
    db.flush()
    next_no = (
        db.scalar(
            select(func.coalesce(func.max(DocumentVersion.version_no), 0)).where(
                DocumentVersion.document_id == document.id
            )
        )
        + 1
    )
    version = DocumentVersion(
        document_id=document.id,
        deal_id=deal_id,
        version_no=next_no,
        s3_key="",  # assistant drafts live in the DB text, not object storage
        filename=f"{payload.title}.txt",
        content_type="text/plain",
        extracted_text=text,
        author_user_id=user.id,
        status=VersionStatus.draft,
        origin=VersionOrigin.assistant,
        source="assistant",
    )
    db.add(version)
    db.flush()
    document.current_version_id = version.id
    db.commit()
    db.refresh(version)
    return version
