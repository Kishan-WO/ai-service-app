"""The steps of an agent run as a stream of events (Day 18, task 6).

The graph of agent_graph.py can report what each node changed (`stream_mode="updates"`). This
module turns those changes into events a person can read while the run is going on:

    start                 the run began (its id)
    model                 the model asked for tools: which ones, with what arguments
    decision              the answer of a person to a call that waited
    tool_result           a tool ran: which one, did it work, how big was its result
    waiting_for_approval  a tool needs a person: what will run if the answer is yes   (the end)
    done                  the answer, why the run stopped, and what it cost            (the end)

The last event carries `outcome`, the same RunOutcome that the plain routes use, so the caller
can keep the run in its store. The text of a tool result is never in an event, only its size: a
stream shows the path of the run, not what the documents said.
"""

from collections.abc import AsyncGenerator, Mapping
from dataclasses import dataclass
from typing import Any

from langgraph.types import Command

from ai_service.core.config import ModelPrice
from ai_service.services.agent import AgentLimits
from ai_service.services.agent_graph import (
    APPROVAL_GRAPH,
    AgentDeps,
    RunNotWaitingError,
    RunOutcome,
    _config,
    _make_deps,
    _outcome,
    _start_state,
)
from ai_service.services.llm_types import CallContext, LLMClient
from ai_service.services.tools.registry import ToolSet

MAX_THOUGHT_CHARACTERS = 300


@dataclass(frozen=True)
class AgentEvent:
    name: str
    data: dict[str, Any]
    outcome: RunOutcome | None = None  # only on the last event of a stream


def _events_of(node: str, change: Mapping[str, Any], shown: int) -> tuple[list[AgentEvent], int]:
    """The events of one node's change, and how many actions have been reported after it."""
    if node == "model" and change.get("response") is not None:
        response = change["response"]
        data = {
            "step": change["steps"],
            "thought": response.text[:MAX_THOUGHT_CHARACTERS] or None,
            "calls": [
                {"id": c.id, "tool": c.name, "arguments": c.arguments} for c in response.tool_calls
            ],
        }
        return [AgentEvent("model", data)], shown
    if node == "approval" and change.get("decisions"):
        calls = [{"id": key, "approved": yes} for key, yes in change["decisions"].items()]
        return [AgentEvent("decision", {"calls": calls})], shown
    if node == "tools" and "actions" in change:
        events = [
            AgentEvent(
                "tool_result",
                {"step": a.step, "tool": a.tool, "ok": a.ok, "chars": len(a.observation)},
            )
            for a in change["actions"][shown:]  # the list holds the whole run: only the new ones
        ]
        return events, len(change["actions"])
    return [], shown


def _last_event(outcome: RunOutcome) -> AgentEvent:
    if outcome.status == "waiting_for_approval":
        pending = [{"id": p.id, "tool": p.tool, "arguments": p.arguments} for p in outcome.pending]
        return AgentEvent("waiting_for_approval", {"pending": pending}, outcome)
    result = outcome.result
    assert result is not None
    data = {
        "answer": result.answer,
        "stop_reason": result.stop_reason,
        "steps": result.steps,
        "model_calls": result.model_calls,
        "cost_usd": str(result.cost_usd) if result.cost_usd is not None else None,
    }
    return AgentEvent("done", data, outcome)


async def _stream(
    run_id: str, graph_input: Any, config: Any, deps: AgentDeps
) -> AsyncGenerator[AgentEvent]:
    yield AgentEvent("start", {"run_id": run_id})
    before = await APPROVAL_GRAPH.aget_state(config)
    shown = len(before.values.get("actions", []))  # a resumed run has already reported some

    async for update in APPROVAL_GRAPH.astream(
        graph_input, config=config, context=deps, stream_mode="updates"
    ):
        for node, change in update.items():
            if node == "__interrupt__":  # the last event says it, from the saved state
                continue
            events, shown = _events_of(node, change or {}, shown)
            for event in events:
                yield event

    saved = await APPROVAL_GRAPH.aget_state(config)
    yield _last_event(await _outcome(run_id, saved.values, deps))


async def stream_start(
    run_id: str,
    client: LLMClient,
    question: str,
    tools: ToolSet,
    ctx: object,
    *,
    system: str,
    prices: Mapping[str, ModelPrice],
    limits: AgentLimits | None = None,
    context: CallContext | None = None,
) -> AsyncGenerator[AgentEvent]:
    """Start a run and report each step as it happens."""
    limits = limits or AgentLimits()
    context = context or CallContext(feature="agent")
    deps = _make_deps(
        client, tools, ctx, prices, limits, context, seconds=limits.max_seconds, can_pause=True
    )
    start = _start_state(system, question)
    async for event in _stream(run_id, start, _config(run_id, limits), deps):
        yield event


async def stream_resume(
    run_id: str,
    approved: bool,
    client: LLMClient,
    tools: ToolSet,
    ctx: object,
    *,
    prices: Mapping[str, ModelPrice],
    seconds_left: float,
    limits: AgentLimits | None = None,
    context: CallContext | None = None,
) -> AsyncGenerator[AgentEvent]:
    """Bring the answer of a person to a waiting run, and report the rest of it."""
    limits = limits or AgentLimits()
    context = context or CallContext(feature="agent")
    config = _config(run_id, limits)
    if not (await APPROVAL_GRAPH.aget_state(config)).next:
        raise RunNotWaitingError(run_id)
    deps = _make_deps(
        client, tools, ctx, prices, limits, context, seconds=seconds_left, can_pause=True
    )
    async for event in _stream(run_id, Command(resume={"approved": approved}), config, deps):
        yield event