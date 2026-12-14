"""The tool-calling loop (Day 16, task 3).

    ask the model, offering the tools
      text                -> done
      tool calls          -> run them together, add the results, ask again
    after `max_rounds` rounds of tools, the model is asked once more and must answer in text

The model only asks. This code decides what runs, and how often.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, replace

from ai_service.core.tracing import get_tracer
from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    Finish,
    LLMClient,
    LLMRequest,
    LLMResponse,
    StreamEvent,
    StreamStart,
    TextDelta,
    ToolCall,
    Usage,
)
from ai_service.services.tools.registry import MAX_LOGGED_CHARACTERS, ToolResult, ToolSet

logger = logging.getLogger("ai_service.tools")

MAX_CALLS_PER_ROUND = 5
MAX_ROUNDS_REACHED = "max_rounds"
NO_ANSWER = "I could not finish this answer with the tools available. Please try asking again."


@dataclass(frozen=True)
class ToolLoopResult:
    text: str
    stop_reason: str | None
    usage: Usage | None  # all model calls added up; None if the provider never said
    model: str
    backend: str
    rounds: int  # rounds in which tools were run
    tools_used: tuple[str, ...]  # one name per call that was run, in order


async def run_tool_loop(
    client: LLMClient,
    request: LLMRequest,
    registry: ToolSet,
    ctx: object,
    *,
    max_rounds: int,
    fit: Callable[[list[ChatMessage]], list[ChatMessage]] | None = None,
) -> ToolLoopResult:
    """Raises LLMError if a model call fails. A failing tool does not raise: the model is told."""
    messages = list(request.messages)
    schemas = tuple(registry.schemas())
    usage: Usage | None = None
    tools_used: list[str] = []
    rounds = 0

    while True:
        may_call = rounds < max_rounds
        response = await client.generate(
            replace(
                request,
                # what is sent may be shortened (Day 20); the full results stay in `messages`
                messages=fit(list(messages)) if fit else list(messages),
                tools=schemas,
                allow_tool_calls=may_call,
            )
        )
        if response.usage:
            usage = response.usage if usage is None else usage + response.usage
        _log_decision(registry, request.context, response, round_number=rounds, may_call=may_call)

        if not response.tool_calls or not may_call:
            # a model that still asks for tools when told not to gets no more of them
            ignored = bool(response.tool_calls)
            return ToolLoopResult(
                text=response.text or NO_ANSWER,
                stop_reason=MAX_ROUNDS_REACHED if ignored else response.stop_reason,
                usage=usage,
                model=response.model,
                backend=response.backend,
                rounds=rounds,
                tools_used=tuple(tools_used),
            )

        rounds += 1
        calls = response.tool_calls
        messages.append(ChatMessage("assistant", response.text, tool_calls=calls))
        results = await asyncio.gather(
            *(
                _run(
                    registry,
                    call,
                    ctx,
                    request.context,
                    round_number=rounds,
                    allowed=number < MAX_CALLS_PER_ROUND,
                )
                for number, call in enumerate(calls)
            )
        )
        # every call needs an answer under its own id, in the order the model asked
        for call, result in zip(calls, results, strict=True):
            messages.append(
                ChatMessage("tool", _as_text(result), tool_call_id=call.id, is_error=not result.ok)
            )
        tools_used.extend(call.name for call in calls[:MAX_CALLS_PER_ROUND])


async def _run(
    registry: ToolSet,
    call: ToolCall,
    ctx: object,
    context: CallContext,
    *,
    round_number: int,
    allowed: bool,
) -> ToolResult:
    """Run one call and record it: which tool, its arguments, how big the result, how long."""
    name = call.name[:MAX_LOGGED_CHARACTERS]
    arguments = registry.describe_arguments(call.name, call.arguments)
    started = time.perf_counter()
    with get_tracer().span(f"tool:{name}", as_type="tool", input=arguments) as span:
        result = await _decide(registry, call, ctx, allowed=allowed)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        measured: dict[str, object] = {
            "tool_status": "ok" if result.ok else "error",
            "result_chars": len(_as_text(result)),
        }
        span.update(metadata=measured)
    logger.info(
        "tool call",
        extra={
            **_who(context),
            **measured,
            "tool": name,
            "tool_arguments": arguments,
            "tool_call_id": call.id[: MAX_LOGGED_CHARACTERS * 2],
            "tool_round": round_number,
            "tool_error": result.error[: MAX_LOGGED_CHARACTERS * 2] if result.error else None,
            "latency_ms": latency_ms,
        },
    )
    return result


def _who(context: CallContext) -> dict[str, object]:
    return {
        "request_id": context.request_id,
        "tenant_id": context.tenant_id,
        "user_id": context.user_id,
    }


def _log_decision(
    registry: ToolSet,
    context: CallContext,
    response: LLMResponse,
    *,
    round_number: int,
    may_call: bool,
) -> None:
    """What the model chose after one reply: to answer, or which tools to ask for."""
    asked = [call.name[:MAX_LOGGED_CHARACTERS] for call in response.tool_calls]
    if not asked:
        decision = "answer"
    elif may_call:
        decision = "tools"
    else:
        decision = "refused_round_limit"
    logger.info(
        "tool decision",
        extra={
            **_who(context),
            "decision": decision,
            "tools_asked": asked,
            "tools_offered": len(registry.names()),
            "tool_round": round_number,
            "model": response.model,
        },
    )


async def _decide(registry: ToolSet, call: ToolCall, ctx: object, *, allowed: bool) -> ToolResult:
    """Whether a call runs at all."""
    if not allowed:
        return ToolResult(
            ok=False,
            error="too many calls at once",
            hint=f"ask for at most {MAX_CALLS_PER_ROUND} tools in one round",
        )
    if call.arguments is None:
        return ToolResult(ok=False, error="invalid arguments", hint="send one JSON object")
    return await registry.execute(call.name, call.arguments, ctx)


def _as_text(result: ToolResult) -> str:
    body = {"result": result.result} if result.ok else {"error": result.error, "hint": result.hint}
    return json.dumps(body, ensure_ascii=False, default=str)


async def replay(outcome: ToolLoopResult) -> AsyncGenerator[StreamEvent]:
    """The finished answer in the shape of a stream, so /chat treats it like any other.

    The simplest first version: tool rounds are not streamed, the answer arrives in one piece.
    """
    yield StreamStart(outcome.model, outcome.backend)
    yield TextDelta(outcome.text)
    yield Finish(outcome.stop_reason, outcome.usage)
