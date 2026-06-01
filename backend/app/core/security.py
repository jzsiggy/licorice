"""Authentication for firm users.

Validates a Clerk session JWT (via JWKS) and resolves it to a local ``User``,
creating the user row on first sight. When Clerk is not configured (no
``CLERK_JWKS_URL``), a dev fallback identifies the caller by the ``X-Dev-User``
header so the app is fully runnable before Clerk is wired up.
"""

from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models.org import User

_jwks_client: PyJWKClient | None = None


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = PyJWKClient(settings.clerk_jwks_url)
    return _jwks_client


def _claims_from_token(token: str) -> dict:
    signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=settings.clerk_issuer or None,
        options={"verify_aud": False},
    )


def claims_from_token(token: str) -> dict:
    """Verify a Clerk session JWT and return its claims (raises on invalid)."""
    return _claims_from_token(token)


def _upsert_user(db: Session, *, clerk_user_id: str | None, email: str, name: str | None) -> User:
    stmt = select(User)
    if clerk_user_id:
        stmt = stmt.where(User.clerk_user_id == clerk_user_id)
    else:
        stmt = stmt.where(User.email == email)
    user = db.scalars(stmt).first()
    if user is None:
        user = User(clerk_user_id=clerk_user_id, email=email, name=name)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
    x_dev_user: Annotated[str | None, Header()] = None,
) -> User:
    # Dev fallback: identify by email when Clerk isn't configured.
    if not settings.clerk_jwks_url:
        email = x_dev_user or "dev@licorice.ai"
        return _upsert_user(db, clerk_user_id=None, email=email, name="Dev User")

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization.split(" ", 1)[1]
    try:
        claims = _claims_from_token(token)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc

    return _upsert_user(
        db,
        clerk_user_id=claims.get("sub"),
        email=claims.get("email") or f"{claims.get('sub')}@clerk.local",
        name=claims.get("name"),
    )


CurrentUser = Annotated[User, Depends(get_current_user)]


def _org_from_claims(claims: dict) -> str | None:
    """The active Clerk organization id. Clerk exposes it as a top-level
    ``org_id`` claim (and, in v2 tokens, under an ``o`` object)."""
    if claims.get("org_id"):
        return claims["org_id"]
    o = claims.get("o")
    if isinstance(o, dict) and o.get("id"):
        return o["id"]
    return None


def get_current_org_id(
    user: CurrentUser,  # ensures the caller is authenticated
    authorization: Annotated[str | None, Header()] = None,
    x_org_id: Annotated[str | None, Header()] = None,
) -> str:
    """The active firm = the caller's active Clerk Organization (from the session
    token's ``org_id`` claim). In the no-Clerk dev fallback, the ``X-Org-Id``
    header stands in (defaulting to a single dev org)."""
    if not settings.clerk_jwks_url:
        return x_org_id or "dev-org"

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    try:
        claims = _claims_from_token(authorization.split(" ", 1)[1])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc

    org_id = _org_from_claims(claims)
    if not org_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Select an organization (firm) to continue"
        )
    return org_id


CurrentOrgId = Annotated[str, Depends(get_current_org_id)]
