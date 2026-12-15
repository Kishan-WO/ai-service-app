"""The study agent's MCP client, with a server-side approval gate for ticket creation."""

import asyncio
import json
import logging
import uuid
from collections import defaultdict, deque
from typing import Any

import httpx2

from ai_service.core.exceptions import ToolServerUnavailableError
from ai_service.mcp_server.study_auth import (
    STUDY_MCP_URL,
    create_ticket_approval_proof,
    ticket_payload_hash,
)
from ai_service.services.tools.mcp_tools import CALL_TIMEOUT_SECONDS, McpConnection
from ai_service.services.tools.registry import ToolResult

logger = logging.getLogger("ai_service.study_tools")
STUDY_REMOTE_TOOLS = frozenset({"search_material", "create_doubt_ticket"})


class StudyMcpTools:
    """Expose only the two Day 22 server tools to the approval-aware agent graph."""

    def __init__(
        self,
        connection: McpConnection,
        schemas: list[dict[str, Any]],
        *,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID,
    ) -> None:
        self._connection = connection
        self._schemas = {schema["name"]: schema for schema in schemas}
        self._user_id = user_id
        self._tenant_id = tenant_id
        self._proofs: dict[str, deque[str]] = defaultdict(deque)

    @classmethod
    async def connect(
        cls,
        *,
        token: str,
        user_id: uuid.UUID,
        tenant_id: uuid.UUID,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> StudyMcpTools:
        connection = McpConnection(STUDY_MCP_URL, token, transport)
        try:
            async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
                async with connection.client() as client:
                    listed = await client.list_tools()
        except Exception as exc:
            logger.warning("study MCP server unavailable (%s)", type(exc).__name__)
            raise ToolServerUnavailableError() from exc
        schemas = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.input_schema,
            }
            for tool in listed.tools
            if tool.name in STUDY_REMOTE_TOOLS
        ]
        if {schema["name"] for schema in schemas} != STUDY_REMOTE_TOOLS:
            raise ToolServerUnavailableError()
        return cls(connection, schemas, user_id=user_id, tenant_id=tenant_id)

    def names(self) -> list[str]:
        return list(self._schemas)

    def schemas(self) -> list[dict[str, Any]]:
        """The approval proof is internal and must never be shown to the model."""
        result = []
        for raw in self._schemas.values():
            schema = json.loads(json.dumps(raw))
            properties = schema.get("parameters", {}).get("properties", {})
            properties.pop("approval_token", None)
            required = schema.get("parameters", {}).get("required", [])
            schema["parameters"]["required"] = [
                field for field in required if field != "approval_token"
            ]
            result.append(schema)
        return result

    @staticmethod
    def needs_approval(name: str) -> bool:
        return name == "create_doubt_ticket"

    def describe_arguments(self, name: str, raw_args: dict[str, Any] | None) -> dict[str, Any]:
        if raw_args is None:
            return {"unreadable": True}
        schema = self._schemas.get(name, {}).get("parameters", {}).get("properties", {})
        logged: dict[str, Any] = {}
        for key, value in raw_args.items():
            if key in schema and isinstance(value, str):
                logged[key] = f"<{len(value)} characters>"
        if len(logged) < len(raw_args):
            logged["undeclared"] = len(raw_args) - len(logged)
        return logged

    def authorize_ticket(self, title: str, description: str) -> None:
        proof = create_ticket_approval_proof(self._user_id, self._tenant_id, title, description)
        self._proofs[ticket_payload_hash(title, description)].append(proof)

    async def execute(
        self, name: str, raw_args: dict[str, Any], ctx: object | None = None
    ) -> ToolResult:
        if name not in self._schemas:
            return ToolResult(
                ok=False, error="unknown study tool", hint=f"use one of {self.names()}"
            )
        args = dict(raw_args)
        if name == "create_doubt_ticket":
            title, description = args.get("title"), args.get("description")
            if not isinstance(title, str) or not isinstance(description, str):
                return ToolResult(
                    ok=False, error="invalid ticket arguments", hint="send title and description"
                )
            proof_key = ticket_payload_hash(title, description)
            if not self._proofs[proof_key]:
                return ToolResult(
                    ok=False,
                    error="ticket approval missing",
                    hint="ask the student to approve the exact ticket",
                )
            args["approval_token"] = self._proofs[proof_key].popleft()
        try:
            async with asyncio.timeout(CALL_TIMEOUT_SECONDS):
                async with self._connection.client() as client:
                    result = await client.call_tool(name, args)
        except Exception as exc:
            logger.warning("study MCP tool %s failed (%s)", name, type(exc).__name__)
            return ToolResult(
                ok=False, error="study tool server unavailable", hint="try again later"
            )
        if result.is_error:
            text = " ".join(getattr(part, "text", "") for part in result.content)
            return ToolResult(ok=False, error="study tool refused the call", hint=text[:240])
        return ToolResult(ok=True, result=result.structured_content)
