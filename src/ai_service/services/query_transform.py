"""Query transformation before the search (Day 13, task 3).

What these functions return is used ONLY TO SEARCH. If a model call fails, is too slow or
gives something that cannot be trusted, the search goes on with the question as it is.
"""

import asyncio
import logging
import re
from dataclasses import replace

from ai_service.services.llm import CallContext, ChatMessage, LLMClient, LLMError, LLMRequest
from ai_service.services.llm_types import CONTENT_FILTER, LENGTH
from ai_service.services.prompt_registry import Prompt, get_prompt

logger = logging.getLogger("ai_service.query")

REWRITE_PROMPT = ("query_rewrite", "v1")
VARIANTS_PROMPT = ("multi_query", "v1")
_QUESTION_CHARS = 1000  # the longest query that search accepts
_QUESTION_TAG = re.compile(r"<(/?)question\b", re.IGNORECASE)
_WORD = re.compile(r"[A-Za-z0-9_.-]+")
# "1. ", "2) ", "- " or "* " in front of a line, although the prompt asks for none
_LIST_MARK = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")


def _words(text: str) -> set[str]:
    return {word.strip(".-") for word in _WORD.findall(text)} - {""}


def exact_terms(text: str) -> set[str]:
    """The words that look like a name or a code, which a rewrite must not lose: with a
    digit, _ . or - inside, or a capital letter after the first (FastAPI, CORS, ERR_4021,
    response_model, class-not-fully-defined)."""
    return {
        word
        for word in _words(text)
        if any(mark in word for mark in "_.-")
        or any(letter.isdigit() for letter in word)
        or any(letter.isupper() for letter in word[1:])
    }


async def _ask_model(
    prompt: Prompt,
    system: str,
    question: str,
    *,
    client: LLMClient,
    context: CallContext,
    timeout: float,
) -> str | None:
    """One call about one question, never longer than `timeout` seconds. None when it
    fails, takes too long, is cut off or is refused. The call is logged as the prompt."""
    wrapped = _QUESTION_TAG.sub(r"&lt;\1question", question)
    request = LLMRequest(
        [
            ChatMessage("system", system),
            ChatMessage("user", f"<question>\n{wrapped}\n</question>"),
        ],
        context=replace(
            context,
            feature=prompt.name,
            prompt_name=prompt.name,
            prompt_version=prompt.version,
        ),
    )
    try:
        async with asyncio.timeout(timeout):
            response = await client.generate(request)
    except (LLMError, TimeoutError) as exc:
        logger.warning("%s failed (%s): searching as asked", prompt.name, type(exc).__name__)
        return None
    if response.stop_reason in (LENGTH, CONTENT_FILTER):
        logger.warning("%s was cut off or refused: searching as asked", prompt.name)
        return None
    return response.text.strip()


async def rewrite_query(
    question: str, *, client: LLMClient, context: CallContext, timeout: float
) -> str:
    """The question cleaned up for searching. The question itself comes back when the call
    or its answer is no good."""
    prompt = get_prompt(*REWRITE_PROMPT)
    rewritten = await _ask_model(
        prompt, prompt.render(), question, client=client, context=context, timeout=timeout
    )
    if rewritten is None:
        return question
    if not 0 < len(rewritten) <= _QUESTION_CHARS or "\n" in rewritten:
        logger.warning("query rewrite was not usable: searching as asked")
        return question
    if exact_terms(question) - _words(rewritten):
        logger.warning("query rewrite lost a name or code: searching as asked")
        return question
    return rewritten


def _same_text(text: str) -> str:
    return " ".join(text.split()).casefold()


async def query_variants(
    question: str, *, count: int, client: LLMClient, context: CallContext, timeout: float
) -> list[str]:
    """Up to `count` other wordings of the question, to search as well. The question itself
    is not among them: the caller always searches it too. Empty when the call is no good.

    A line is left out when it is too long, repeats the question or another line, or has
    lost a name or code of the question.
    """
    prompt = get_prompt(*VARIANTS_PROMPT)
    reply = await _ask_model(
        prompt,
        prompt.render(count=count),
        question,
        client=client,
        context=context,
        timeout=timeout,
    )
    if reply is None:
        return []
    names = exact_terms(question)
    seen = {_same_text(question)}
    variants: list[str] = []
    for line in reply.splitlines():
        line = _LIST_MARK.sub("", line).strip()
        if not 0 < len(line) <= _QUESTION_CHARS or _same_text(line) in seen:
            continue
        if names - _words(line):
            continue
        seen.add(_same_text(line))
        variants.append(line)
    if not variants:
        logger.warning("multi query gave no usable wording: searching as asked")
    return variants[:count]
