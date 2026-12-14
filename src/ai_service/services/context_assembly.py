"""Apply the context budget to /chat and /ask (Day 20).

With CONTEXT_MAX_TOKENS = 0 nothing is counted and nothing changes. With a ceiling, the
system prompt, the question and the tool schemas always go, and the rest has to fit.
"""

import json
import logging
from collections.abc import Sequence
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


def _pack(items: list[Item], settings: Settings) -> Packed:
    try:
        return pack(
            items,
            ceiling=settings.CONTEXT_MAX_TOKENS,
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
    packed = _pack(items + _history_items(history), settings)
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