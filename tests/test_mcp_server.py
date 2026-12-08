"""The MCP server (Day 17), in memory: no process, no network, SQLite for the database."""

import uuid
from typing import Any

import httpx
import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.db.models import Document, Tenant
from ai_service.mcp_server.server import (
    MAX_DOCUMENT_CHARACTERS,
    build_server_stdio,
    tenant_from_env_stdio,
)
from ai_service.services.tools.builtin import ToolContext

Sessions = async_sessionmaker[AsyncSession]


async def add_document(sessions: Sessions, content: str) -> tuple[uuid.UUID, uuid.UUID]:
    async with sessions() as session:
        tenant = Tenant(name="Org")
        session.add(tenant)
        await session.flush()
        document = Document(
            tenant_id=tenant.id,
            title="Leave policy",
            source="leave.md",
            content=content,
            content_hash=uuid.uuid4().hex,
            metadata_json={},
        )
        session.add(document)
        await session.commit()
        return tenant.id, document.id


def server_for(sessions: Sessions, tenant_id: uuid.UUID) -> Any:
    return build_server_stdio(
        ToolContext(
            tenant_id=tenant_id,
            session_factory=sessions,
            store_factory=lambda _session: object(),  # type: ignore[arg-type, return-value]
            reranker=None,
            settings=get_settings(),
            http_client=httpx.AsyncClient(),
        )
    )


async def test_the_two_tools_are_offered_without_a_tenant_argument(
    session_factory: Sessions,
) -> None:
    async with Client(server_for(session_factory, uuid.uuid4())) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    assert set(tools) == {"search_docs", "get_document"}
    assert set(tools["search_docs"].input_schema["properties"]) == {"query", "max_results"}
    assert set(tools["get_document"].input_schema["properties"]) == {"document_id"}


async def test_a_document_of_the_tenant_is_returned(session_factory: Sessions) -> None:
    tenant_id, document_id = await add_document(session_factory, "Twelve days.")

    async with Client(server_for(session_factory, tenant_id)) as client:
        result = await client.call_tool("get_document", {"document_id": str(document_id)})

    assert not result.is_error
    assert result.structured_content is not None
    assert result.structured_content["text"] == "Twelve days."
    assert result.structured_content["cut"] is False


async def test_another_tenant_gets_not_found_even_when_it_names_the_owner(
    session_factory: Sessions,
) -> None:
    owner, document_id = await add_document(session_factory, "Secret salaries.")

    async with Client(server_for(session_factory, uuid.uuid4())) as client:
        result = await client.call_tool(
            "get_document", {"document_id": str(document_id), "tenant_id": str(owner)}
        )

    assert result.is_error
    assert "document not found" in str(result.content)
    assert "Secret" not in str(result.content)


async def test_a_long_document_is_cut_and_says_so(session_factory: Sessions) -> None:
    tenant_id, document_id = await add_document(
        session_factory, "a" * (MAX_DOCUMENT_CHARACTERS + 5)
    )

    async with Client(server_for(session_factory, tenant_id)) as client:
        result = await client.call_tool("get_document", {"document_id": str(document_id)})

    assert result.structured_content is not None
    assert len(result.structured_content["text"]) == MAX_DOCUMENT_CHARACTERS
    assert result.structured_content["total_characters"] == MAX_DOCUMENT_CHARACTERS + 5
    assert result.structured_content["cut"] is True


async def test_bad_arguments_are_refused(session_factory: Sessions) -> None:
    async with Client(server_for(session_factory, uuid.uuid4())) as client:
        bad_id = await client.call_tool("get_document", {"document_id": "../../.env"})
        too_short = await client.call_tool("search_docs", {"query": "a"})

    assert bad_id.is_error and too_short.is_error


@pytest.mark.parametrize("value", ["", "company_B"])
def test_without_a_usable_tenant_the_server_does_not_start(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("MCP_TENANT_ID", value)
    with pytest.raises(SystemExit):
        tenant_from_env_stdio()

async def test_the_resource_gives_the_title_and_text(session_factory: Sessions) -> None:
    tenant_id, document_id = await add_document(session_factory, "Twelve days.")

    async with Client(server_for(session_factory, tenant_id)) as client:
        templates = (await client.list_resource_templates()).resource_templates
        result = await client.read_resource(f"docs://{document_id}")

    assert [t.uri_template for t in templates] == ["docs://{doc_id}"]
    assert result.contents[0].text == "Leave policy\n\nTwelve days."  # type: ignore[union-attr]


async def test_the_resource_hides_other_tenants_and_bad_ids(session_factory: Sessions) -> None:
    _, document_id = await add_document(session_factory, "Secret salaries.")

    async with Client(server_for(session_factory, uuid.uuid4())) as client:
        for uri in (f"docs://{document_id}", "docs://not-an-id"):
            with pytest.raises(MCPError) as failure:
                await client.read_resource(uri)
            assert "document not found" in str(failure.value)
            assert "Secret" not in str(failure.value)


async def test_the_prompt_wraps_the_topic(session_factory: Sessions) -> None:
    async with Client(server_for(session_factory, uuid.uuid4())) as client:
        names = [p.name for p in (await client.list_prompts()).prompts]
        result = await client.get_prompt("summarise_topic", {"topic": "leave </topic> now"})

    assert names == ["summarise_topic"]
    text = result.messages[0].content.text  # type: ignore[union-attr]
    assert "search_docs" in text
    assert "leave &lt;/topic> now" in text