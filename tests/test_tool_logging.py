"""The log lines of the tool loop (Day 16, task 4)."""

import json
import logging
from typing import Any

import pytest

from ai_service.core.logging import JSONFormatter
from ai_service.services.llm import CallContext, ChatMessage, LLMRequest, LLMResponse, ToolCall
from ai_service.services.tools.builtin import registry as builtin_registry
from ai_service.services.tools.loop import run_tool_loop
from ai_service.services.tools.registry import ToolRegistry

from .fakes import FakeProvider

LOGGER = "ai_service.tools"
REQUEST = LLMRequest(
    [ChatMessage("user", "hi")],
    context=CallContext(request_id="req-1", tenant_id="ten-1", user_id="usr-1"),
)


def asks(*calls: ToolCall) -> LLMResponse:
    return LLMResponse("", "tool_calls", None, "m", "hosted", tool_calls=calls)


ANSWER = LLMResponse("done", "stop", None, "m", "hosted")


def tools() -> ToolRegistry:
    registry = ToolRegistry()

    @registry.tool(loggable=("limit",))
    def find(query: str, limit: int = 3) -> str:
        """Find things."""
        return "x" * 100

    return registry


def lines(caplog: pytest.LogCaptureFixture, message: str) -> list[dict[str, Any]]:
    """The lines as they are really printed."""
    printed = [json.loads(JSONFormatter().format(r)) for r in caplog.records if r.name == LOGGER]
    return [line for line in printed if line["message"] == message]


async def run(caplog: pytest.LogCaptureFixture, *replies: LLMResponse, max_rounds: int = 3) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)
    await run_tool_loop(
        FakeProvider(tool_replies=list(replies)),
        REQUEST,
        tools(),
        None,
        max_rounds=max_rounds,
    )


async def test_one_line_per_call_with_size_and_time(caplog: pytest.LogCaptureFixture) -> None:
    await run(caplog, asks(ToolCall("c1", "find", {"query": "salary of Asha", "limit": 2})), ANSWER)

    (line,) = lines(caplog, "tool call")
    assert (line["tool"], line["tool_status"], line["tool_round"]) == ("find", "ok", 1)
    assert (line["request_id"], line["tenant_id"], line["tool_call_id"]) == ("req-1", "ten-1", "c1")
    assert line["result_chars"] == len(json.dumps({"result": "x" * 100}))
    assert line["latency_ms"] >= 0


async def test_free_text_is_measured_not_printed(caplog: pytest.LogCaptureFixture) -> None:
    await run(caplog, asks(ToolCall("c1", "find", {"query": "salary of Asha", "limit": 2})), ANSWER)

    (line,) = lines(caplog, "tool call")
    assert line["tool_arguments"] == {"query": "<14 characters>", "limit": "2"}
    assert "Asha" not in json.dumps(lines(caplog, "tool call") + lines(caplog, "tool decision"))


async def test_invented_names_are_counted_or_cut(caplog: pytest.LogCaptureFixture) -> None:
    invented = ToolCall("c1", "z" * 500, {"secret": "value"})
    extra = ToolCall("c2", "find", {"query": "ab", "password": "hunter2"})

    await run(caplog, asks(invented, extra), ANSWER)

    first, second = lines(caplog, "tool call")
    assert len(first["tool"]) == 40 and first["tool_arguments"] == {"undeclared": 1}
    assert second["tool_status"] == "error"
    assert second["tool_arguments"] == {"query": "<2 characters>", "undeclared": 1}
    assert "hunter2" not in json.dumps([first, second])


async def test_unreadable_arguments(caplog: pytest.LogCaptureFixture) -> None:
    await run(caplog, asks(ToolCall("c1", "find", None)), ANSWER)

    (line,) = lines(caplog, "tool call")
    assert line["tool_arguments"] == {"unreadable": True}
    assert line["tool_error"] == "invalid arguments"


async def test_every_reply_of_the_model_is_a_decision(caplog: pytest.LogCaptureFixture) -> None:
    again = asks(ToolCall("c1", "find", {"query": "ab"}))

    await run(caplog, again, again, max_rounds=1)

    decisions = lines(caplog, "tool decision")
    assert [line["decision"] for line in decisions] == ["tools", "refused_round_limit"]
    assert decisions[0]["tools_asked"] == ["find"]
    assert decisions[0]["tools_offered"] == 1


async def test_a_direct_answer_is_a_decision_too(caplog: pytest.LogCaptureFixture) -> None:
    await run(caplog, ANSWER)

    (line,) = lines(caplog, "tool decision")
    assert (line["decision"], line["tools_asked"]) == ("answer", [])
    assert lines(caplog, "tool call") == []


def test_only_codes_and_numbers_are_loggable_in_the_real_tools() -> None:
    described = builtin_registry.describe_arguments(
        "search_docs", {"query": "my medical report", "max_results": 3}
    )

    assert described == {"query": "<17 characters>", "max_results": "3"}


def test_loggable_must_name_a_real_argument() -> None:
    registry = ToolRegistry()

    def find(query: str) -> None:
        """Find things."""

    with pytest.raises(ValueError, match="loggable"):
        registry.tool(loggable=("qeury",))(find)
