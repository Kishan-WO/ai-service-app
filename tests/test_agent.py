"""The hand-written agent (Day 18): scripted replies, so these test our code, not the model."""

import asyncio
from decimal import Decimal

from ai_service.core.config import ModelPrice
from ai_service.services.agent import AgentLimits, run_agent
from ai_service.services.llm_types import LLMRequest, LLMResponse, OverloadedError, ToolCall
from ai_service.services.tools.registry import ToolRegistry

from .fakes import FakeProvider
from .test_tool_loop import asks, says

registry = ToolRegistry()
CHEAP = {"m": ModelPrice(input=1.0, output=1.0)}  # a call of 12 tokens costs 0.000012 USD


@registry.tool()
def search(query: str) -> str:
    """Search."""
    return f"found for {query}"


@registry.tool(timeout=5)
async def slow(query: str) -> str:
    """Never finishes in time."""
    await asyncio.sleep(1)
    return query


def look(number: int, query: str) -> ToolCall:
    return ToolCall(str(number), "search", {"query": query})


async def test_it_searches_again_and_records_the_path() -> None:
    model = FakeProvider(
        tool_replies=[asks(look(1, "leave")), asks(look(2, "holidays")), says("Twelve.")]
    )

    result = await run_agent(model, "Leave?", registry, None, system="s", prices=CHEAP)

    assert result.answer == "Twelve."
    assert result.stop_reason == "answered"
    assert [a.arguments for a in result.actions] == [{"query": "leave"}, {"query": "holidays"}]
    assert [a.step for a in result.actions] == [1, 2]
    assert "found for leave" in result.actions[0].observation
    assert result.model_calls == 3
    assert result.usage is not None and result.usage.input_tokens == 40
    assert result.cost_usd == Decimal("0.000049")  # 3 calls: 12 + 12 + 25 tokens at 1 USD per 1M
    # the second request carries what the first search found
    assert "found for leave" in model.generated[1].messages[-1].content


async def test_it_can_answer_without_a_tool() -> None:
    model = FakeProvider(tool_replies=[says("Hello.")])

    result = await run_agent(model, "Hi", registry, None, system="s", prices=CHEAP)

    assert (result.answer, result.steps, result.actions) == ("Hello.", 0, ())


async def test_a_bad_call_becomes_an_observation() -> None:
    model = FakeProvider(tool_replies=[asks(ToolCall("1", "no_such", {})), says("ok")])

    result = await run_agent(model, "?", registry, None, system="s", prices=CHEAP)

    assert not result.actions[0].ok
    assert "unknown tool" in result.actions[0].observation
    assert model.generated[1].messages[-1].is_error


async def test_too_many_calls_at_once_are_not_all_run() -> None:
    model = FakeProvider(tool_replies=[asks(*(look(n, f"q{n}") for n in range(7))), says("ok")])

    result = await run_agent(model, "?", registry, None, system="s", prices=CHEAP)

    assert [a.ok for a in result.actions] == [True] * 5 + [False] * 2


# ---------- the limits


async def test_a_model_that_never_stops_hits_the_step_limit() -> None:
    model = FakeProvider(tool_replies=[asks(look(n, f"q{n}")) for n in range(10)])

    result = await run_agent(
        model, "?", registry, None, system="s", prices=CHEAP, limits=AgentLimits(max_steps=2)
    )

    assert result.stop_reason == "step_limit"
    assert result.steps == 2 and len(result.actions) == 2
    assert "step limit" in result.answer and "search, search" in result.answer
    assert [r.allow_tool_calls for r in model.generated] == [True, True, False]


async def test_at_the_step_limit_the_models_own_summary_is_kept() -> None:
    replies = [asks(look(1, "a")), asks(look(2, "b")), says("Best I found.")]
    model = FakeProvider(tool_replies=replies)

    result = await run_agent(
        model, "?", registry, None, system="s", prices=CHEAP, limits=AgentLimits(max_steps=2)
    )

    assert (result.answer, result.stop_reason) == ("Best I found.", "step_limit")


async def test_the_same_call_again_and_again_is_stopped() -> None:
    first = ToolCall("1", "search", {"query": "leave", "limit": 3})
    again = ToolCall("2", "search", {"limit": 3, "query": "leave"})  # same, other order
    model = FakeProvider(tool_replies=[asks(first), asks(again), asks(first), says("never")])

    result = await run_agent(model, "?", registry, None, system="s", prices=CHEAP)

    assert result.stop_reason == "repeated_call"
    assert len(result.actions) == 2  # the third call was refused, not run
    assert "same thing" in result.answer and "search, search" in result.answer


async def test_a_run_over_the_cost_limit_stops_with_what_it_did() -> None:
    dear = {"m": ModelPrice(input=1_000_000.0, output=0.0)}  # 10 USD for a call of 10 tokens
    model = FakeProvider(tool_replies=[asks(look(1, "a")), asks(look(2, "b")), says("never")])

    result = await run_agent(
        model,
        "?",
        registry,
        None,
        system="s",
        prices=dear,
        limits=AgentLimits(max_cost_usd=Decimal("5")),
    )

    assert result.stop_reason == "cost_limit"
    assert result.model_calls == 1 and len(result.actions) == 1
    assert "cost limit" in result.answer and "search" in result.answer


async def test_a_cost_that_cannot_be_worked_out_stops_the_run() -> None:
    model = FakeProvider(tool_replies=[asks(look(1, "a")), says("never")])

    result = await run_agent(model, "?", registry, None, system="s", prices={})

    assert result.stop_reason == "cost_unknown"
    assert result.cost_usd is None and result.model_calls == 1


async def test_a_run_without_a_cost_limit_does_not_need_prices() -> None:
    model = FakeProvider(tool_replies=[asks(look(1, "a")), says("Done.")])

    result = await run_agent(
        model, "?", registry, None, system="s", prices={}, limits=AgentLimits(max_cost_usd=None)
    )

    assert result.answer == "Done." and result.cost_usd is None


async def test_a_slow_tool_hits_the_time_limit() -> None:
    model = FakeProvider(tool_replies=[asks(ToolCall("1", "slow", {"query": "x"})), says("never")])

    result = await run_agent(
        model, "?", registry, None, system="s", prices=CHEAP, limits=AgentLimits(max_seconds=0.05)
    )

    assert result.stop_reason == "time_limit"
    assert "ran out of time" in result.answer
    assert result.model_calls == 1


async def test_a_failing_model_call_keeps_what_was_done() -> None:
    class Breaks(FakeProvider):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            if self.generated:  # the second call fails
                raise OverloadedError("busy")
            return await super().generate(request)

    model = Breaks(tool_replies=[asks(look(1, "leave"))])

    result = await run_agent(model, "?", registry, None, system="s", prices=CHEAP)

    assert result.stop_reason == "model_error"
    assert [a.arguments for a in result.actions] == [{"query": "leave"}]
    assert "model service failed" in result.answer
