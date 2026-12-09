"""The Day 18 agent of agent.py, rebuilt as a LangGraph graph (task 4).

Same flow, same limits, same messages to the model, same result type. Only the orchestration
differs: the steps are nodes, and "what comes next" is an edge.

    START -> model --(tool calls, no stop)--> tools --(no stop)--> model ...
                 \\--(answer or a stop)--> END      \\--(a stop)--> END

The model client is NOT a LangChain model object: the nodes call my own `LLMClient`, so retry,
fallback, cost logging and the limits stay as they are, and LangGraph adds no prompt and no call.
The helpers (limits, messages, repeat count, result type) are those of agent.py.

Every limit is checked inside a node, and a node that is stopped RETURNS: the state it holds is
kept, so a stopped run still reports what it did. (A timeout around the whole graph would lose
the state, because `ainvoke` raises instead of returning it.)
"""

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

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
    Usage,
)
from ai_service.services.tools.loop import MAX_CALLS_PER_ROUND
from ai_service.services.tools.registry import MAX_LOGGED_CHARACTERS, ToolSet

logger = logging.getLogger("ai_service.agent")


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
            return update | {"answer": response.text or NO_ANSWER, "stop_reason": "answered"}
        if response.text:  # the model summed up what it found
            return update | {"answer": response.text, "stop_reason": "step_limit"}
        return update | {"stop_reason": "step_limit"}

    run = _as_run(state)
    if _repeats(run, response.tool_calls, limits.max_repeats):
        return update | {"stop_reason": "repeated_call"}
    return update | {"seen": run.seen, "steps": state["steps"] + 1, "response": response}


async def tools_node(state: AgentState, runtime: Runtime[AgentDeps]) -> AgentState:
    deps = runtime.context
    response = state["response"]
    assert response is not None
    calls = response.tool_calls
    try:
        async with asyncio.timeout_at(deps.deadline):
            results = await asyncio.gather(
                *(
                    _act(deps.tools, call, deps.ctx, allowed=number < MAX_CALLS_PER_ROUND)
                    for number, call in enumerate(calls)
                )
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
    return END if "stop_reason" in state else "tools"


def after_tools(state: AgentState) -> str:
    return END if "stop_reason" in state else "model"


def build_agent_graph() -> Any:
    """Compile the graph once; pass `AgentDeps` as the run's context on every call."""
    # pyrefly: ignore[bad-specialization]
    graph = StateGraph(AgentState, context_schema=AgentDeps)
    graph.add_node("model", model)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["tools", END])
    graph.add_conditional_edges("tools", after_tools, ["model", END])
    return graph.compile()


AGENT_GRAPH = build_agent_graph()


def result_from_state(state: AgentState, context: CallContext) -> AgentResult:
    run = _as_run(state)
    reason = state["stop_reason"]
    if "answer" in state:
        return run.result(state["answer"], reason)
    return _log_stop(run.stopped(reason), context)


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
    """The same call as `run_agent`: a drop-in replacement."""
    limits = limits or AgentLimits()
    context = context or CallContext(feature="agent")
    messages = [ChatMessage("system", system), ChatMessage("user", question)]
    deps = AgentDeps(
        client=client,
        tools=tools,
        ctx=ctx,
        request=LLMRequest(messages, tools=tuple(tools.schemas()), context=context),
        prices=prices,
        limits=limits,
        deadline=asyncio.get_running_loop().time() + limits.max_seconds,
        context=context,
    )
    start: AgentState = {
        "messages": messages,
        "actions": [],
        "steps": 0,
        "model_calls": 0,
        "usage": None,
        "cost": Decimal(0),
        "seen": {},
        "response": None,
    }
    # a step is two supersteps (model, tools): leave room, so the step limit comes first
    config = {"recursion_limit": 2 * limits.max_steps + 10}
    final = await AGENT_GRAPH.ainvoke(start, config=config, context=deps)
    return result_from_state(final, context)