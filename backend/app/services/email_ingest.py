"""Parse an inbound email and fold it into the deal's threads and timeline.

Consumes a normalized payload (see ``NormalizedEmail``) so this logic is
independent of Resend's specific webhook shape and easy to unit-test.
"""

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import TypedDict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.llm.folder_route import route_to_folder
from app.llm.participants import infer_participants
from app.llm.summaries import summarize_email_thread
from app.models.deal import Contact, Deal, Party
from app.models.document import Document, VersionOrigin
from app.models.email import Email, EmailThread
from app.models.embedding import SourceType
from app.models.folder import DocumentFolder
from app.models.org import User
from app.models.touchpoint import Touchpoint, TouchpointType
from app.services import resend_client
from app.services.extract import is_supported
from app.services.indexing import index_source
from app.services.versioning import store_and_create

logger = logging.getLogger(__name__)


class Address(TypedDict):
    email: str
    name: str | None


class NormalizedEmail(TypedDict, total=False):
    from_: Address
    to: list[Address]
    cc: list[Address]
    subject: str
    text: str
    message_id: str | None
    in_reply_to: str | None
    references: str | None
    received_at: str | None
    resend_id: str | None
    attachments: list[dict]  # {filename, content_type, content_base64}


_SUBJECT_PREFIX = re.compile(r"^\s*(re|fwd|fw)\s*:\s*", re.IGNORECASE)


def normalize_subject(subject: str | None) -> str:
    """Strip Re:/Fwd: prefixes (repeatedly) and collapse whitespace for grouping."""
    s = subject or "(no subject)"
    prev = None
    while prev != s:
        prev = s
        s = _SUBJECT_PREFIX.sub("", s).strip()
    return re.sub(r"\s+", " ", s).lower() or "(no subject)"


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def _all_addresses(email: NormalizedEmail) -> list[Address]:
    addrs: list[Address] = []
    if email.get("from_"):
        addrs.append(email["from_"])
    addrs.extend(email.get("to", []))
    addrs.extend(email.get("cc", []))
    return addrs


def _ensure_parties(db: Session, deal: Deal, email: NormalizedEmail) -> list[Party]:
    """Link the email to a party for every participant, creating parties for new
    addresses. New parties are labeled (name + role) by Claude when it can tell
    from the email, otherwise the address stands in as the name with a blank role
    for the attorney to fill in."""
    # Don't make parties out of the deal's own inbox. Firms/members live in Clerk,
    # so we approximate "our own people" by skipping addresses that belong to a
    # known firm user (anyone who has signed in).
    candidate_emails = {
        a["email"].lower() for a in _all_addresses(email) if a.get("email")
    }
    firm_emails = {
        e.lower()
        for e in db.scalars(
            select(User.email).where(func.lower(User.email).in_(candidate_emails))
        ).all()
    }
    skip = firm_emails | {deal.project_email.lower()}

    participants = [
        a for a in _all_addresses(email) if a.get("email") and a["email"].lower() not in skip
    ]
    if not participants:
        return []

    # Map each known contact address to its party.
    party_by_email: dict[str, Party] = {}
    for c in db.scalars(select(Contact).where(Contact.deal_id == deal.id)).all():
        party = db.get(Party, c.party_id)
        if party:
            party_by_email[c.email.lower()] = party

    new_addrs = [p for p in participants if p["email"].lower() not in party_by_email]
    inferred = infer_participants(email.get("text", ""), new_addrs) if new_addrs else {}

    parties: dict[uuid.UUID, Party] = {}
    for addr in participants:
        email_l = addr["email"].lower()
        party = party_by_email.get(email_l)
        if party is None:
            guess = inferred.get(email_l, {}) or {}
            name = guess.get("name") or addr.get("name") or addr["email"]
            party = Party(deal_id=deal.id, name=name, role=guess.get("role") or "")
            db.add(party)
            db.flush()
            db.add(
                Contact(
                    deal_id=deal.id,
                    party_id=party.id,
                    name=addr.get("name") or name,
                    email=addr["email"],
                )
            )
            party_by_email[email_l] = party  # dedupe within this same email
        parties[party.id] = party

    return list(parties.values())


def _find_thread(db: Session, deal_id: uuid.UUID, email: NormalizedEmail) -> EmailThread | None:
    # 1. Reply-chain match: in-reply-to / references point at a known message-id.
    ref_ids = set()
    if email.get("in_reply_to"):
        ref_ids.add(email["in_reply_to"])
    if email.get("references"):
        ref_ids.update(email["references"].split())
    if ref_ids:
        parent = db.scalars(
            select(Email).where(
                Email.deal_id == deal_id, Email.message_id.in_(ref_ids)
            )
        ).first()
        if parent:
            return db.get(EmailThread, parent.thread_id)

    # 2. Subject match within the deal.
    key = normalize_subject(email.get("subject"))
    return db.scalars(
        select(EmailThread).where(
            EmailThread.deal_id == deal_id, EmailThread.subject_key == key
        )
    ).first()


