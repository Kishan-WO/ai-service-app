"""Find facts worth remembering in one message of a user (Day 19).

Only the user's own words are read. The assistant's answer is left out on purpose: it can hold
text from a document, and a document must not be able to write into somebody's memory.

Memory is an extra. Whatever goes wrong here, the result is an empty list, never an error
that could break the chat.
"""

import logging
import re
from dataclasses import replace

from pydantic import ValidationError

from ai_service.schemas.memory import MemoryCandidate, MemoryCandidates
from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRequest,
)
from ai_service.services.prompt_registry import get_prompt

logger = logging.getLogger("ai_service.memory")

PROMPT_NAME = "memory_extract"
PROMPT_VERSION = "v1"
MAX_TOKENS = 600
MAX_MESSAGE_CHARS = 4000
MAX_FACTS_PER_MESSAGE = 5
MIN_FACT_LENGTH = 5
MAX_FACT_LENGTH = 200

# The prompt asks the model not to keep private data. A model can ignore that, so code checks too.
_PRIVATE = re.compile(
    r"[^@\s]+@[^@\s]+\.[^@\s]+"  # an email address
    r"|(?:\d[ \-]?){8,}"  # 8 or more digits: a phone, card or ID number
    r"|\b(?:password|passcode|api[ _-]?key|secret|cvv|otp)\b",
    re.IGNORECASE,
)


async def extract_memories(
    client: LLMClient,
    message: str,
    *,
    context: CallContext | None = None,
) -> list[MemoryCandidate]:
    """The facts in `message` worth remembering. Nothing is stored here."""
    message = message.strip()[:MAX_MESSAGE_CHARS]
    if not message:
        return []

    prompt = get_prompt(PROMPT_NAME, PROMPT_VERSION)
    context = replace(
        context or CallContext(),
        feature="memory",
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )
    request = LLMRequest(
        [
            ChatMessage("system", prompt.render()),
            ChatMessage("user", f"<message>\n{message}\n</message>"),
        ],
        max_tokens=MAX_TOKENS,
        context=context,
    )

    try:
        response = await client.generate_structured(
            request,
            schema_name=MemoryCandidates.__name__,
            schema=MemoryCandidates.model_json_schema(),
        )
        found = MemoryCandidates.model_validate_json(response.text)
    except LLMError as exc:
        logger.warning("memory: the model call failed (%s)", exc.kind)
        return []
    except ValidationError:
        # the reply is not logged: it may hold what the user said
        logger.warning("memory: the model's reply was not valid")
        return []

    return _allowed(found.memories)


def _allowed(candidates: list[MemoryCandidate]) -> list[MemoryCandidate]:
    """Drop what must not be stored: too short, too long, private, or said twice."""
    kept: list[MemoryCandidate] = []
    seen: set[str] = set()
    for candidate in candidates:
        fact = " ".join(candidate.fact.split())  # no line breaks or double spaces
        key = fact.casefold().rstrip(".")
        if not MIN_FACT_LENGTH <= len(fact) <= MAX_FACT_LENGTH:
            continue
        if _PRIVATE.search(fact):
            logger.info("memory: a fact with private data was dropped")
            continue
        if key in seen:
            continue
        seen.add(key)
        kept.append(MemoryCandidate(fact=fact, category=candidate.category))
    return kept[:MAX_FACTS_PER_MESSAGE]