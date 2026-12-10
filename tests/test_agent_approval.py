"""The approval pause (Day 18, task 5, step 2): a risky tool never runs before a person says yes.

A scripted model asks for `create_ticket`. The tests look at the fake ticket system, at what the
model is told afterwards, and at the saved run.
"""

import asyncio
import json
import uuid
from collections.abc import Iterator
from typing import Any, cast

import pytest

from ai_service.core.config import ModelPrice
from ai_service.services.agent import AgentLimits
from ai_service.services.agent_graph import (
    RunNotWaitingError,
    forget_run,
    resume_agent_run,
    run_agent_graph,
    start_agent_run,
)
from ai_service.services.llm_types import ToolCall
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


def ask_for_a_ticket() -> ToolCall:
    return ToolCall("t1", "create_ticket", TICKET)


class Setup:
    """One run: the same model and context for the start and the answer."""

    def __init__(self, *replies: Any, limits: AgentLimits | None = None) -> None:
        self.tenant = uuid.uuid4()
        self.model = FakeProvider(tool_replies=list(replies))
        self.ctx = cast(ToolContext, Context(self.tenant))
        self.run_id = f"run-{uuid.uuid4().hex[:8]}"
        self.limits = limits

    async def start(self) -> Any:
        return await start_agent_run(
            self.run_id,
            self.model,
            "Make a ticket",
            AGENT_TOOLS,
            self.ctx,
            system="s",
            prices=PRICES,
            limits=self.limits,
        )

    async def answer(self, approved: bool, waiting: Any) -> Any:
        return await resume_agent_run(
            self.run_id,
            approved,
            self.model,
            AGENT_TOOLS,
            self.ctx,
            prices=PRICES,
            seconds_left=waiting.seconds_left,
            limits=self.limits,
        )

    def told(self) -> list[dict[str, Any]]:
        """What the model was given back, in its last request."""
        last = self.model.generated[-1]
        return [
            json.loads(m.content) | {"error_flag": m.is_error}
            for m in last.messages
            if m.role == "tool"
        ]


async def test_a_risky_call_waits_and_nothing_runs() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("Done."))

    waiting = await run.start()

    assert waiting.status == "waiting_for_approval"
    assert [(p.id, p.tool, p.arguments) for p in waiting.pending] == [
        ("t1", "create_ticket", TICKET)
    ]
    assert TICKETS.of(run.tenant) == []  # not before a yes
    assert len(run.model.generated) == 1  # the model is not asked again yet
    forget_run(run.run_id)


async def test_a_yes_runs_the_call_once_and_the_run_goes_on() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("Ticket made."))
    waiting = await run.start()

    done = await run.answer(True, waiting)

    assert done.status == "done" and done.result is not None
    assert done.result.answer == "Ticket made." and done.result.stop_reason == "answered"
    assert [t.title for t in TICKETS.of(run.tenant)] == ["Login is broken"]  # once
    assert run.told()[0]["result"]["title"] == "Login is broken"
    forget_run(run.run_id)


async def test_a_no_writes_nothing_and_the_model_is_told() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("I did not make it."))
    waiting = await run.start()

    done = await run.answer(False, waiting)

    assert done.status == "done" and done.result is not None
    assert TICKETS.of(run.tenant) == []
    told = run.told()[0]
    assert told["error"] == "not approved" and told["error_flag"] is True
    assert done.result.answer == "I did not make it."
    forget_run(run.run_id)


async def test_a_run_that_cannot_wait_refuses_the_risky_tool() -> None:
    tenant = uuid.uuid4()
    model = FakeProvider(tool_replies=[asks(ask_for_a_ticket()), says("Not possible.")])

    result = await run_agent_graph(
        model,
        "Make a ticket",
        AGENT_TOOLS,
        cast(ToolContext, Context(tenant)),
        system="s",
        prices=PRICES,
    )

    assert result.answer == "Not possible."
    assert TICKETS.of(tenant) == []  # fail closed: no one could say yes
    assert "not approved" in result.actions[0].observation


async def test_a_safe_call_in_the_same_step_follows_the_answer() -> None:
    clock = ToolCall("c1", "get_current_time", {})
    for approved in (True, False):
        run = Setup(asks(clock, ask_for_a_ticket()), says("Done."))
        waiting = await run.start()

        done = await run.answer(approved, waiting)

        told = run.told()
        assert "weekday" in told[0]["result"]  # the safe call ran either way
        assert (len(TICKETS.of(run.tenant)) == 1) is approved
        assert (told[1].get("error") == "not approved") is (not approved)
        assert done.status == "done"
        forget_run(run.run_id)
        TICKETS.clear()


async def test_an_answer_for_a_run_that_is_not_waiting_is_refused() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("Done."))
    waiting = await run.start()
    await run.answer(True, waiting)

    with pytest.raises(RunNotWaitingError):
        await run.answer(True, waiting)  # a second yes cannot make a second ticket
    assert len(TICKETS.of(run.tenant)) == 1

    other = Setup()
    with pytest.raises(RunNotWaitingError):
        await other.answer(True, waiting)  # a run that never existed
    forget_run(run.run_id)


async def test_forgetting_a_run_ends_the_wait() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("Done."))
    waiting = await run.start()

    forget_run(run.run_id)

    with pytest.raises(RunNotWaitingError):
        await run.answer(True, waiting)
    assert TICKETS.of(run.tenant) == []


async def test_the_time_of_the_wait_does_not_count() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("Done."), limits=AgentLimits(max_seconds=1.0))
    waiting = await run.start()
    assert 0.5 < waiting.seconds_left <= 1.0

    await asyncio.sleep(1.2)  # longer than the whole limit
    done = await run.answer(True, waiting)

    assert done.result is not None and done.result.stop_reason == "answered"
    forget_run(run.run_id)


async def test_a_run_with_no_seconds_left_stops_when_it_resumes() -> None:
    run = Setup(asks(ask_for_a_ticket()), says("Done."))
    waiting = await run.start()

    done = await resume_agent_run(
        run.run_id, True, run.model, AGENT_TOOLS, run.ctx, prices=PRICES, seconds_left=0.0
    )

    assert done.result is not None and done.result.stop_reason == "time_limit"
    forget_run(run.run_id)
    assert waiting.status == "waiting_for_approval"


async def test_the_limits_still_count_across_the_pause() -> None:
    run = Setup(
        asks(ask_for_a_ticket()),
        asks(ToolCall("t2", "get_current_time", {})),
        says("x"),
        limits=AgentLimits(max_steps=1),
    )
    waiting = await run.start()

    done = await run.answer(True, waiting)

    assert done.result is not None and done.result.stop_reason == "step_limit"
    assert done.result.steps == 1  # the step before the pause was counted
    forget_run(run.run_id)