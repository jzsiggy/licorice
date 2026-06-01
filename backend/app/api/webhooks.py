"""Inbound email webhook (Resend).

Resend receives mail at each deal's project address and POSTs a structured
payload here. We verify the Svix signature against the *raw* request body
(Resend's own examples assume Next.js; we verify manually in FastAPI), map the
payload to our normalized shape, route by the ``to`` address, and hand off to a
worker. The handler returns fast; summarization happens async.
"""

import logging

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models.deal import Deal
from app.workers.email_tasks import process_inbound_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

def _parse_address(raw) -> dict | None:
    if isinstance(raw, dict):
        email = raw.get("email") or raw.get("address")
        return {"email": email, "name": raw.get("name")} if email else None
    if isinstance(raw, str):
        s = raw.strip()
        if "<" in s and ">" in s:
            # "Display Name <addr@host>"
            name = s[: s.index("<")].strip().strip('"') or None
            email = s[s.index("<") + 1 : s.index(">")].strip()
            return {"email": email, "name": name} if email else None
        if "@" in s:
            return {"email": s, "name": None}
    return None


def _parse_address_list(raw) -> list[dict]:
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else [raw]
    return [a for a in (_parse_address(i) for i in items) if a]


def _header(headers, name: str) -> str | None:
    """Extract a header value from a list[{name,value}] or a dict, case-insensitively."""
    name = name.lower()
    if isinstance(headers, dict):
        for k, v in headers.items():
            if k.lower() == name:
                return v
    elif isinstance(headers, list):
        for h in headers:
            if isinstance(h, dict) and (h.get("name", "")).lower() == name:
                return h.get("value")
    return None


def _normalize(data: dict) -> dict:
    headers = data.get("headers", {})
    return {
        "from_": _parse_address(data.get("from")),
        "to": _parse_address_list(data.get("to")),
        "cc": _parse_address_list(data.get("cc")),
        "subject": data.get("subject"),
        "text": data.get("text") or data.get("html"),
        "message_id": data.get("message_id") or _header(headers, "Message-ID"),
        "in_reply_to": data.get("in_reply_to") or _header(headers, "In-Reply-To"),
        "references": data.get("references") or _header(headers, "References"),
        "received_at": data.get("created_at") or data.get("date"),
        "resend_id": data.get("email_id") or data.get("id"),
        "attachments": data.get("attachments", []),
    }


def _verify_signature(raw_body: bytes, headers) -> None:
    if not settings.resend_webhook_secret:
        return  # dev: signature verification disabled
    try:
        from svix.webhooks import Webhook

        Webhook(settings.resend_webhook_secret).verify(
            raw_body,
            {
                "svix-id": headers.get("svix-id", ""),
                "svix-timestamp": headers.get("svix-timestamp", ""),
                "svix-signature": headers.get("svix-signature", ""),
            },
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid signature") from exc


@router.post("/resend/inbound", status_code=status.HTTP_202_ACCEPTED)
async def resend_inbound(request: Request):
    raw = await request.body()
    _verify_signature(raw, request.headers)

    body = await request.json()
    data = body.get("data", body)  # Resend wraps the email in `data`
    email = _normalize(data)

    recipients = [a["email"].lower() for a in email["to"] + email["cc"]]
    if not recipients:
        return {"status": "ignored", "reason": "no recipients"}

    db = SessionLocal()
    try:
        deal = db.scalars(
            select(Deal).where(Deal.project_email.in_(recipients))
        ).first()
    finally:
        db.close()

    if deal is None:
        # 202 so Resend doesn't retry mail we simply don't route.
        logger.info("Inbound email to unrouted address(es): %s", recipients)
        return {"status": "ignored", "reason": "no matching deal"}

    process_inbound_email.delay(str(deal.id), email)
    return {"status": "accepted", "deal_id": str(deal.id)}
