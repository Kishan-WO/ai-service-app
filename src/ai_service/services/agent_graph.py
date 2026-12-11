"""The Day 18 agent of agent.py, rebuilt as a LangGraph graph (tasks 4 and 5).

Same flow, same limits, same messages to the model, same result type. Only the orchestration
differs: the steps are nodes, and "what comes next" is an edge.

    START -> model --(tool calls)--> approval --> tools --(no stop)--> model ...
                 \\--(answer or a stop)--> END           \\--(a stop)--> END

Every step passes the `approval` node. Most of the time it does nothing. When the model asks for a
tool that needs a person's approval, the graph PAUSES there: LangGraph saves the state, and the run
waits until `resume_agent_run` brings the answer. A tool that needs approval is never run without
a yes, and a run that cannot pause refuses it (fail closed).

The model client is NOT a LangChain model object: the nodes call my own `LLMClient`, so retry,
fallback, cost logging and the limits stay as they are, and LangGraph adds no prompt and no call.
The helpers (limits, messages, repeat count, result type) are those of agent.py.

Every limit is checked inside a node, and a node that is stopped RETURNS: the state it holds is
kept, so a stopped run still reports what it did. (A timeout around the whole graph would lose
the state, because `ainvoke` raises instead of returning it.) The time of a pause does not count:
the run keeps the seconds it had left, and gets them back when it resumes.
"""

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt

from ai_service.core.config import ModelPrice
from ai_service.services.agent import (
    NO_ANSWER,
    AgentAction,
    AgentLimits,
    AgentResult,
    StopReason,
    _act,
    _log_stop,
    _observe,
    _repeats,
    _Run,
)
from ai_service.services.llm_cost import compute_cost
from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRequest,
    LLMResponse,
    ToolCall,
    Usage,
)
from ai_service.services.tools.loop import MAX_CALLS_PER_ROUND
from ai_service.services.tools.registry import MAX_LOGGED_CHARACTERS, ToolResult, ToolSet

logger = logging.getLogger("ai_service.agent")

NOT_APPROVED = ToolResult(
    ok=False,
    error="not approved",
    hint="the user did not approve this action: do not try it again, and tell the user",
)


def _never(name: str) -> bool:
    return False


class AgentState(TypedDict, total=False):
    """Everything the run knows. Each node returns only the keys it changes."""

    messages: list[ChatMessage]
    actions: list[AgentAction]
    steps: int
    model_calls: int
    usage: Usage | None
    cost: Decimal | None  # None as soon as one call could not be priced
    seen: dict[tuple[str, str], int]
    response: LLMResponse | None  # the model's last reply, when it asked for tools
    decisions: dict[str, bool]  # call id -> approved, for the calls that needed a person
    answer: str
    stop_reason: StopReason


@dataclass(frozen=True)
class AgentDeps:
    """What the nodes need besides the state: passed per run, so one compiled graph serves all."""

    client: LLMClient
    tools: ToolSet
    ctx: object  # for the tools: tenant, database, ...
    request: LLMRequest
    prices: Mapping[str, ModelPrice]
    limits: AgentLimits
    deadline: float  # event-loop time at which the run must be over
    context: CallContext
    needs_approval: Callable[[str], bool] = _never
    can_pause: bool = False  # False: a tool that needs approval is refused, not waited for


def _as_run(state: AgentState) -> _Run:
    """The state as the plain agent's record, to reuse its messages and its repeat count."""
    return _Run(
        actions=list(state["actions"]),
        usage=state["usage"],
        cost=state["cost"],
        steps=state["steps"],
        model_calls=state["model_calls"],
        seen=dict(state["seen"]),
    )


async def model(state: AgentState, runtime: Runtime[AgentDeps]) -> AgentState:
    deps = runtime.context
    limits = deps.limits
    if limits.max_cost_usd is not None:
        if state["cost"] is None:  # a limit that cannot be measured is no limit
            return {"stop_reason": "cost_unknown"}
        if state["cost"] >= limits.max_cost_usd:
            return {"stop_reason": "cost_limit"}

    may_act = state["steps"] < limits.max_steps
    try:
        async with asyncio.timeout_at(deps.deadline):
            response = await deps.client.generate(
                replace(deps.request, messages=list(state["messages"]), allow_tool_calls=may_act)
            )
    except TimeoutError:
        return {"stop_reason": "time_limit"}
    except LLMError as exc:
        logger.warning("agent model call failed: %s", exc.kind)
        return {"stop_reason": "model_error"}

    usage = state["usage"]
    if response.usage:
        usage = response.usage if usage is None else usage + response.usage
    price = compute_cost(response.usage, deps.prices.get(response.model))
    cost = None if price is None or state["cost"] is None else state["cost"] + price
    update: AgentState = {"usage": usage, "cost": cost, "model_calls": state["model_calls"] + 1}

    if not response.tool_calls or not may_act:
        if may_act:
            update["answer"] = response.text or NO_ANSWER
            update["stop_reason"] = "answered"
        else:
            update["stop_reason"] = "step_limit"
            if response.text:  # the model summed up what it found
                update["answer"] = response.text
        return update

    run = _as_run(state)
    if _repeats(run, response.tool_calls, limits.max_repeats):
        update["stop_reason"] = "repeated_call"
        return update
    update["seen"] = run.seen
    update["steps"] = state["steps"] + 1
    update["response"] = response
    return update


