"""The risky tool and the agent's tool set (Day 18, task 5, step 1)."""

import uuid
from collections.abc import Iterator
from typing import cast

import pytest

from ai_service.services.tools.agent_tools import AGENT_TOOLS, AgentTools
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.tools.builtin import registry as chat_registry
from ai_service.services.tools.registry import ToolRegistry
from ai_service.services.tools.tickets import TICKETS, risky_registry


class Context:
    """All create_ticket reads from the context is the tenant."""

    def __init__(self, tenant_id: uuid.UUID) -> None:
        self.tenant_id = tenant_id


def context(tenant_id: uuid.UUID) -> ToolContext:
    return cast(ToolContext, Context(tenant_id))


@pytest.fixture(autouse=True)
def empty_board() -> Iterator[None]:
    TICKETS.clear()
    yield
    TICKETS.clear()


async def test_create_ticket_writes_one_ticket_for_the_tenant() -> None:
    mine, other = uuid.uuid4(), uuid.uuid4()

    outcome = await AGENT_TOOLS.execute(
        "create_ticket",
        {"title": "Login is broken", "description": "403 after the update"},
        context(mine),
    )

    assert outcome.ok and outcome.result["title"] == "Login is broken"
    assert [t.title for t in TICKETS.of(mine)] == ["Login is broken"]
    assert TICKETS.of(other) == []  # another tenant sees nothing


async def test_a_bad_call_writes_nothing() -> None:
    mine = uuid.uuid4()

    short = await AGENT_TOOLS.execute(
        "create_ticket", {"title": "x", "description": "ok!"}, context(mine)
    )
    extra = await AGENT_TOOLS.execute(
        "create_ticket",
        {"title": "Fine title", "description": "ok!", "tenant_id": "1"},
        context(mine),
    )

    assert not short.ok and not extra.ok
    assert TICKETS.of(mine) == []


def test_chat_cannot_reach_the_risky_tool() -> None:
    assert "create_ticket" not in chat_registry.names()
    assert "create_ticket" in risky_registry.names()


def test_the_agent_offers_both_sets_and_only_one_needs_approval() -> None:
    assert AGENT_TOOLS.names() == [*chat_registry.names(), "create_ticket"]
    assert [n for n in AGENT_TOOLS.names() if AGENT_TOOLS.needs_approval(n)] == ["create_ticket"]
    schema = next(s for s in AGENT_TOOLS.schemas() if s["name"] == "create_ticket")
    assert "approve" in schema["description"]


async def test_an_unknown_tool_is_refused_like_any_other() -> None:
    outcome = await AGENT_TOOLS.execute("delete_everything", {}, None)

    assert not outcome.ok and outcome.error == "unknown tool: delete_everything"


def test_the_two_registries_cannot_share_a_name_or_invent_a_risky_one() -> None:
    with pytest.raises(ValueError, match="both registries"):
        AgentTools(risky_registry, risky_registry, frozenset())
    with pytest.raises(ValueError, match="not risky"):
        AgentTools(ToolRegistry(), risky_registry, frozenset({"search_docs"}))