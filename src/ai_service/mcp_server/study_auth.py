"""Separate audience and short approval proofs for the Day 22 study MCP server."""

import hashlib
import json
import os
import uuid
from datetime import timedelta
from typing import Any

import jwt
from mcp.server.auth.provider import AccessToken
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.core.security import create_access_token
from ai_service.db.models import User

STUDY_MCP_HOST = os.environ.get("STUDY_MCP_HOST", "127.0.0.1")
STUDY_MCP_PORT = int(os.environ.get("STUDY_MCP_PORT", "8766"))
STUDY_MCP_URL = os.environ.get("STUDY_MCP_URL", f"http://{STUDY_MCP_HOST}:{STUDY_MCP_PORT}/mcp")
STUDY_TOKEN_LIFETIME = timedelta(minutes=5)
APPROVAL_TOKEN_LIFETIME = timedelta(minutes=2)


def create_study_mcp_token(user_id: uuid.UUID, tenant_id: uuid.UUID) -> str:
    return create_access_token(
        {"sub": str(user_id), "tenant_id": str(tenant_id), "aud": STUDY_MCP_URL},
        STUDY_TOKEN_LIFETIME,
    )


def ticket_payload_hash(title: str, description: str) -> str:
    content = json.dumps(
        {"title": title, "description": description},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def create_ticket_approval_proof(
    user_id: uuid.UUID, tenant_id: uuid.UUID, title: str, description: str
) -> str:
    """Sign one exact ticket request after the student's explicit approval."""
    return create_access_token(
        {
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "aud": STUDY_MCP_URL,
            "scope": "create_doubt_ticket",
            "ticket_hash": ticket_payload_hash(title, description),
            "jti": str(uuid.uuid4()),
        },
        APPROVAL_TOKEN_LIFETIME,
    )


def verify_ticket_approval_proof(
    token: str,
    *,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    title: str,
    description: str,
) -> dict[str, Any] | None:
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            audience=STUDY_MCP_URL,
            options={
                "require": ["exp", "iat", "sub", "tenant_id", "aud", "scope", "ticket_hash", "jti"]
            },
        )
    except jwt.PyJWTError:
        return None
    if (
        claims.get("sub") != str(user_id)
        or claims.get("tenant_id") != str(tenant_id)
        or claims.get("scope") != "create_doubt_ticket"
        or claims.get("ticket_hash") != ticket_payload_hash(title, description)
    ):
        return None
    return claims


class StudyMcpTokenVerifier:
    """Validate a logged-in user and bind the MCP request to the user's current tenant."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def verify_token(self, token: str) -> AccessToken | None:
        settings = get_settings()
        try:
            claims = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.ALGORITHM],
                audience=STUDY_MCP_URL,
                options={"require": ["exp", "iat", "sub", "tenant_id", "aud"]},
            )
            user_id = uuid.UUID(claims["sub"])
            tenant_id = uuid.UUID(claims["tenant_id"])
        except jwt.PyJWTError, KeyError, ValueError, TypeError:
            return None

        async with self.session_factory() as session:
            user = await session.get(User, user_id)
        if user is None or user.tenant_id != tenant_id:
            return None
        return AccessToken(
            token=token,
            client_id=str(user.id),
            subject=str(user.id),
            scopes=[],
            expires_at=int(claims["exp"]),
            resource=STUDY_MCP_URL,
            claims={"tenant_id": str(user.tenant_id), "user_id": str(user.id)},
        )
