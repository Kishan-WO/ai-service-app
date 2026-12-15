"""One question over many long documents, two ways (Day 20, task 5).

    all at once     every document goes into the one request that answers
    sub-agents      each document gets a request of its own that returns a short note;
                    the request that answers sees only the notes

The point is what the answering request has to read. A sub-agent's window is thrown away.
"""

import asyncio
import html
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRequest,
    LLMResponse,
    Usage,
)
from ai_service.services.prompt_registry import get_prompt

logger = logging.getLogger("ai_service.sub_agent")

SUMMARY_TOKENS = 400  # room for 150 words
ANSWER_TOKENS = 800
NOTHING = "NOTHING"
# a document must not be able to close its own block, or open a fake one
_TAG = re.compile(r"<(/?)(document|note)\b", re.IGNORECASE)


@dataclass(frozen=True)
class SourceDocument:
    title: str
    text: str


@dataclass(frozen=True)
class Report:
    answer: str
    main_input_tokens: int  # what the answering request had to read
    usage: Usage  # every request together
    model_calls: int
    failed: tuple[str, ...] = ()  # documents that could not be read
    empty: tuple[str, ...] = ()  # documents that held nothing about the question


def _block(tag: str, title: str, text: str) -> str:
    safe = _TAG.sub(r"&lt;\1\2", text)
    return f'<{tag} title="{html.escape(title)}">\n{safe}\n</{tag}>'


def _request(
    prompt_name: str, material: str, question: str, max_tokens: int, context: CallContext
) -> LLMRequest:
    prompt = get_prompt(prompt_name, "v1")
    return LLMRequest(
        [
            ChatMessage("system", prompt.render()),
            ChatMessage("user", f"{material}\n\nQuestion: {question}"),
        ],
        max_tokens=max_tokens,
        context=replace(context, prompt_name=prompt.name, prompt_version=prompt.version),
    )


def _used(response: LLMResponse) -> Usage:
    return response.usage or Usage()


async def answer_all_at_once(
    client: LLMClient,
    question: str,
    documents: Sequence[SourceDocument],
    *,
    context: CallContext | None = None,
) -> Report:
    material = "\n\n".join(_block("document", d.title, d.text) for d in documents)
    context = context or CallContext(feature="sub_agent")
    response = await client.generate(
        _request("sub_agent_answer", material, question, ANSWER_TOKENS, context)
    )
    used = _used(response)
    return Report(response.text, used.prompt_tokens, used, 1)


async def answer_with_sub_agents(
    client: LLMClient,
    question: str,
    documents: Sequence[SourceDocument],
    *,
    concurrency: int = 2,
    context: CallContext | None = None,
) -> Report:
    """Raises LLMError only when no document could be read, or the answer itself fails."""
    context = context or CallContext(feature="sub_agent")
    gate = asyncio.Semaphore(concurrency)  # the provider limits requests

    async def read(document: SourceDocument) -> LLMResponse | LLMError:
        request = _request(
            "sub_agent_summary",
            _block("document", document.title, document.text),
            question,
            SUMMARY_TOKENS,
            context,
        )
        async with gate:
            try:
                return await client.generate(request)
            except LLMError as exc:
                logger.warning("sub-agent could not read a document (%s)", exc.kind)
                return exc

    replies = await asyncio.gather(*(read(d) for d in documents))

    notes: list[str] = []
    failed: list[str] = []
    empty: list[str] = []
    usage = Usage()
    calls = 0
    error: LLMError | None = None
    for document, reply in zip(documents, replies, strict=True):
        calls += 1
        if isinstance(reply, LLMError):
            failed.append(document.title)
            error = reply
            continue
        usage += _used(reply)
        text = reply.text.strip()
        if not text:
            failed.append(document.title)
        elif text.rstrip(".").upper() == NOTHING:
            empty.append(document.title)
        else:
            notes.append(_block("note", document.title, text))
    if error is not None and len(failed) == len(documents):
        raise error

    material = "\n\n".join(notes) or "No document held anything about the question."
    if failed:
        material += f"\n\nCould not be read: {', '.join(failed)}"
    response = await client.generate(
        _request("sub_agent_answer", material, question, ANSWER_TOKENS, context)
    )
    used = _used(response)
    return Report(
        response.text,
        used.prompt_tokens,
        usage + used,
        calls + 1,
        tuple(failed),
        tuple(empty),
    )