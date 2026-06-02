"""External-guest access, keyed by the signed-in email (not a magic-link token).

A guest signs in with Clerk at ``/portal``; their email determines what they can
reach — every grant (data-room upload, client chat) issued to that address, across
deals. The backend resolves the relevant grant from (email, deal, role); there is
no per-link token credential. In the no-Clerk dev fallback, ``X-Dev-User`` stands
in for the email.
"""

import logging
from datetime import datetime, timezone
from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import DbSession
from app.core.security import claims_from_token
from app.models.external import ExternalAccessGrant, ExternalRole

logger = logging.getLogger(__name__)


@lru_cache(maxsize=512)
def _fetch_clerk_email(user_id: str) -> str | None:
    """Primary email via Clerk's Backend API (default session tokens omit email)."""
    if not settings.clerk_secret_key or not user_id:
        return None
    try:
        r = httpx.get(
            f"https://api.clerk.com/v1/users/{user_id}",
            headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        primary_id = data.get("primary_email_address_id")
        emails = data.get("email_addresses", [])
        for e in emails:
            if e.get("id") == primary_id:
                return e.get("email_address")
        if emails:
            return emails[0].get("email_address")
    except Exception:  # noqa: BLE001
        logger.exception("Failed to fetch Clerk email for %s", user_id)
    return None


def get_portal_email(
    authorization: Annotated[str | None, Header()] = None,
    x_dev_user: Annotated[str | None, Header()] = None,
) -> str:
    """The signed-in guest's email (lowercased)."""
    if not settings.clerk_jwks_url:
        if not x_dev_user:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to access the portal")
        return x_dev_user.strip().lower()

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to access the portal")
    try:
        claims = claims_from_token(authorization.split(" ", 1)[1])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session") from exc
    email = claims.get("email") or _fetch_clerk_email(claims.get("sub", ""))
    if not email:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not determine your email")
    return email.strip().lower()


PortalEmail = Annotated[str, Depends(get_portal_email)]


def _active(grant: ExternalAccessGrant) -> bool:
    if grant.revoked:
        return False
    if grant.expires_at and grant.expires_at < datetime.now(timezone.utc):
        return False
    return True


def grants_for_email(db: Session, email: str) -> list[ExternalAccessGrant]:
    grants = db.scalars(
        select(ExternalAccessGrant)
        .where(func.lower(ExternalAccessGrant.email) == email)
        .order_by(ExternalAccessGrant.created_at.desc())
    ).all()
    return [g for g in grants if _active(g)]


def find_grant(db: Session, email: str, deal_id, role: ExternalRole) -> ExternalAccessGrant | None:
    """The active grant authorizing this email for (deal, role), or None.

    Used for deal-scoped roles (client chat). Data-room uploads are request-scoped —
    see ``resolve_request_grant``.
    """
    grant = db.scalars(
        select(ExternalAccessGrant).where(
            func.lower(ExternalAccessGrant.email) == email,
            ExternalAccessGrant.deal_id == deal_id,
            ExternalAccessGrant.role == role,
        )
    ).first()
    return grant if grant and _active(grant) else None


def resolve_grant(db: Session, email: str, deal_id, role: ExternalRole) -> ExternalAccessGrant:
    grant = find_grant(db, email, deal_id, role)
    if grant is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access here")
    return grant


def resolve_request_grant(db: Session, email: str, request_id) -> ExternalAccessGrant:
    """The active data-room uploader grant authorizing this email for one request."""
    grant = db.scalars(
        select(ExternalAccessGrant).where(
            func.lower(ExternalAccessGrant.email) == email,
            ExternalAccessGrant.request_id == request_id,
            ExternalAccessGrant.role == ExternalRole.data_room_uploader,
        )
    ).first()
    if grant is None or not _active(grant):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access here")
    return grant
