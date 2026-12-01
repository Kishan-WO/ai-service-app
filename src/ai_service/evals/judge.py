"""The judge: is an answer correct, and does it stick to its sources?

Refusals are checked by code. A judge call ends in "pass", "fail" or "error": a reply that
cannot be trusted is an error, never a pass or a fail. A failed call raises LLMError.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from ai_service.evals.metrics import flat
from ai_service.services.ask_service import NO_ANSWER
from ai_service.services.llm_types import (
    STOP,
    CallContext,
    ChatMessage,
    LLMClient,
    LLMRequest,
    LLMResponse,
)
from ai_service.services.prompt_registry import Prompt, get_prompt

PROMPT_VERSION = "v1"
MAX_TOKENS = 4000
Verdict = Literal["pass", "fail", "error"]


def is_refusal(answer: str) -> bool:
    """True only for the app's exact refusal sentence, with nothing else."""
    return answer.strip() == NO_ANSWER


def refusal_correct(answer: str, *, answerable: bool) -> bool:
    """The app should refuse a question that has no answer, and only such a question."""
    return is_refusal(answer) != answerable


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CorrectnessReply(_Reply):
    reason: str
    verdict: Literal["pass", "fail"]


class Statement(_Reply):
    text: str
    supported: bool
    quote: str


class FaithfulnessReply(_Reply):
    statements: list[Statement]
    reason: str
    verdict: Literal["pass", "fail"]


@dataclass(frozen=True)
class Judgement:
    """What one judge call found, with what is needed to trace it."""

    verdict: Verdict
    reason: str
    prompt: Prompt
    response: LLMResponse
    error: str | None = None
    statements: tuple[Statement, ...] = ()
    unverified_quotes: tuple[str, ...] = ()  # supported statements whose quote is in no source


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _unescape(text: str) -> str:
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def _tag(name: str, text: str) -> str:
    return f"<{name}>\n{_escape(text)}\n</{name}>"


async def _ask[T: _Reply](
    client: LLMClient,
    prompt: Prompt,
    user: str,
    reply_type: type[T],
    context: CallContext | None,
) -> tuple[LLMResponse, T | None, str | None]:
    """One call. The reply, or why it cannot be used."""
    context = replace(
        context or CallContext(feature="judge"),
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )
    messages = [ChatMessage("system", prompt.render()), ChatMessage("user", user)]
    response = await client.generate_structured(
        LLMRequest(messages, max_tokens=MAX_TOKENS, context=context),
        schema_name=reply_type.__name__,
        schema=reply_type.model_json_schema(),
    )
    if response.stop_reason != STOP:
        return response, None, f"the reply did not finish: {response.stop_reason}"
    try:
        return response, reply_type.model_validate_json(response.text), None
    except ValidationError:
        return response, None, "the reply is not in the asked format"


async def judge_correctness(
    client: LLMClient,
    *,
    question: str,
    expected_answer: str,
    key_points: Sequence[str],
    answer: str,
    history: Sequence[ChatMessage] = (),
    context: CallContext | None = None,
) -> Judgement:
    """Does the answer say what the expected answer says, and nothing false?"""
    if not expected_answer.strip() or not key_points:
        raise ValueError("correctness needs an expected answer and key points")
    if not answer.strip():
        raise ValueError("there is no answer to judge")
    parts = [_tag("earlier_message", f"{m.role}: {m.content}") for m in history]
    parts += [
        _tag("question", question),
        _tag("expected_answer", expected_answer),
        _tag("key_points", "\n".join(f"- {point}" for point in key_points)),
        _tag("answer", answer),
    ]
    prompt = get_prompt("judge_correctness", PROMPT_VERSION)
    response, reply, error = await _ask(client, prompt, "\n".join(parts), CorrectnessReply, context)
    if reply is None:
        return Judgement("error", "", prompt, response, error=error)
    return Judgement(reply.verdict, reply.reason, prompt, response)


async def judge_faithfulness(
    client: LLMClient,
    *,
    sources: Sequence[str],
    answer: str,
    context: CallContext | None = None,
) -> Judgement:
    """Is every statement of the answer supported by the sources that were sent?"""
    if not sources:
        raise ValueError("faithfulness needs the sources that were sent")
    if not answer.strip() or is_refusal(answer):
        raise ValueError("there are no statements to judge")
    parts = [_tag("source", text) for text in sources] + [_tag("answer", answer)]
    prompt = get_prompt("judge_faithfulness", PROMPT_VERSION)
    response, reply, error = await _ask(
        client, prompt, "\n".join(parts), FaithfulnessReply, context
    )
    if reply is None:
        return Judgement("error", "", prompt, response, error=error)
    statements = tuple(reply.statements)
    if not statements:
        error = "the reply lists no statements"
    elif (reply.verdict == "pass") != all(s.supported for s in statements):
        error = "the verdict does not match the statements"
    texts = [flat(text) for text in sources]
    unverified = []
    for statement in statements:
        quote = flat(_unescape(statement.quote))
        if statement.supported and (not quote or not any(quote in text for text in texts)):
            unverified.append(statement.text)
    return Judgement(
        "error" if error else reply.verdict,
        reply.reason,
        prompt,
        response,
        error=error,
        statements=statements,
        unverified_quotes=tuple(unverified),
    )
