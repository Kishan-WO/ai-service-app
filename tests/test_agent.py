"""The hand-written agent (Day 18): scripted replies, so these test our code, not the model."""

from ai_service.services.agent import NO_ANSWER, run_agent
from ai_service.services.llm_types import ToolCall
from ai_service.services.tools.registry import ToolRegistry

from .fakes import FakeProvider
from .test_tool_loop import asks, says

registry = ToolRegistry()


@registry.tool()
def search(query: str) -> str:
    """Search."""
    return f"found for {query}"


def look(number: int, query: str) -> ToolCall:
    return ToolCall(str(number), "search", {"query": query})


async def test_it_searches_again_and_records_the_path() -> None:
    model = FakeProvider(
        tool_replies=[asks(look(1, "leave")), asks(look(2, "holidays")), says("Twelve.")]
    )

    result = await run_agent(model, "Leave?", registry, None, system="s")

    assert result.answer == "Twelve."
    assert result.stop_reason == "answered"
    assert [a.arguments for a in result.actions] == [{"query": "leave"}, {"query": "holidays"}]
    assert [a.step for a in result.actions] == [1, 2]
    assert "found for leave" in result.actions[0].observation
    assert result.model_calls == 3
    assert result.usage is not None and result.usage.input_tokens == 40
    # the second request carries what the first search found
    assert "found for leave" in model.generated[1].messages[-1].content


async def test_it_can_answer_without_a_tool() -> None:
    model = FakeProvider(tool_replies=[says("Hello.")])

    result = await run_agent(model, "Hi", registry, None, system="s")

    assert (result.answer, result.steps, result.actions) == ("Hello.", 0, ())


async def test_a_model_that_never_stops_is_stopped() -> None:
    model = FakeProvider(tool_replies=[asks(look(n, "again")) for n in range(10)])

    result = await run_agent(model, "?", registry, None, system="s", max_steps=2)

    assert result.stop_reason == "step_limit"
    assert result.steps == 2 and len(result.actions) == 2
    assert result.answer == NO_ANSWER
    assert [r.allow_tool_calls for r in model.generated] == [True, True, False]


async def test_a_bad_call_becomes_an_observation() -> None:
    model = FakeProvider(tool_replies=[asks(ToolCall("1", "no_such", {})), says("ok")])

    result = await run_agent(model, "?", registry, None, system="s")

    assert not result.actions[0].ok
    assert "unknown tool" in result.actions[0].observation
    assert model.generated[1].messages[-1].is_error


async def test_too_many_calls_at_once_are_not_all_run() -> None:
    model = FakeProvider(tool_replies=[asks(*(look(n, f"q{n}") for n in range(7))), says("ok")])

    result = await run_agent(model, "?", registry, None, system="s")

    assert [a.ok for a in result.actions] == [True] * 5 + [False] * 2
