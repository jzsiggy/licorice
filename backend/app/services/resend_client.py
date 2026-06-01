"""Resend inbound API: hydrate a webhook payload with body, headers, attachments.

The inbound webhook delivers only metadata. When ``RESEND_API_KEY`` is set we
fetch the full received email (body + headers) and the attachment list (with
pre-authenticated ``download_url``s) so ingestion has everything it needs. When
the payload already carries content inline (the local simulation path), we skip
the API entirely.
"""

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

BASE = "https://api.resend.com"


def enabled() -> bool:
    return bool(settings.resend_api_key)


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.resend_api_key}"}


def get_received_email(email_id: str) -> dict:
    r = httpx.get(f"{BASE}/emails/receiving/{email_id}", headers=_headers(), timeout=30)
    r.raise_for_status()
    return r.json()


def list_attachments(email_id: str) -> list[dict]:
    r = httpx.get(
        f"{BASE}/emails/receiving/{email_id}/attachments", headers=_headers(), timeout=30
    )
    r.raise_for_status()
    return r.json().get("data", [])


def download(download_url: str) -> bytes:
    # download_url is pre-authenticated (signed), so no auth header is needed.
    r = httpx.get(download_url, timeout=60)
    r.raise_for_status()
    return r.content


def _header(headers, name: str) -> str | None:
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


def hydrate(payload: dict) -> dict:
    """Fill in body, threading headers, and attachment download URLs via the API.

    No-op when Resend isn't configured or the payload already has inline content
    (so the local curl-simulation path keeps working unchanged).
    """
    email_id = payload.get("resend_id")
    if not enabled() or not email_id:
        return payload

    # Body + headers — only if the webhook didn't already include them.
    if not payload.get("text"):
        try:
            full = get_received_email(email_id)
            headers = full.get("headers") or {}
            payload["text"] = full.get("text") or full.get("html") or payload.get("text")
            payload["subject"] = payload.get("subject") or full.get("subject")
            payload["message_id"] = payload.get("message_id") or full.get("message_id")
            payload["in_reply_to"] = payload.get("in_reply_to") or _header(headers, "In-Reply-To")
            payload["references"] = payload.get("references") or _header(headers, "References")
        except Exception:  # noqa: BLE001
            logger.exception("Failed to fetch received email %s", email_id)

    # Attachments: the list API is authoritative (it carries the pre-signed
    # download_url, filename, and content_type), so use it as the source of
    # truth unless the payload already has inline content (the simulation path).
    has_inline = any(a.get("content_base64") for a in (payload.get("attachments") or []))
    if not has_inline:
        try:
            atts = list_attachments(email_id)
            if atts:
                payload["attachments"] = atts
        except Exception:  # noqa: BLE001
            logger.exception("Failed to list attachments for %s", email_id)

    return payload