def _attachment_bytes(att: dict) -> bytes | None:
    """Resolve attachment content: inline base64 (simulation) or download URL."""
    import base64

    content_b64 = att.get("content_base64") or att.get("content")
    if content_b64:
        try:
            return base64.b64decode(content_b64)
        except Exception:  # noqa: BLE001
            return None
    if att.get("download_url"):
        try:
            return resend_client.download(att["download_url"])
        except Exception:  # noqa: BLE001
            logger.exception("Failed to download attachment %s", att.get("filename"))
    return None


def _find_or_create_folder(db: Session, deal_id: uuid.UUID, name: str) -> DocumentFolder:
    existing = db.scalars(
        select(DocumentFolder).where(
            DocumentFolder.deal_id == deal_id,
            func.lower(DocumentFolder.name) == name.lower(),
        )
    ).first()
    if existing:
        return existing
    folder = DocumentFolder(deal_id=deal_id, name=name)
    db.add(folder)
    db.flush()
    return folder


def _store_attachments(db: Session, deal_id: uuid.UUID, email: NormalizedEmail, email_db_id) -> None:
    for att in email.get("attachments", []):
        filename = att.get("filename") or "attachment"
        # Only track supported document types — skip images, archives, etc.
        if not is_supported(filename, att.get("content_type")):
            continue
        data = _attachment_bytes(att)
        if not data:
            continue
        # Content (not filename) decides whether this revises an existing document
        # or is a new one; thread linkage via email_id.
        version = store_and_create(
            db,
            deal_id=deal_id,
            data=data,
            filename=filename,
            content_type=att.get("content_type"),
            origin=VersionOrigin.uploaded,
            source="email",
            email_id=email_db_id,
            match_content=True,
        )
        # A brand-new document (v1) gets AI-routed into a folder; revisions keep
        # the folder the existing document is already filed under.
        document = db.get(Document, version.document_id)
        if version.version_no == 1 and document is not None and document.folder_id is None:
            existing_names = list(
                db.scalars(
                    select(DocumentFolder.name).where(DocumentFolder.deal_id == deal_id)
                ).all()
            )
            name = route_to_folder(version.extracted_text or "", filename, existing_names)
            document.folder_id = _find_or_create_folder(db, deal_id, name).id


def ingest_email(db: Session, deal: Deal, email: NormalizedEmail) -> Email:
    """Idempotent on ``resend_id`` / ``message_id``. Returns the stored Email."""
    # Idempotency: don't double-ingest the same message.
    for dedupe_field, value in (
        (Email.resend_id, email.get("resend_id")),
        (Email.message_id, email.get("message_id")),
    ):
        if value:
            existing = db.scalars(
                select(Email).where(Email.deal_id == deal.id, dedupe_field == value)
            ).first()
            if existing:
                return existing

    received_at = _parse_dt(email.get("received_at"))
    subject = email.get("subject") or "(no subject)"

    thread = _find_thread(db, deal.id, email)
    if thread is None:
        thread = EmailThread(
            deal_id=deal.id,
            subject=subject,
            subject_key=normalize_subject(subject),
            last_message_at=received_at,
        )
        db.add(thread)
        db.flush()

    from_addr = email.get("from_") or {"email": "unknown", "name": None}
    row = Email(
        deal_id=deal.id,
        thread_id=thread.id,
        resend_id=email.get("resend_id"),
        message_id=email.get("message_id"),
        in_reply_to=email.get("in_reply_to"),
        references=email.get("references"),
        from_email=from_addr.get("email", "unknown"),
        from_name=from_addr.get("name"),
        recipients=[dict(a) for a in (email.get("to", []) + email.get("cc", []))],
        subject=subject,
        body_text=email.get("text"),
        received_at=received_at,
    )
    row.parties = _ensure_parties(db, deal, email)
    db.add(row)
    db.flush()

    _store_attachments(db, deal.id, email, row.id)

    # Index the email body so the assistant can retrieve correspondence.
    index_source(
        db,
        deal_id=deal.id,
        source_type=SourceType.email,
        source_id=row.id,
        text=f"{subject}\n\n{row.body_text or ''}",
    )

    # Keep the thread's timeline touchpoint in sync.
    if thread.touchpoint_id is None:
        tp = Touchpoint(
            deal_id=deal.id,
            type=TouchpointType.email,
            title=subject,
            occurred_at=received_at,
        )
        db.add(tp)
        db.flush()
        thread.touchpoint_id = tp.id
    else:
        tp = db.get(Touchpoint, thread.touchpoint_id)
        if received_at >= (thread.last_message_at or received_at):
            tp.title = subject

    if thread.last_message_at is None or received_at >= thread.last_message_at:
        thread.last_message_at = received_at

    # Summarize the whole thread (per-thread, not per-message).
    all_emails = db.scalars(
        select(Email).where(Email.thread_id == thread.id).order_by(Email.received_at)
    ).all()
    thread.summary = summarize_email_thread(
        subject,
        [
            {
                "from": e.from_email,
                "body": e.body_text,
                "received_at": e.received_at.isoformat(),
            }
            for e in all_emails
        ],
    )
    if tp is not None:
        tp.body = thread.summary

    db.commit()
    db.refresh(row)
    return row
