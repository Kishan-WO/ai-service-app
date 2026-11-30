"""What /ask sends to the model, and what it adds to the stream (Day 12, task 1)."""

import logging
import re
from collections.abc import AsyncGenerator, Sequence

from ai_service.services.ask_citations import check_citations
from ai_service.services.ask_context import AskContext, user_message
from ai_service.services.llm import ChatMessage, Finish, StreamEvent, TextDelta
from ai_service.services.llm_types import STOP
from ai_service.services.prompt_registry import Prompt, get_prompt

PROMPT_NAME = "ask"
PROMPT_VERSION = "v1"
# the same sentence as in prompts/ask/v1.md
NO_ANSWER = "I don't know based on the provided documents."
# "[1]" or "[1][2]" in an earlier answer. Not "items[1]": a citation does not touch a word.
_OLD_MARKERS = re.compile(r" ?(?<![\w`])(?:\[\d{1,2}\])+")

logger = logging.getLogger("ai_service.ask")


def ask_prompt() -> Prompt:
    return get_prompt(PROMPT_NAME, PROMPT_VERSION)


def _without_markers(message: ChatMessage) -> ChatMessage:
    """An old [1] pointed at the sources of THAT turn. This turn has new sources and numbers."""
    if message.role != "assistant":
        return message
    return ChatMessage("assistant", _OLD_MARKERS.sub("", message.content))


def ask_messages(
    question: str, history: Sequence[ChatMessage], context: AskContext
) -> list[ChatMessage]:
    """The fixed rules first, then the earlier turns, then the sources with the new question."""
    return [
        ChatMessage("system", ask_prompt().render()),
        *(_without_markers(message) for message in history),
        ChatMessage("user", user_message(question, context)),
    ]


async def no_answer_events() -> AsyncGenerator[StreamEvent]:
    """When search found nothing there is nothing to answer from: say so without a model call."""
    yield TextDelta(NO_ANSWER)
    yield Finish(STOP, None)


def citation_data(answer: str, context: AskContext) -> dict[str, object]:
    """For the `done` event: the sources the answer cites, and the cited numbers it made up."""
    check = check_citations(answer, context.citations)
    if check.invalid:
        logger.warning("the answer cited sources that were not sent: %s", check.invalid)
    return {
        "citations": [citation.model_dump(mode="json") for citation in check.cited],
        "invalid_citations": check.invalid,
    }
