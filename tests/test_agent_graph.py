"""The LangGraph agent against the plain agent (Day 18, task 4): same replies in, same out.

Every scenario runs through both implementations with identical scripted replies. They must give
the same result AND send the same requests to the model, so the framework adds no prompt and no
call. The limits are the ones of test_agent.py.
"""

from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import pytest

from ai_service.core.config import ModelPrice
from ai_service.services.agent import AgentLimits, AgentResult, run_agent
from ai_service.services.agent_graph import AGENT_GRAPH, run_agent_graph
from ai_service.services.llm_types import LLMRequest, LLMResponse, OverloadedError, ToolCall

from .fakes import FakeProvider
from .test_agent import CHEAP, look, registry
from .test_tool_loop import asks, says

Run = Callable[..., Awaitable[AgentResult]]


class Breaks(FakeProvider):
    async def generate(self, request: LLMRequest) -> LLMResponse:
        if self.generated:  # the second call fails
            raise OverloadedError("busy")
        return await super().generate(request)


def scenarios() -> dict[str, tuple[Callable[[], FakeProvider], dict[str, Any]]]:
    """name -> (a fresh scripted model, the options of the run)"""
    first = ToolCall("1", "search", {"query": "leave", "limit": 3})
    again = ToolCall("2", "search", {"limit": 3, "query": "leave"})
    dear = {"m": ModelPrice(input=1_000_000.0, output=0.0)}
    return {
        "two searches then an answer": (
            lambda: FakeProvider(
                tool_replies=[asks(look(1, "a")), asks(look(2, "b")), says("Twelve.")]
            ),
            {},
        ),
        "no tool": (lambda: FakeProvider(tool_replies=[says("Hello.")]), {}),
        "bad call": (
            lambda: FakeProvider(tool_replies=[asks(ToolCall("1", "no_such", {})), says("ok")]),
            {},
        ),
        "seven calls at once": (
            lambda: FakeProvider(
                tool_replies=[asks(*(look(n, f"q{n}") for n in range(7))), says("ok")]
            ),
            {},
        ),
        "step limit, no summary": (
            lambda: FakeProvider(tool_replies=[asks(look(n, f"q{n}")) for n in range(10)]),
            {"limits": AgentLimits(max_steps=2)},
        ),
        "step limit, with summary": (
            lambda: FakeProvider(
                tool_replies=[asks(look(1, "a")), asks(look(2, "b")), says("Best I found.")]
            ),
            {"limits": AgentLimits(max_steps=2)},
        ),
        "same call again": (
            lambda: FakeProvider(
                tool_replies=[asks(first), asks(again), asks(first), says("never")]
            ),
            {},
        ),
        "cost limit": (
            lambda: FakeProvider(
                tool_replies=[asks(look(1, "a")), asks(look(2, "b")), says("never")]
            ),
            {"prices": dear, "limits": AgentLimits(max_cost_usd=Decimal("5"))},
        ),
        "cost unknown": (
            lambda: FakeProvider(tool_replies=[asks(look(1, "a")), says("never")]),
            {"prices": {}},
        ),
        "no cost limit": (
            lambda: FakeProvider(tool_replies=[asks(look(1, "a")), says("Done.")]),
            {"prices": {}, "limits": AgentLimits(max_cost_usd=None)},
        ),
        "slow tool": (
            lambda: FakeProvider(
                tool_replies=[asks(ToolCall("1", "slow", {"query": "x"})), says("never")]
            ),
            {"limits": AgentLimits(max_seconds=0.05)},
        ),
        "slow tool in the second step": (
            lambda: FakeProvider(
                tool_replies=[
                    asks(look(1, "a")),
                    asks(ToolCall("2", "slow", {"query": "x"})),
                    says("never"),
                ]
            ),
            {"limits": AgentLimits(max_seconds=0.05)},
        ),
        "model fails": (lambda: Breaks(tool_replies=[asks(look(1, "leave"))]), {}),
    }


async def run_one(run: Run, name: str) -> tuple[AgentResult, list[Any]]:
    build, options = scenarios()[name]
    model = build()
    result = await run(model, "?", registry, None, **{"system": "s", "prices": CHEAP, **options})
    return result, [(r.messages, r.allow_tool_calls, r.tools) for r in model.generated]


@pytest.mark.parametrize("name", list(scenarios()))
async def test_the_graph_and_the_plain_agent_agree(name: str) -> None:
    plain, plain_requests = await run_one(run_agent, name)
    graph, graph_requests = await run_one(run_agent_graph, name)

    assert graph == plain
    assert graph_requests == plain_requests  # the same messages, the same tools, the same flag


async def test_the_graph_can_be_drawn() -> None:
    drawing = AGENT_GRAPH.get_graph().draw_mermaid()

    for name in ("model", "tools", "__start__", "__end__"):
        assert name in drawing