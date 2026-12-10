"""A ReAct agent written by hand (Day 18, tasks 1 and 2).

    act       the model replies with tool calls, or with the answer
    observe   we run the calls and add the results to the history
    repeat    until it answers, or one of the limits stops it

The Day 16 loop does almost the same. Here every action is also recorded, and the run is
limited by steps, cost, time and repeated calls. The limits are checked by this code, not asked
of the model. A run that is stopped still returns what it did, never an error page.
"""

import asyncio
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, Literal

from ai_service.core.config import ModelPrice
from ai_service.services.llm_cost import compute_cost
from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRequest,
    ToolCall,
    Usage,
)
from ai_service.services.tools.loop import MAX_CALLS_PER_ROUND
from ai_service.services.tools.registry import MAX_LOGGED_CHARACTERS, ToolResult, ToolSet

logger = logging.getLogger("ai_service.agent")

NO_ANSWER = "I could not finish this task with the tools available."
StopReason = Literal[
    "answered",
    "step_limit",
    "time_limit",
    "cost_limit",
    "cost_unknown",
    "repeated_call",
    "model_error",
]
# what the user is told when the run is stopped by the code (not by the model's own answer)
STOP_MESSAGES = {
    "step_limit": "I reached the step limit before I could finish.",
    "time_limit": "I ran out of time before I could finish.",
    "cost_limit": "I reached the cost limit before I could finish.",
    "cost_unknown": "I could not work out what this run costs, so I stopped.",
    "repeated_call": "I stopped because I kept asking for the same thing.",
    "model_error": "The model service failed, so I could not finish.",
}


@dataclass(frozen=True)
class AgentLimits:
    """Starting values, not measurements: task 3 shows what a normal run needs."""

    max_steps: int = 6
    max_seconds: float = 60.0
    max_cost_usd: Decimal | None = Decimal("0.05")  # None = no cost limit
    max_repeats: int = 3  # stop when one tool is asked this many times with the same arguments


@dataclass(frozen=True)
class AgentAction:
    """One tool call and what came back."""

    step: int
    thought: str  # text the model sent along with the call; often empty
    tool: str
    arguments: dict[str, Any] | None
    ok: bool
    observation: str  # exactly what the model was given back


@dataclass(frozen=True)
class AgentResult:
    answer: str
    stop_reason: StopReason
    actions: tuple[AgentAction, ...]
    steps: int
    model_calls: int
    usage: Usage | None  # all model calls added up
    cost_usd: Decimal | None  # None as soon as one call could not be priced


@dataclass
class _Run:
    """What has happened so far. It lives outside the loop so a stop can still report it."""

    actions: list[AgentAction] = field(default_factory=list)
    usage: Usage | None = None
    cost: Decimal | None = Decimal(0)
    steps: int = 0
    model_calls: int = 0
    seen: dict[tuple[str, str], int] = field(default_factory=dict)

    def result(self, answer: str, reason: StopReason) -> AgentResult:
        return AgentResult(
            answer,
            reason,
            tuple(self.actions),
            self.steps,
            self.model_calls,
            self.usage,
            self.cost,
        )

    def stopped(self, reason: StopReason) -> AgentResult:
        """A stop made by the code: say why, and say what was done so far."""
        used = [action.tool for action in self.actions]
        done = f" Tool calls so far: {', '.join(used)}." if used else " No tool was used."
        return self.result(STOP_MESSAGES[reason] + done, reason)


