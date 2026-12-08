"""The MCP server over HTTP (Day 17, task 4): the HTTP app in memory, SQLite for the database."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import httpx
import httpx2
import jwt
import pytest
import pytest_asyncio
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.core.security import create_access_token
from ai_service.db.models import Document, Tenant, User
from ai_service.mcp_server.auth import MCP_HTTP_HOST, MCP_URL, create_mcp_token
from ai_service.mcp_server.http_server import build_server_http
from ai_service.services.tools.builtin import ToolContext, registry
from ai_service.services.tools.registry import ToolResult

Sessions = async_sessionmaker[AsyncSession]
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}
LIST_TOOLS = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}


@dataclass
class Person:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    document_id: uuid.UUID
    text: str

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_mcp_token(self.user_id, self.tenant_id)}"}


async def add_person(sessions: Sessions, name: str) -> Person:
    """A tenant with one user and one document."""
    async with sessions() as session:
        tenant = Tenant(name=name)
        session.add(tenant)
        await session.flush()
        user = User(tenant_id=tenant.id, email=f"{name}@example.com", hashed_password="x")
        document = Document(
            tenant_id=tenant.id,
            title=f"Plan of {name}",
            source="plan.md",
            content=f"only for {name}",
            content_hash=uuid.uuid4().hex,
            metadata_json={},
        )
        session.add_all([user, document])
        await session.commit()
        return Person(user.id, tenant.id, document.id, document.content)


@pytest_asyncio.fixture
async def people(session_factory: Sessions) -> tuple[Person, Person]:
    return await add_person(session_factory, "alice"), await add_person(session_factory, "bob")


@asynccontextmanager
async def running_app(sessions: Sessions) -> AsyncGenerator[Any]:
    """The same app as `serve_http` runs, without a port."""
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


async def post(app: Any, headers: dict[str, str]) -> int:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport) as http:
        response = await http.post(MCP_URL, json=LIST_TOOLS, headers=MCP_HEADERS | headers)
    return response.status_code


@asynccontextmanager
async def mcp_client(app: Any, person: Person, mode: str = "auto") -> AsyncGenerator[Client]:
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, headers=person.headers()) as http:
        async with Client(streamable_http_client(MCP_URL, http_client=http), mode=mode) as client:
            yield client


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_only_a_valid_mcp_token_is_accepted(
    session_factory: Sessions, people: tuple[Person, Person]
) -> None:
    alice, bob = people
    claims = {"sub": str(alice.user_id), "tenant_id": str(alice.tenant_id)}
    forged = jwt.encode(
        claims | {"aud": MCP_URL, "iat": 1, "exp": 9999999999}, "x" * 40, algorithm="HS256"
    )
    refused = {
        "no token": {},
        "not a token": bearer("wrong"),
        "wrong signature": bearer(forged),
        "expired": bearer(create_mcp_token(alice.user_id, alice.tenant_id, timedelta(seconds=-5))),
        "login token of the API": bearer(create_access_token(claims)),
        "another audience": bearer(create_access_token(claims | {"aud": "http://other/mcp"})),
        "another tenant than the user's": bearer(create_mcp_token(alice.user_id, bob.tenant_id)),
        "unknown user": bearer(create_mcp_token(uuid.uuid4(), alice.tenant_id)),
    }

    async with running_app(session_factory) as app:
        assert await post(app, alice.headers()) == 200
        for label, headers in refused.items():
            assert await post(app, headers) == 401, label


async def test_a_foreign_host_header_is_refused(
    session_factory: Sessions, people: tuple[Person, Person]
) -> None:
    async with running_app(session_factory) as app:
        status = await post(app, people[0].headers() | {"Host": "evil.example"})

    assert status == 421


async def test_the_api_refuses_an_mcp_token(
    client: httpx.AsyncClient, session_factory: Sessions, people: tuple[Person, Person]
) -> None:
    response = await client.get("/api/v1/auth/me", headers=people[0].headers())

    assert response.status_code == 401


# "auto" is the 2026-07-28 protocol, "legacy" the older one with initialize
@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_each_user_reads_only_their_own_tenant(
    session_factory: Sessions, people: tuple[Person, Person], mode: str
) -> None:
    alice, bob = people

    async def read(app: Any, who: Person, whose: Person) -> str:
        async with mcp_client(app, who, mode) as client:
            result = await client.call_tool("get_document", {"document_id": str(whose.document_id)})
        if result.is_error:
            return str(result.content)
        assert result.structured_content is not None
        return str(result.structured_content["text"])

    async with running_app(session_factory) as app:
        assert await read(app, alice, alice) == alice.text
        stolen = await read(app, bob, alice)
        # many requests at the same time must not mix up the callers
        callers = [alice, bob] * 5
        answers = await asyncio.gather(*(read(app, who, who) for who in callers))

    assert "document not found" in stolen
    assert alice.text not in stolen
    assert answers == [who.text for who in callers]


async def test_the_resource_is_limited_to_the_callers_tenant(
    session_factory: Sessions, people: tuple[Person, Person]
) -> None:
    alice, bob = people

    async with running_app(session_factory) as app:
        async with mcp_client(app, alice) as client:
            own = await client.read_resource(f"docs://{alice.document_id}")
        async with mcp_client(app, bob) as client:
            with pytest.raises(MCPError, match="document not found"):
                await client.read_resource(f"docs://{alice.document_id}")

    assert alice.text in str(own.contents)


async def test_search_runs_for_the_tenant_of_the_token(
    session_factory: Sessions, people: tuple[Person, Person], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The search itself needs Postgres; here only the context it is given is checked."""
    seen: list[uuid.UUID] = []

    async def fake_execute(name: str, arguments: Any, ctx: ToolContext) -> ToolResult:
        seen.append(ctx.tenant_id)
        return ToolResult(ok=True, result={"results": []})

    monkeypatch.setattr(registry, "execute", fake_execute)

    async with running_app(session_factory) as app:
        for person in people:
            async with mcp_client(app, person) as client:
                await client.call_tool("search_docs", {"query": "plan"})

    assert seen == [person.tenant_id for person in people]
