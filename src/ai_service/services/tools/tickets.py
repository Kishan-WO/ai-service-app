"""A fake ticket system, and the one risky tool that writes to it (Day 18, task 5).

`create_ticket` changes something OUTSIDE the chat: a person must approve it before it runs. So it
lives in its own registry (`risky_registry`), never in the one that /chat offers. The agent gets
both through `agent_tools.py`.

The ticket system is only a stand-in (Jira, Zendesk and so on would be a real one): a dict in
memory, one list of tickets per tenant. It is lost when the process stops.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import Field

from ai_service.services.tools.builtin import ToolContext
from ai_service.services.tools.registry import ToolRegistry

RISKY_TOOLS = frozenset({"create_ticket"})


@dataclass(frozen=True)
class Ticket:
    id: str
    tenant_id: uuid.UUID
    title: str
    description: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class TicketBoard:
    """Tickets by tenant. A tenant never sees the tickets of another."""

    def __init__(self) -> None:
        self._tickets: dict[uuid.UUID, list[Ticket]] = {}

    def create(self, tenant_id: uuid.UUID, title: str, description: str) -> Ticket:
        ticket = Ticket(f"T-{uuid.uuid4().hex[:8]}", tenant_id, title, description)
        self._tickets.setdefault(tenant_id, []).append(ticket)
        return ticket

    def of(self, tenant_id: uuid.UUID) -> list[Ticket]:
        return list(self._tickets.get(tenant_id, []))

    def clear(self) -> None:
        self._tickets.clear()


TICKETS = TicketBoard()
risky_registry = ToolRegistry()


@risky_registry.tool(timeout=5)
def create_ticket(
    title: Annotated[str, Field(min_length=3, max_length=120, description="A short title")],
    description: Annotated[
        str, Field(min_length=3, max_length=2000, description="What is wrong or needed")
    ],
    ctx: ToolContext,
) -> dict[str, Any]:
    """Create a support ticket for the team. It changes a system outside this chat, so a person
    must approve it before it runs: say what you plan to write, and do not call it twice for the
    same problem. Use it only when the user asked for a ticket."""
    ticket = TICKETS.create(ctx.tenant_id, title, description)
    return {"ticket_id": ticket.id, "title": ticket.title}