async def run_agent(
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
    """A failing model call or tool does not raise: the run stops, or the model is told."""
    run = _Run()
    limits = limits or AgentLimits()
    try:
        async with asyncio.timeout(limits.max_seconds):
            return await _run_agent(
                run, client, question, tools, ctx, system, prices, limits, context
            )
    except TimeoutError:
        return _log_stop(run.stopped("time_limit"), context)


async def _run_agent(
    run: _Run,
    client: LLMClient,
    question: str,
    tools: ToolSet,
    ctx: object,
    system: str,
    prices: Mapping[str, ModelPrice],
    limits: AgentLimits,
    context: CallContext | None,
) -> AgentResult:
    context = context or CallContext(feature="agent")
    messages = [ChatMessage("system", system), ChatMessage("user", question)]
    request = LLMRequest(messages, tools=tuple(tools.schemas()), context=context)

    while True:
        if limits.max_cost_usd is not None:
            if run.cost is None:  # a limit that cannot be measured is no limit
                return _log_stop(run.stopped("cost_unknown"), context)
            if run.cost >= limits.max_cost_usd:
                return _log_stop(run.stopped("cost_limit"), context)

        may_act = run.steps < limits.max_steps
        try:
            response = await client.generate(
                replace(request, messages=list(messages), allow_tool_calls=may_act)
            )
        except LLMError as exc:
            logger.warning("agent model call failed: %s", exc.kind)
            return _log_stop(run.stopped("model_error"), context)
        run.model_calls += 1
        if response.usage:
            run.usage = response.usage if run.usage is None else run.usage + response.usage
        price = compute_cost(response.usage, prices.get(response.model))
        run.cost = None if price is None or run.cost is None else run.cost + price

        if not response.tool_calls or not may_act:
            if may_act:
                return run.result(response.text or NO_ANSWER, "answered")
            if response.text:  # the model summed up what it found
                return run.result(response.text, "step_limit")
            return _log_stop(run.stopped("step_limit"), context)

        if _repeats(run, response.tool_calls, limits.max_repeats):
            return _log_stop(run.stopped("repeated_call"), context)

        run.steps += 1
        calls = response.tool_calls
        messages.append(ChatMessage("assistant", response.text, tool_calls=calls))
        results = await asyncio.gather(
            *(
                _act(tools, call, ctx, allowed=number < MAX_CALLS_PER_ROUND)
                for number, call in enumerate(calls)
            )
        )
        # every call needs an answer under its own id, in the order the model asked
        for call, result in zip(calls, results, strict=True):
            observation = _observe(result)
            messages.append(
                ChatMessage("tool", observation, tool_call_id=call.id, is_error=not result.ok)
            )
            run.actions.append(
                AgentAction(
                    run.steps, response.text, call.name, call.arguments, result.ok, observation
                )
            )
            logger.info(
                "agent action",
                extra={
                    "request_id": context.request_id,
                    "tenant_id": context.tenant_id,
                    "agent_step": run.steps,
                    "tool": call.name[:MAX_LOGGED_CHARACTERS],
                    "tool_arguments": tools.describe_arguments(call.name, call.arguments),
                    "tool_status": "ok" if result.ok else "error",
                    "result_chars": len(observation),
                },
            )


def _repeats(run: _Run, calls: tuple[ToolCall, ...], limit: int) -> bool:
    """Count each (tool, arguments) pair. `sort_keys` makes the same arguments in another order
    the same pair. It misses a query worded a little differently: the step limit covers that."""
    for call in calls:
        key = (call.name, json.dumps(call.arguments, sort_keys=True, default=str))
        run.seen[key] = run.seen.get(key, 0) + 1
        if run.seen[key] >= limit:
            return True
    return False


def _log_stop(result: AgentResult, context: CallContext | None) -> AgentResult:
    logger.warning(
        "agent stopped",
        extra={
            "request_id": context.request_id if context else None,
            "stop_reason": result.stop_reason,
            "agent_steps": result.steps,
            "model_calls": result.model_calls,
            "cost_usd": str(result.cost_usd) if result.cost_usd is not None else None,
        },
    )
    return result


async def _act(tools: ToolSet, call: ToolCall, ctx: object, *, allowed: bool) -> ToolResult:
    if not allowed:
        return ToolResult(
            ok=False,
            error="too many calls at once",
            hint=f"ask for at most {MAX_CALLS_PER_ROUND} tools in one step",
        )
    if call.arguments is None:
        return ToolResult(ok=False, error="invalid arguments", hint="send one JSON object")
    return await tools.execute(call.name, call.arguments, ctx)


def _observe(result: ToolResult) -> str:
    body = {"result": result.result} if result.ok else {"error": result.error, "hint": result.hint}
    return json.dumps(body, ensure_ascii=False, default=str)
