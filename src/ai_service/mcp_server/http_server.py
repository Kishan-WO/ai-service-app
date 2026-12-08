"""The MCP server over Streamable HTTP (Day 17, task 4).

    uv run python -m ai_service.mcp_server.http_server

One process serves many users. The tenant comes from the token of EACH request, never from
MCP_TENANT_ID and never from a tool argument.
"""

import asyncio
import uuid
from collections.abc import Callable

import httpx
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.api.deps import get_reranker
from ai_service.core.config import Settings, get_settings
from ai_service.core.tracing import get_tracer
from ai_service.mcp_server.auth import (
    MCP_HTTP_HOST,
    MCP_HTTP_PORT,
    MCP_URL,
    McpTokenVerifier,
)
from ai_service.mcp_server.server import build_server, log_to_stderr
from ai_service.services.rerank import Reranker
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.vector_store import PgVectorStore, VectorStore

# the API issues the tokens; there is no OAuth server behind this address
ISSUER_URL = "http://127.0.0.1:8000"


def build_server_http(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    store_factory: Callable[[AsyncSession], VectorStore],
    reranker: Reranker | None,
    settings: Settings,
    http_client: httpx.AsyncClient,
) -> MCPServer:
    def get_context_http() -> ToolContext:
        access = get_access_token()
        if access is None or access.claims is None:
            raise RuntimeError("a tool ran without an authenticated request")
        return ToolContext(
            tenant_id=uuid.UUID(access.claims["tenant_id"]),
            session_factory=session_factory,
            store_factory=store_factory,
            reranker=reranker,
            settings=settings,
            http_client=http_client,
        )

    return build_server(
        get_context_http,
        token_verifier=McpTokenVerifier(session_factory),
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(ISSUER_URL),
            resource_server_url=AnyHttpUrl(MCP_URL),
            validate_token_resource=True,
        ),
    )


async def serve_http() -> None:
    settings = get_settings()
    if settings.VECTOR_STORE != "pgvector":
        raise SystemExit("The MCP server supports VECTOR_STORE=pgvector only.")
    engine = create_async_engine(settings.DATABASE_URL, hide_parameters=True, pool_pre_ping=True)
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as http:
            server = build_server_http(
                session_factory=async_sessionmaker(engine, expire_on_commit=False),
                store_factory=PgVectorStore,
                reranker=get_reranker(settings, http),
                settings=settings,
                http_client=http,
            )
            log_to_stderr()
            # stateless: no session is kept between requests, so nothing of one caller
            # can be reused for the next
            await server.run_streamable_http_async(
                host=MCP_HTTP_HOST, port=MCP_HTTP_PORT, stateless_http=True
            )
    finally:
        await engine.dispose()
        get_tracer().flush()


if __name__ == "__main__":
    asyncio.run(serve_http())