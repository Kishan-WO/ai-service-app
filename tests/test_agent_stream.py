"""The events of an agent run (Day 18, task 6, step 1): what is reported, in which order."""

import json
import uuid
from collections.abc import Iterator
from typing import Any, cast

import pytest

from ai_service.core.config import ModelPrice
from ai_service.services.agent import AgentLimits
from ai_service.services.agent_graph import RunNotWaitingError, forget_run
from ai_service.services.agent_stream import AgentEvent, stream_resume, stream_start
from ai_service.services.llm_types import LLMRequest, LLMResponse, ToolCall
from ai_service.services.tools.agent_tools import AGENT_TOOLS
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.tools.tickets import TICKETS

from .fakes import FakeProvider
from .test_tool_loop import asks, says

PRICES = {"m": ModelPrice(input=1.0, output=1.0)}
TICKET = {"title": "Login is broken", "description": "403 after the update"}


class Context:
    def __init__(self, tenant_id: uuid.UUID) -> None:
        self.tenant_id = tenant_id


@pytest.fixture(autouse=True)
def empty_board() -> Iterator[None]:
    TICKETS.clear()
    yield
    TICKETS.clear()


def clock(call_id: str) -> ToolCall:
    return ToolCall(call_id, "get_current_time", {})


class Run:
    def __init__(self, *replies: Any, model: FakeProvider | None = None) -> None:
        self.id = f"run-{uuid.uuid4().hex[:8]}"
        self.tenant = uuid.uuid4()
        self.ctx = cast(ToolContext, Context(self.tenant))
        self.model = model or FakeProvider(tool_replies=list(replies))

    async def start(self, limits: AgentLimits | None = None) -> list[AgentEvent]:
        stream = stream_start(
            self.id, self.model, "?", AGENT_TOOLS, self.ctx,
            system="s", prices=PRICES, limits=limits,
        )  # fmt: skip
        return [event async for event in stream]

    async def answer(self, approved: bool) -> list[AgentEvent]:
        stream = stream_resume(
            self.id, approved, self.model, AGENT_TOOLS, self.ctx,
            prices=PRICES, seconds_left=30.0,
        )  # fmt: skip
        return [event async for event in stream]


def names(events: list[AgentEvent]) -> list[str]:
    return [event.name for event in events]


async def test_each_step_is_reported_in_order() -> None:
    run = Run(asks(clock("c1")), asks(clock("c2"), text="Once more."), says("Done."))

    events = await run.start()

    assert names(events) == ["start", "model", "tool_result", "model", "tool_result", "done"]
    assert events[0].data == {"run_id": run.id}
    assert events[1].data["step"] == 1
    assert events[1].data["calls"] == [{"id": "c1", "tool": "get_current_time", "arguments": {}}]
    assert events[1].data["thought"] is None
    assert events[3].data["thought"] == "Once more."
    assert events[2].data["ok"] is True and events[2].data["chars"] > 0
    assert events[-1].data["answer"] == "Done." and events[-1].data["stop_reason"] == "answered"
    forget_run(run.id)


async def test_only_the_last_event_carries_the_outcome() -> None:
    run = Run(asks(clock("c1")), says("Done."))

    events = await run.start()

    assert [event.outcome for event in events[:-1]] == [None] * (len(events) - 1)
    assert events[-1].outcome is not None and events[-1].outcome.status == "done"
    forget_run(run.id)


async def test_a_risky_call_ends_the_stream_with_a_wait() -> None:
    run = Run(asks(ToolCall("t1", "create_ticket", TICKET)), says("Made."))

    events = await run.start()

    assert names(events) == ["start", "model", "waiting_for_approval"]
    assert events[-1].data["pending"] == [
        {"id": "t1", "tool": "create_ticket", "arguments": TICKET}
    ]
    assert events[-1].outcome is not None and events[-1].outcome.seconds_left > 0
    assert TICKETS.of(run.tenant) == []
    forget_run(run.id)


@pytest.mark.parametrize("approved", [True, False])
async def test_the_rest_of_the_run_is_reported_after_the_answer(approved: bool) -> None:
    run = Run(asks(ToolCall("t1", "create_ticket", TICKET)), says("End."))
    await run.start()

    events = await run.answer(approved)

    assert names(events) == ["start", "decision", "tool_result", "done"]
    assert events[1].data["calls"] == [{"id": "t1", "approved": approved}]
    assert events[2].data["tool"] == "create_ticket" and events[2].data["ok"] is approved
    assert (len(TICKETS.of(run.tenant)) == 1) is approved
    forget_run(run.id)


async def test_a_resumed_run_does_not_report_old_results_again() -> None:
    run = Run(asks(clock("c1")), asks(ToolCall("t1", "create_ticket", TICKET)), says("End."))
    first = await run.start()

    second = await run.answer(True)

    assert [e.data["tool"] for e in first if e.name == "tool_result"] == ["get_current_time"]
    assert [e.data["tool"] for e in second if e.name == "tool_result"] == ["create_ticket"]
    forget_run(run.id)


async def test_what_a_tool_returned_is_not_in_any_event() -> None:
    run = Run(asks(clock("c1")), says("Done."))

    events = await run.start()

    everything = json.dumps([event.data for event in events])
    assert "weekday" not in everything  # the clock's result stays out; only its size is sent
    forget_run(run.id)


async def test_a_stop_by_a_limit_ends_with_done_and_says_why() -> None:
    run = Run(asks(clock("c1")), asks(clock("c2")), says("x"))

    events = await run.start(limits=AgentLimits(max_steps=1))

    assert events[-1].name == "done" and events[-1].data["stop_reason"] == "step_limit"
    forget_run(run.id)


async def test_events_arrive_one_by_one_while_the_run_goes_on() -> None:
    """The first step is received before the model is asked again."""

    run = Run(asks(clock("c1")), says("Done."))
    stream = stream_start(run.id, run.model, "?", AGENT_TOOLS, run.ctx, system="s", prices=PRICES)

    received = [(await anext(stream)).name, (await anext(stream)).name]
    calls_so_far = len(run.model.generated)
    await stream.aclose()

    assert received == ["start", "model"] and calls_so_far == 1
    forget_run(run.id)


async def test_a_stream_that_is_closed_stops_asking_the_model() -> None:
    asked: list[LLMRequest] = []

    class Counting(FakeProvider):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            asked.append(request)
            return await super().generate(request)

    run = Run(model=Counting(tool_replies=[asks(clock("c1")), says("Done.")]))
    stream = stream_start(run.id, run.model, "?", AGENT_TOOLS, run.ctx, system="s", prices=PRICES)
    await anext(stream)
    await anext(stream)

    await stream.aclose()  # the client went away

    assert len(asked) == 1
    forget_run(run.id)


async def test_an_answer_for_a_run_that_is_not_waiting_is_refused() -> None:
    run = Run()

    with pytest.raises(RunNotWaitingError):
        await run.answer(True)