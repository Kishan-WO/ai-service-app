"""Turning a follow-up question into a standalone search query for /ask (Day 12, task 1)."""

import logging
import re
from collections.abc import Sequence
from dataclasses import replace

from ai_service.services.llm import CallContext, ChatMessage, LLMClient, LLMError, LLMRequest
from ai_service.services.llm_types import CONTENT_FILTER, LENGTH
from ai_service.services.prompt_registry import get_prompt

logger = logging.getLogger("ai_service.ask")

PROMPT_NAME = "ask_rewrite"
PROMPT_VERSION = "v1"
_HISTORY_MESSAGES = 6  # the last three turns
_MESSAGE_CHARS = 1000  # of each message: a long answer must not make this call expensive
_QUESTION_CHARS = 1000  # the longest query that search accepts
_CONVERSATION_TAG = re.compile(r"<(/?)conversation\b", re.IGNORECASE)


def _line(message: ChatMessage) -> str:
    text = _CONVERSATION_TAG.sub(r"&lt;\1conversation", message.content[:_MESSAGE_CHARS])
    return f"{message.role}: {text}"


def rewrite_input(question: str, history: Sequence[ChatMessage]) -> str:
    conversation = "\n".join(_line(message) for message in history[-_HISTORY_MESSAGES:])
    return f"<conversation>\n{conversation}\n</conversation>\n\nFollow-up question: {question}"


async def standalone_question(
    question: str, history: Sequence[ChatMessage], *, client: LLMClient, context: CallContext
) -> str:
    """The question to search for. With no history it is the user's own, and no model is called.

    If the rewrite fails or looks wrong, the user's own question is used: a weaker search is
    better than no answer.
    """
    if not history:
        return question
    prompt = get_prompt(PROMPT_NAME, PROMPT_VERSION)
    request = LLMRequest(
        [
            ChatMessage("system", prompt.render()),
            ChatMessage("user", rewrite_input(question, history)),
        ],
        context=replace(
            context,
            feature="ask_rewrite",
            prompt_name=prompt.name,
            prompt_version=prompt.version,
        ),
    )
    try:
        response = await client.generate(request)
    except LLMError as exc:
        logger.warning("question rewrite failed (%s): using the original", exc.kind)
        return question
    rewritten = response.text.strip()
    cut_or_refused = response.stop_reason in (LENGTH, CONTENT_FILTER)
    if cut_or_refused or not 0 < len(rewritten) <= _QUESTION_CHARS or "\n" in rewritten:
        logger.warning("question rewrite was not usable: using the original")
        return question
    return rewritten
