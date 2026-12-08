"""A ReAct agent written by hand (Day 18, task 1).

    act       the model replies with tool calls, or with the answer
    observe   we run the calls and add the results to the history
    repeat    until it answers, or the steps run out

The Day 16 loop does almost the same. Here every action is also recorded, so that a run can be
read, tested and measured. A "step" is one reply of the model that asks for tools.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, replace
from typing import Any, Literal

from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    LLMClient,
    LLMRequest,
    ToolCall,
    Usage,
)
from ai_service.services.tools.loop import MAX_CALLS_PER_ROUND
from ai_service.services.tools.registry import MAX_LOGGED_CHARACTERS, ToolResult, ToolSet

logger = logging.getLogger("ai_service.agent")

NO_ANSWER = "I could not finish this task with the tools available."
StopReason = Literal["answered", "step_limit"]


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


async def run_agent(
    client: LLMClient,
    question: str,
    tools: ToolSet,
    ctx: object,
    *,
    system: str,
    max_steps: int = 6,
    context: CallContext | None = None,
) -> AgentResult:
    """Raises LLMError if a model call fails. A failing tool does not raise: the model is told."""
    context = context or CallContext(feature="agent")
    messages = [ChatMessage("system", system), ChatMessage("user", question)]
    request = LLMRequest(messages, tools=tuple(tools.schemas()), context=context)
    actions: list[AgentAction] = []
    usage: Usage | None = None
    steps = 0

    while True:
        may_act = steps < max_steps
        response = await client.generate(
            replace(request, messages=list(messages), allow_tool_calls=may_act)
        )
        if response.usage:
            usage = response.usage if usage is None else usage + response.usage

        if not response.tool_calls or not may_act:
            return AgentResult(
                answer=response.text or NO_ANSWER,
                stop_reason="answered" if may_act else "step_limit",
                actions=tuple(actions),
                steps=steps,
                model_calls=steps + 1,
                usage=usage,
            )

        steps += 1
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
            actions.append(
                AgentAction(steps, response.text, call.name, call.arguments, result.ok, observation)
            )
            logger.info(
                "agent action",
                extra={
                    "request_id": context.request_id,
                    "tenant_id": context.tenant_id,
                    "agent_step": steps,
                    "tool": call.name[:MAX_LOGGED_CHARACTERS],
                    "tool_arguments": tools.describe_arguments(call.name, call.arguments),
                    "tool_status": "ok" if result.ok else "error",
                    "result_chars": len(observation),
                },
            )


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
