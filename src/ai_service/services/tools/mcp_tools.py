"""/chat as an MCP client (Day 17, task 6).

The tool loop needs four things: names(), schemas(), describe_arguments() and execute().
McpTools offers the same four. The document tools run on the MCP server; the others run here.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from ai_service.core.exceptions import ToolServerUnavailableError
from ai_service.services.tools.registry import ToolRegistry, ToolResult

logger = logging.getLogger("ai_service.tools")

# taken from the server only: whatever else it offers is ignored, and these never run here
REMOTE_TOOLS = ("search_docs", "get_document")
CALL_TIMEOUT_SECONDS = 30
MAX_ERROR_CHARACTERS = 300


@dataclass(frozen=True)
class McpConnection:
    """Where the server is, and the token of the user who is asking."""

    url: str
    token: str = field(repr=False)  # never printed with the object
    transport: httpx2.AsyncBaseTransport | None = None  # for tests

    @asynccontextmanager
    async def client(self) -> AsyncGenerator[Client]:
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {self.token}"},
            timeout=CALL_TIMEOUT_SECONDS,
            transport=self.transport,
            trust_env=False,  # the token must not go through a proxy of the environment
        ) as http:
            async with Client(streamable_http_client(self.url, http_client=http)) as client:
                yield client


class McpTools:
    """One per chat request: it holds that user's token."""

    def __init__(
        self,
        connection: McpConnection,
        remote_schemas: list[dict[str, Any]],
        local: ToolRegistry,
    ) -> None:
        self._connection = connection
        self._remote = {schema["name"]: schema for schema in remote_schemas}
        self._local = local

    @classmethod
    async def connect(cls, connection: McpConnection, local: ToolRegistry) -> McpTools:
        """Ask the server which tools it has. Without it there is no honest answer to a
        question about documents, so this fails loudly."""
        try:
            async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
                async with connection.client() as client:
                    listed = await client.list_tools()
        except Exception as exc:
            logger.warning("mcp server unavailable: %s", type(exc).__name__)
            raise ToolServerUnavailableError() from exc

        schemas = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            }
            for tool in listed.tools
            if tool.name in REMOTE_TOOLS
        ]
        return cls(connection, schemas, local)

    def names(self) -> list[str]:
        return [schema["name"] for schema in self.schemas()]

    def schemas(self) -> list[dict[str, Any]]:
        mine = [s for s in self._local.schemas() if s["name"] not in REMOTE_TOOLS]
        return [*self._remote.values(), *mine]

    def describe_arguments(self, name: str, raw_args: dict[str, Any] | None) -> dict[str, Any]:
        """The same rule for logs as before: an unknown value is counted, not written."""
        return self._local.describe_arguments(name, raw_args)

    async def execute(
        self, name: str, raw_args: dict[str, Any], ctx: object | None = None
    ) -> ToolResult:
        """Like ToolRegistry.execute: a bad call never raises."""
        if name not in self.names():
            return ToolResult(
                ok=False, error=f"unknown tool: {name}", hint=f"use one of {self.names()}"
            )
        if name not in self._remote:
            return await self._local.execute(name, raw_args, ctx)

        try:
            # `ctx` is not sent: the server learns the tenant from the token
            async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
                async with self._connection.client() as client:
                    result = await client.call_tool(name, raw_args)
        except Exception as exc:
            logger.warning("mcp tool %s failed: %s", name, type(exc).__name__)
            return ToolResult(
                ok=False, error="document server unavailable", hint="answer without it"
            )

        if result.is_error:
            said = " ".join(getattr(part, "text", "") for part in result.content)
            # a fixed `error` for our log; the server's own words go to the model only
            return ToolResult(
                ok=False,
                error="the document server refused the call",
                hint=said[:MAX_ERROR_CHARACTERS],
            )
        return ToolResult(ok=True, result=result.structured_content)