async def approval(state: AgentState, runtime: Runtime[AgentDeps]) -> AgentState:
    """The gate. Calls to tools that need a person wait here for a yes or a no.

    LangGraph runs this node again from its first line when the run resumes, so everything before
    `interrupt` must give the same result twice. It only reads the state.
    """
    deps = runtime.context
    response = state["response"]
    assert response is not None
    pending = [call for call in response.tool_calls if deps.needs_approval(call.name)]
    if not pending:
        return {}
    if not deps.can_pause:  # nobody can answer: the safe choice is no
        return {"decisions": {call.id: False for call in pending}}
    answer = interrupt(
        {"calls": [{"id": c.id, "tool": c.name, "arguments": c.arguments} for c in pending]}
    )
    approved = isinstance(answer, dict) and answer.get("approved") is True  # only a clear yes
    return {"decisions": {call.id: approved for call in pending}}


async def _run_call(deps: AgentDeps, state: AgentState, call: ToolCall, number: int) -> ToolResult:
    """Run one call, unless it needs a person and did not get a yes."""
    if deps.needs_approval(call.name) and not state.get("decisions", {}).get(call.id, False):
        return NOT_APPROVED
    return await _act(deps.tools, call, deps.ctx, allowed=number < MAX_CALLS_PER_ROUND)


async def tools_node(state: AgentState, runtime: Runtime[AgentDeps]) -> AgentState:
    deps = runtime.context
    response = state["response"]
    assert response is not None
    calls = response.tool_calls
    try:
        async with asyncio.timeout_at(deps.deadline):
            results = await asyncio.gather(
                *(_run_call(deps, state, call, number) for number, call in enumerate(calls))
            )
    except TimeoutError:
        return {"stop_reason": "time_limit", "response": None}

    messages = [*state["messages"], ChatMessage("assistant", response.text, tool_calls=calls)]
    actions = list(state["actions"])
    # every call needs an answer under its own id, in the order the model asked
    for call, result in zip(calls, results, strict=True):
        observation = _observe(result)
        messages.append(
            ChatMessage("tool", observation, tool_call_id=call.id, is_error=not result.ok)
        )
        actions.append(
            AgentAction(
                state["steps"], response.text, call.name, call.arguments, result.ok, observation
            )
        )
        logger.info(
            "agent action",
            extra={
                "request_id": deps.context.request_id,
                "tenant_id": deps.context.tenant_id,
                "agent_step": state["steps"],
                "tool": call.name[:MAX_LOGGED_CHARACTERS],
                "tool_arguments": deps.tools.describe_arguments(call.name, call.arguments),
                "tool_status": "ok" if result.ok else "error",
                "result_chars": len(observation),
            },
        )
    return {"messages": messages, "actions": actions, "response": None}


def after_model(state: AgentState) -> str:
    return END if "stop_reason" in state else "approval"


def after_tools(state: AgentState) -> str:
    return END if "stop_reason" in state else "model"


def build_agent_graph(checkpointer: Any = None) -> Any:
    """Compile the graph once; pass `AgentDeps` as the run's context on every call.

    Only a graph with a checkpointer can pause: LangGraph needs somewhere to save the state.
    """
    # pyrefly: ignore[bad-specialization]
    graph = StateGraph(AgentState, context_schema=AgentDeps)
    graph.add_node("model", model)
    graph.add_node("approval", approval)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["approval", END])
    graph.add_edge("approval", "tools")
    graph.add_conditional_edges("tools", after_tools, ["model", END])
    return graph.compile(checkpointer=checkpointer)


# the types that go into a saved state; LangGraph refuses to load any other class from it
STATE_TYPES = [
    ("ai_service.services.llm_types", name)
    for name in ("ChatMessage", "ToolCall", "Usage", "LLMResponse")
] + [("ai_service.services.agent", "AgentAction")]

AGENT_GRAPH = build_agent_graph()  # cannot pause: a risky tool is refused
# In memory until the API starts and calls `use_checkpointer` with a database one.
SAVER: BaseCheckpointSaver[str] = InMemorySaver(
    serde=JsonPlusSerializer(allowed_msgpack_modules=STATE_TYPES)
)
APPROVAL_GRAPH = build_agent_graph(SAVER)  # can pause: the state is saved


def use_checkpointer(saver: BaseCheckpointSaver[str]) -> None:
    """Save the state of runs that can pause with `saver` from now on."""
    global SAVER
    SAVER = saver
    APPROVAL_GRAPH.checkpointer = saver


