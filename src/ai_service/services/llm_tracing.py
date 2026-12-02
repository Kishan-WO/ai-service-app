"""The Langfuse span of one provider call (Day 15): the prompt, the answer, tokens, cost, time.

One span for each real call, so a retry or a fallback shows as one more span. Fails open, like
`core/tracing`: a problem here is logged once and never reaches the request.
"""

from datetime import UTC, datetime
from decimal import Decimal

from ai_service.core.tracing import OpenSpan, get_tracer, warn_once
from ai_service.services.llm_types import LLMRequest, Usage


def start_generation(*, backend: str, model: str, operation: str, request: LLMRequest) -> OpenSpan:
    tracer = get_tracer()
    if not tracer.enabled:
        return OpenSpan(None)
    try:
        context = request.context
        span = tracer.start(
            f"llm {operation}",
            as_type="generation",
            model=model,
            input=[{"role": m.role, "content": tracer.clip(m.content)} for m in request.messages],
            metadata={
                "backend": backend,
                "feature": context.feature,
                "prompt_name": context.prompt_name,
                "cache_system": request.cache_system,
                "max_tokens": request.max_tokens,
            },
            version=context.prompt_version,
        )
        span.meta = {"feature": context.feature, "operation": operation}
        return span
    except Exception:
        warn_once("start of a model span")
        return OpenSpan(None)


def end_generation(
    span: OpenSpan,
    *,
    status: str,
    model: str,
    error_type: str | None,
    stop_reason: str | None,
    usage: Usage | None,
    cost: Decimal | None,
    output: str | None,
    first_token_at: datetime | None = None,
) -> None:
    """Add what the call gave (or how it failed) and end the span."""
    try:
        fields: dict[str, object] = {
            "model": model,
            "metadata": {"status": status, "stop_reason": stop_reason},
        }
        if output is not None:
            fields["output"] = get_tracer().clip(output)
        if usage is not None:
            fields["usage_details"] = {
                "input": usage.input_tokens,
                "output": usage.output_tokens,
                "cache_read_input": usage.cache_read_tokens,
                "cache_write_input": usage.cache_write_tokens,
            }
        if cost is not None:
            fields["cost_details"] = {"total": float(cost)}
        if first_token_at is not None:
            fields["completion_start_time"] = first_token_at
        if status != "ok":
            # the kind of error only (rate_limited, timeout, ...): never its text
            fields["level"] = "ERROR" if error_type else "WARNING"
            fields["status_message"] = error_type or status
        span.update(**fields)
        _score_refusal(span, status, output)
    except Exception:
        warn_once("end of a model span")
    span.end()


def _score_refusal(span: OpenSpan, status: str, output: str | None) -> None:
    """A yes or no score `refusal` on each answer of /ask: is it the refusal sentence?

    Only the streamed answer counts (the rewrite of a follow-up question is another call of
    the same feature), and only when the call finished: a failed call has no answer.
    """
    if status != "ok" or output is None:
        return
    if span.meta.get("feature") != "ask" or span.meta.get("operation") != "stream":
        return
    from ai_service.services.ask_service import NO_ANSWER  # here: ask_service imports the llm layer

    span.score(name="refusal", value=float(output.strip() == NO_ANSWER), data_type="BOOLEAN")


def now() -> datetime:
    return datetime.now(UTC)
