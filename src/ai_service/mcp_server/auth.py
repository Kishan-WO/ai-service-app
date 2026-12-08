"""Who is calling the MCP server over HTTP (Day 17, task 4).

An MCP token is a login token with an audience: it is valid for the MCP server's address only.
The API refuses it, and this server refuses the API's login tokens.
"""

import uuid
from datetime import timedelta

import jwt
from mcp.server.auth.provider import AccessToken
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.core.security import create_access_token
from ai_service.db.models import User

MCP_HTTP_HOST = "127.0.0.1"  # this computer only
MCP_HTTP_PORT = 8765
MCP_URL = f"http://{MCP_HTTP_HOST}:{MCP_HTTP_PORT}/mcp"
TOKEN_LIFETIME = timedelta(hours=8)


def create_mcp_token(
    user_id: uuid.UUID, tenant_id: uuid.UUID, lifetime: timedelta = TOKEN_LIFETIME
) -> str:
    return create_access_token(
        {"sub": str(user_id), "tenant_id": str(tenant_id), "aud": MCP_URL}, lifetime
    )


class McpTokenVerifier:
    """The same checks as get_current_user in the API, plus the audience."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def verify_token(self, token: str) -> AccessToken | None:
        settings = get_settings()
        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.ALGORITHM],
                audience=MCP_URL,
                options={"require": ["exp", "iat", "sub", "tenant_id", "aud"]},
            )
            user_id = uuid.UUID(payload["sub"])
            tenant_id = uuid.UUID(payload["tenant_id"])
        except jwt.PyJWTError, KeyError, ValueError, TypeError:
            return None  # the caller gets 401 and no reason

        async with self.session_factory() as session:
            user = await session.get(User, user_id)
        # the tenant in the token must match the user's real tenant
        if user is None or user.tenant_id != tenant_id:
            return None

        return AccessToken(
            token=token,
            client_id=str(user.id),
            subject=str(user.id),
            scopes=[],
            expires_at=int(payload["exp"]),
            resource=MCP_URL,
            claims={"tenant_id": str(user.tenant_id)},
        )