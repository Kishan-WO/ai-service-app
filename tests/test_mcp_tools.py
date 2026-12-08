"""/chat as an MCP client (Day 17, task 6): the real MCP server in memory, a fake model."""

import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.api.deps import get_mcp_transport
from ai_service.core.config import get_settings
from ai_service.core.exceptions import ToolServerUnavailableError
from ai_service.db.models import Document, Tenant
from ai_service.mcp_server.auth import MCP_HTTP_HOST, MCP_URL, create_mcp_token
from ai_service.mcp_server.http_server import build_server_http
from ai_service.services.llm_types import ToolCall
from ai_service.services.tools.builtin import registry
from ai_service.services.tools.mcp_tools import McpConnection, McpTools

from .fakes import FakeRegistry
from .test_tool_loop import asks, says, send

Sessions = async_sessionmaker[AsyncSession]


@asynccontextmanager
async def mcp_app(sessions: Sessions) -> AsyncGenerator[Any]:
    server = build_server_http(
        session_factory=sessions,
        store_factory=lambda _session: object(),  # type: ignore[arg-type, return-value]
        reranker=None,
        settings=get_settings(),
        http_client=httpx.AsyncClient(),
    )
    app = server.streamable_http_app(stateless_http=True, host=MCP_HTTP_HOST)
    async with server.session_manager.run():
        yield app


async def add_document(sessions: Sessions, tenant_id: uuid.UUID, content: str) -> uuid.UUID:
    async with sessions() as session:
        document = Document(
            tenant_id=tenant_id,
            title="Leave policy",
            source="leave.md",
            content=content,
            content_hash=uuid.uuid4().hex,
            metadata_json={},
        )
        session.add(document)
        await session.commit()
        return document.id


async def other_tenant_document(sessions: Sessions) -> uuid.UUID:
    async with sessions() as session:
        tenant = Tenant(name="Other")
        session.add(tenant)
        await session.commit()
    return await add_document(sessions, tenant.id, "Secret salaries.")


async def tenant_of(client: httpx.AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    return uuid.UUID(me["tenant"]["id"])


def use_mcp(app: FastAPI, monkeypatch: pytest.MonkeyPatch, mcp: Any) -> None:
    monkeypatch.setattr(get_settings(), "CHAT_TOOLS_SOURCE", "mcp")
    app.dependency_overrides[get_mcp_transport] = lambda: httpx2.ASGITransport(app=mcp)


def tool_messages(llm: FakeRegistry) -> list[dict[str, Any]]:
    """What the model was given back, from its last request."""
    last = llm.hosted.generated[-1]
    return [json.loads(m.content) for m in last.messages if m.role == "tool"]


async def test_chat_reads_a_document_through_the_server(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tenant_id = await tenant_of(client, auth_headers)
    mine = await add_document(session_factory, tenant_id, "Twelve days.")
    theirs = await other_tenant_document(session_factory)
    llm.hosted.tool_replies = [
        asks(
            ToolCall("a", "get_document", {"document_id": str(mine)}),
            ToolCall("b", "get_document", {"document_id": str(theirs)}),
            ToolCall("c", "get_current_time", {}),
        ),
        says("Done."),
    ]

    async with mcp_app(session_factory) as mcp:
        use_mcp(app, monkeypatch, mcp)
        response, events = await send(client, auth_headers, "Leave?", use_tools=True)

    assert response.status_code == 200
    assert events[-1][1]["tools"] == ["get_document", "get_document", "get_current_time"]
    own, other, clock = tool_messages(llm)
    assert own["result"]["text"] == "Twelve days."
    assert "document not found" in other["hint"]
    assert "Secret" not in json.dumps(other)
    assert "weekday" in clock["result"]
    offered = [schema["name"] for schema in llm.hosted.generated[0].tools]
    assert offered == ["search_docs", "get_document", "get_current_time", "get_exchange_rate"]


async def test_chat_says_503_when_the_server_is_down(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no server", request=request)

    monkeypatch.setattr(get_settings(), "CHAT_TOOLS_SOURCE", "mcp")
    app.dependency_overrides[get_mcp_transport] = lambda: httpx2.MockTransport(refuse)

    response = await client.post(
        "/api/v1/chat", json={"message": "Leave?", "use_tools": True}, headers=auth_headers
    )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "TOOL_SERVER_UNAVAILABLE"
    assert llm.hosted.generated == []  # the model was not asked


async def test_a_token_the_server_refuses_gives_the_same_error(
    session_factory: Sessions,
) -> None:
    async with mcp_app(session_factory) as mcp:
        connection = McpConnection(
            MCP_URL,
            create_mcp_token(uuid.uuid4(), uuid.uuid4()),  # no such user
            httpx2.ASGITransport(app=mcp),
        )
        with pytest.raises(ToolServerUnavailableError):
            await McpTools.connect(connection, registry)

    assert connection.token not in repr(connection)


async def test_a_call_after_the_server_went_away_does_not_raise() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no server", request=request)

    connection = McpConnection(MCP_URL, "t", httpx2.MockTransport(refuse))
    tools = McpTools(connection, [{"name": "search_docs"}], registry)

    outcome = await tools.execute("search_docs", {"query": "leave"})

    assert not outcome.ok
    assert outcome.error == "document server unavailable"


async def test_a_document_tool_never_runs_locally_instead() -> None:
    connection = McpConnection(MCP_URL, "t")
    tools = McpTools(connection, [], registry)  # the server offered nothing

    outcome = await tools.execute("search_docs", {"query": "leave"})

    assert "search_docs" not in tools.names()
    assert not outcome.ok and outcome.error == "unknown tool: search_docs"
