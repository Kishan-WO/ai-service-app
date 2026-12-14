"""Apply the context budget to /chat and /ask (Day 20).

With CONTEXT_MAX_TOKENS = 0 nothing is counted and nothing changes. With a ceiling, the
system prompt, the question and the tool schemas always go, and the rest has to fit.
"""

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import asdict, replace
from typing import Any

from ai_service.core.config import Settings
from ai_service.core.exceptions import AppError
from ai_service.schemas.search import SearchResultItem
from ai_service.services.ask_context import build_context
from ai_service.services.context_budget import (
    STRATEGIES,
    ContextBudgetError,
    Count,
    Item,
    Packed,
    pack,
)
from ai_service.services.llm_types import ChatMessage
from ai_service.services.tokenizer import find_tokenizer_file, load_token_counter

logger = logging.getLogger("ai_service.context")

STRATEGY = "balanced"
# the part of the ceiling that history must leave free when tools are offered
TOOL_RESULT_ROOM = 0.25
LEFT_OUT = "[result left out: no room in the context]"


class ContextTooLargeError(AppError):
    """What must be sent does not fit under CONTEXT_MAX_TOKENS."""

    status_code = 413
    code = "CONTEXT_TOO_LARGE"
    message = "The message is too long to answer. Please shorten it."


def token_count(settings: Settings) -> Count:
    """My tokenizer mostly counts a little high, so what fits by it really fits."""
    try:
        counter = load_token_counter(find_tokenizer_file(settings.TOKENIZER_PATH))
    except FileNotFoundError:
        logger.warning("context: no tokenizer file, tokens are estimated from the length")
        return lambda text: len(text) // 3 + 1
    return counter.count


def _pack(items: list[Item], settings: Settings, *, reserve: int = 0) -> Packed:
    try:
        return pack(
            items,
            ceiling=settings.CONTEXT_MAX_TOKENS - reserve,
            shares=STRATEGIES[STRATEGY],
            count=token_count(settings),
        )
    except ContextBudgetError as exc:
        raise ContextTooLargeError() from exc


def _history_items(history: Sequence[ChatMessage]) -> list[Item]:
    newest = len(history) - 1
    return [
        Item(f"history:{i}", "history", message.content, rank=newest - i)
        for i, message in enumerate(history)
    ]


def _kept_history(history: Sequence[ChatMessage], packed: Packed) -> list[ChatMessage]:
    keys = {item.key for item in packed.items}
    kept = [message for i, message in enumerate(history) if f"history:{i}" in keys]
    while kept and kept[0].role != "user":
        kept.pop(0)  # an answer whose question was dropped says nothing on its own
    return kept


def fit_chat(
    settings: Settings,
    *,
    base: str,
    system: str,
    history: list[ChatMessage],
    question: str,
    tools: Sequence[dict[str, Any]] = (),
) -> tuple[str, list[ChatMessage]]:
    """The system prompt and the history to send. `system` is `base`, maybe with memories."""
    if not settings.CONTEXT_MAX_TOKENS:
        return system, history
    memory = system.removeprefix(base).strip()
    items = [Item("system", "system", base), Item("question", "question", question)]
    if tools:
        items.append(Item("tools", "tools", json.dumps(list(tools))))
    if memory:
        items.append(Item("memory", "memory", memory))
    # results of tools arrive later: history must not fill the room they need
    reserve = int(settings.CONTEXT_MAX_TOKENS * TOOL_RESULT_ROOM) if tools else 0
    packed = _pack(items + _history_items(history), settings, reserve=reserve)
    kept_memory = any(item.kind == "memory" for item in packed.items)
    return (system if kept_memory else base), _kept_history(history, packed)


def fit_ask(
    settings: Settings,
    *,
    system: str,
    history: list[ChatMessage],
    results: list[SearchResultItem],
    question: str,
) -> tuple[list[SearchResultItem], list[ChatMessage]]:
    """The chunks and the history to send. Chunks keep their order, so citations still match."""
    if not settings.CONTEXT_MAX_TOKENS:
        return results, history
    chunks = [
        Item(f"chunk:{i}", "chunk", build_context([result]).text, rank=i)
        for i, result in enumerate(results)
    ]
    items = [Item("system", "system", system), Item("question", "question", question)]
    packed = _pack(items + chunks + _history_items(history), settings)
    keys = {item.key for item in packed.items}
    kept = [result for i, result in enumerate(results) if f"chunk:{i}" in keys]
    if results and not kept:
        # answering "no sources" after finding some would be wrong
        raise ContextTooLargeError()
    return kept, _kept_history(history, packed)


def fit_tool_results(
    settings: Settings, schemas: Sequence[dict[str, Any]]
) -> Callable[[list[ChatMessage]], list[ChatMessage]] | None:
    """For the tool loop: shorten tool results so that each request stays under the ceiling.

    None when there is no ceiling. The newest result is kept first. A result cannot be removed,
    because every tool call must be answered, so one with no room is replaced by a short note.
    """
    if not settings.CONTEXT_MAX_TOKENS:
        return None
    count = token_count(settings)
    offered = count(json.dumps(list(schemas)))

    def fit(messages: list[ChatMessage]) -> list[ChatMessage]:
        results = [i for i, m in enumerate(messages) if m.role == "tool"]
        if not results:
            return messages
        # everything that is not a tool result, and a note for each result, is already spoken for
        taken = offered + len(results) * count(LEFT_OUT)
        for message in messages:
            if message.role != "tool":
                taken += count(message.content)
                if message.tool_calls:
                    taken += count(json.dumps([asdict(c) for c in message.tool_calls]))
        newest = results[-1]
        items = [
            Item(f"tool_output:{i}", "tool_output", messages[i].content, rank=newest - i)
            for i in results
        ]
        packed = pack(
            items,
            ceiling=max(0, settings.CONTEXT_MAX_TOKENS - taken),
            shares={"tool_output": 1.0},
            count=count,
        )
        kept = {item.key: item.text for item in packed.items}
        fitted = list(messages)
        for i in results:
            fitted[i] = replace(messages[i], content=kept.get(f"tool_output:{i}", LEFT_OUT))
        return fitted

    return fit
