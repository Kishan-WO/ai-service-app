"""The tool-calling loop (Day 16, task 3), with a scripted model."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import httpx

from ai_service.services.llm import ChatMessage, LLMRequest, LLMResponse, ToolCall, Usage
from ai_service.services.llm_anthropic import split_system
from ai_service.services.llm_openai import _params, _received_call, _tool_args
from ai_service.services.tools.loop import (
    MAX_CALLS_PER_ROUND,
    MAX_ROUNDS_REACHED,
    NO_ANSWER,
    run_tool_loop,
)
from ai_service.services.tools.registry import ToolRegistry

from .fakes import FakeProvider, FakeRegistry
from .test_chat import send


def asks(*calls: ToolCall, text: str = "") -> LLMResponse:
    return LLMResponse(text, "tool_calls", Usage(10, 2), "m", "hosted", tool_calls=calls)


def says(text: str) -> LLMResponse:
    return LLMResponse(text, "stop", Usage(20, 5), "m", "hosted")


def call(number: int, name: str = "echo", **arguments: Any) -> ToolCall:
    return ToolCall(f"call-{number}", name, arguments or {"word": str(number)})


def echo_registry() -> ToolRegistry:
    tools = ToolRegistry()

    @tools.tool()
    def echo(word: str) -> str:
        """Say the word back."""
        return word

    return tools


QUESTION = LLMRequest([ChatMessage("user", "hi")])


async def test_answer_without_tools() -> None:
    model = FakeProvider(tool_replies=[says("Hello")])

    outcome = await run_tool_loop(model, QUESTION, echo_registry(), None, max_rounds=3)

    assert (outcome.text, outcome.rounds, outcome.tools_used) == ("Hello", 0, ())
    assert model.generated[0].tools[0]["name"] == "echo"


async def test_one_round_sends_the_result_back_under_the_call_id() -> None:
    model = FakeProvider(tool_replies=[asks(call(1)), says("done")])

    outcome = await run_tool_loop(model, QUESTION, echo_registry(), None, max_rounds=3)

    sent = model.generated[1].messages
    assert sent[-2].tool_calls[0].id == "call-1"
    assert (sent[-1].role, sent[-1].tool_call_id) == ("tool", "call-1")
    assert json.loads(sent[-1].content) == {"result": "1"}
    assert outcome.usage == Usage(30, 7)
    assert QUESTION.messages == [ChatMessage("user", "hi")]  # the caller's list is untouched


async def test_calls_of_one_round_run_in_parallel() -> None:
    tools = ToolRegistry()
    both_started = asyncio.Barrier(2)

    @tools.tool(timeout=1)
    async def meet(word: str) -> str:
        """Waits until the other call has started too."""
        await both_started.wait()
        return word

    model = FakeProvider(tool_replies=[asks(call(1, "meet"), call(2, "meet")), says("done")])

    await run_tool_loop(model, QUESTION, tools, None, max_rounds=3)

    results = model.generated[1].messages[-2:]
    assert [m.tool_call_id for m in results] == ["call-1", "call-2"]
    assert not any(m.is_error for m in results)  # run one after the other, both would time out


async def test_the_round_limit_forces_an_answer() -> None:
    model = FakeProvider(tool_replies=[asks(call(1)), asks(call(2)), says("enough")])

    outcome = await run_tool_loop(model, QUESTION, echo_registry(), None, max_rounds=2)

    assert [request.allow_tool_calls for request in model.generated] == [True, True, False]
    assert (outcome.text, outcome.rounds) == ("enough", 2)


async def test_a_model_that_never_stops_is_stopped() -> None:
    model = FakeProvider(tool_replies=[asks(call(number)) for number in range(3)])

    outcome = await run_tool_loop(model, QUESTION, echo_registry(), None, max_rounds=2)

    assert len(model.generated) == 3
    assert outcome.stop_reason == MAX_ROUNDS_REACHED
    assert outcome.text == NO_ANSWER
    assert outcome.tools_used == ("echo", "echo")


async def test_bad_calls_are_answered_not_raised() -> None:
    unreadable = ToolCall("call-2", "echo", None)
    model = FakeProvider(tool_replies=[asks(call(1, "missing"), unreadable), says("sorry")])

    await run_tool_loop(model, QUESTION, echo_registry(), None, max_rounds=3)

    first, second = model.generated[1].messages[-2:]
    assert first.is_error and "unknown tool" in first.content
    assert second.is_error and "JSON object" in second.content


async def test_too_many_calls_in_one_round() -> None:
    many = [call(number) for number in range(MAX_CALLS_PER_ROUND + 2)]
    model = FakeProvider(tool_replies=[asks(*many), says("done")])

    outcome = await run_tool_loop(model, QUESTION, echo_registry(), None, max_rounds=3)

    results = model.generated[1].messages[-len(many) :]
    assert [m.is_error for m in results] == [False] * MAX_CALLS_PER_ROUND + [True, True]
    assert len(outcome.tools_used) == MAX_CALLS_PER_ROUND


# ---------- what the adapters send and read


CONVERSATION = [
    ChatMessage("system", "rules"),
    ChatMessage("user", "hi"),
    ChatMessage(
        "assistant",
        "",
        tool_calls=(ToolCall("a", "echo", {"word": "x"}, extra={"google": {"sig": "s"}}),),
    ),
    ChatMessage("tool", '{"result": "x"}', tool_call_id="a"),
    ChatMessage("tool", '{"error": "no"}', tool_call_id="b", is_error=True),
]


def test_openai_shapes() -> None:
    sent = _params(CONVERSATION)

    assert sent[2]["content"] is None
    assert sent[2]["tool_calls"][0]["function"] == {"name": "echo", "arguments": '{"word": "x"}'}
    assert sent[2]["tool_calls"][0]["extra_content"] == {"google": {"sig": "s"}}
    assert sent[3] == {"role": "tool", "tool_call_id": "a", "content": '{"result": "x"}'}
    assert _tool_args(QUESTION) == {}


def test_openai_unreadable_arguments() -> None:
    raw = SimpleNamespace(id="", function=SimpleNamespace(name="echo", arguments="{oops"))

    received = _received_call(raw)

    assert received.arguments is None and received.id.startswith("call_")


def test_anthropic_puts_the_results_of_a_round_in_one_turn() -> None:
    system, turns = split_system(CONVERSATION, cache=False)

    assert system[0]["text"] == "rules"
    assert [turn["role"] for turn in turns] == ["user", "assistant", "user"]
    assert turns[1]["content"][0]["type"] == "tool_use"
    assert [block["tool_use_id"] for block in turns[2]["content"]] == ["a", "b"]
    assert turns[2]["content"][1]["is_error"] is True


# ---------- /chat


async def test_chat_with_tools(
    client: httpx.AsyncClient, auth_headers: dict[str, str], llm: FakeRegistry
) -> None:
    clock = ToolCall("t1", "get_current_time", {})
    llm.hosted.tool_replies = [asks(clock), says("It is Friday.")]

    response, events = await send(client, auth_headers, "What day is it?", use_tools=True)

    assert response.status_code == 200
    assert [name for name, _ in events] == ["start", "token", "done"]
    assert events[1][1]["text"] == "It is Friday."
    assert events[2][1]["tools"] == ["get_current_time"]
    assert llm.hosted.requests == []  # nothing was streamed from the model


async def test_chat_with_tools_when_the_model_is_down(
    client: httpx.AsyncClient, auth_headers: dict[str, str], llm: FakeRegistry
) -> None:
    llm.hosted.fail_before_first = True

    response, _ = await send(client, auth_headers, "Hi", use_tools=True)

    assert response.status_code == 502