def result_from_state(state: AgentState, context: CallContext) -> AgentResult:
    run = _as_run(state)
    reason = state["stop_reason"]
    if "answer" in state:
        return run.result(state["answer"], reason)
    return _log_stop(run.stopped(reason), context)


def _make_deps(
    client: LLMClient,
    tools: ToolSet,
    ctx: object,
    prices: Mapping[str, ModelPrice],
    limits: AgentLimits,
    context: CallContext,
    *,
    seconds: float,
    can_pause: bool,
) -> AgentDeps:
    return AgentDeps(
        client=client,
        tools=tools,
        ctx=ctx,
        request=LLMRequest([], tools=tuple(tools.schemas()), context=context),
        prices=prices,
        limits=limits,
        deadline=asyncio.get_running_loop().time() + seconds,
        context=context,
        needs_approval=getattr(tools, "needs_approval", _never),
        can_pause=can_pause,
    )


def _start_state(system: str, question: str) -> AgentState:
    return {
        "messages": [ChatMessage("system", system), ChatMessage("user", question)],
        "actions": [],
        "steps": 0,
        "model_calls": 0,
        "usage": None,
        "cost": Decimal(0),
        "seen": {},
        "decisions": {},
        "response": None,
    }


def _config(run_id: str, limits: AgentLimits) -> Any:
    # a step is three supersteps (model, approval, tools): leave room, so the step limit comes first
    return {
        "configurable": {"thread_id": run_id},
        "recursion_limit": 3 * limits.max_steps + 10,
    }


async def run_agent_graph(
    client: LLMClient,
    question: str,
    tools: ToolSet,
    ctx: object,
    *,
    system: str,
    prices: Mapping[str, ModelPrice],
    limits: AgentLimits | None = None,
    context: CallContext | None = None,
) -> AgentResult:
    """The same call as `run_agent`: a drop-in replacement. It cannot wait for a person."""
    limits = limits or AgentLimits()
    context = context or CallContext(feature="agent")
    deps = _make_deps(
        client, tools, ctx, prices, limits, context, seconds=limits.max_seconds, can_pause=False
    )
    final = await AGENT_GRAPH.ainvoke(
        _start_state(system, question), config=_config("one-shot", limits), context=deps
    )
    return result_from_state(final, context)


# ---------- a run that can wait for a person


@dataclass(frozen=True)
class PendingCall:
    """A call that waits for a yes or a no: exactly what will run if the answer is yes."""

    id: str
    tool: str
    arguments: dict[str, Any] | None


@dataclass(frozen=True)
class RunOutcome:
    status: Literal["done", "waiting_for_approval"]
    result: AgentResult | None = None  # when done
    pending: tuple[PendingCall, ...] = ()  # when waiting
    seconds_left: float = 0.0  # when waiting: give it back to `resume_agent_run`


class RunNotWaitingError(Exception):
    """There is no run with this id that waits for an answer."""


async def _outcome(run_id: str, final: AgentState, deps: AgentDeps) -> RunOutcome:
    snapshot = await APPROVAL_GRAPH.aget_state({"configurable": {"thread_id": run_id}})
    if not snapshot.next:
        return RunOutcome("done", result=result_from_state(final, deps.context))
    asked = snapshot.tasks[0].interrupts[0].value["calls"]
    pending = tuple(PendingCall(c["id"], c["tool"], c["arguments"]) for c in asked)
    left = max(0.0, deps.deadline - asyncio.get_running_loop().time())
    return RunOutcome("waiting_for_approval", pending=pending, seconds_left=left)


async def start_agent_run(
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
) -> RunOutcome:
    """Run until the agent answers, is stopped, or asks for a tool that needs a person."""
    limits = limits or AgentLimits()
    context = context or CallContext(feature="agent")
    deps = _make_deps(
        client, tools, ctx, prices, limits, context, seconds=limits.max_seconds, can_pause=True
    )
    final = await APPROVAL_GRAPH.ainvoke(
        _start_state(system, question), config=_config(run_id, limits), context=deps
    )
    return await _outcome(run_id, final, deps)


async def resume_agent_run(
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
) -> RunOutcome:
    """Bring the answer of the person. It runs on with the seconds the run had left."""
    limits = limits or AgentLimits()
    context = context or CallContext(feature="agent")
    config = _config(run_id, limits)
    if not (await APPROVAL_GRAPH.aget_state(config)).next:
        raise RunNotWaitingError(run_id)
    deps = _make_deps(
        client, tools, ctx, prices, limits, context, seconds=seconds_left, can_pause=True
    )
    final = await APPROVAL_GRAPH.ainvoke(
        Command(resume={"approved": approved}), config=config, context=deps
    )
    return await _outcome(run_id, final, deps)


def forget_run(run_id: str) -> None:
    """Drop the saved state of a run that is over, or that nobody will answer."""
    SAVER.delete_thread(run_id)
