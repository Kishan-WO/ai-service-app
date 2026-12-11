"""Save facts about a user: add, update or ignore (Day 19).

A new fact is compared with what is already stored for the same user:

    the same words                  ignore   (no model call)
    nothing similar                 add      (no model call)
    something similar               the model decides: add, update or ignore

An update never edits the old row. It adds a new one and points the old one at it.
If the model cannot decide, nothing is saved: a missing fact is better than two that disagree.
"""

import logging
import math
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.db.models import Memory
from ai_service.schemas.memory import MemoryCandidate
from ai_service.services.embedding import EmbeddingError
from ai_service.services.llm_types import (
    CallContext,
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRequest,
)
from ai_service.services.prompt_registry import get_prompt

logger = logging.getLogger("ai_service.memory")

PROMPT_NAME = "memory_decide"
PROMPT_VERSION = "v1"
MAX_TOKENS = 100
# Cosine similarity from which two facts may be about the same thing. It is low on purpose:
# a false "similar" costs one model call, a missed one stores two facts that disagree.
SIMILAR_FROM = 0.5
MAX_SIMILAR = 5

# texts in, one vector for each text out
Embed = Callable[[list[str]], Awaitable[list[list[float]]]]


class MemoryDecision(BaseModel):
    action: Literal["add", "update", "ignore"]
    target: int | None = Field(description="Number of the stored fact to replace, only for update")


@dataclass(frozen=True)
class Saved:
    """What happened to one new fact."""

    fact: str
    action: Literal["added", "updated", "ignored", "skipped"]
    memory_id: uuid.UUID | None = None  # the new row
    replaced_id: uuid.UUID | None = None  # the row it superseded


async def save_memories(
    session: AsyncSession,
    candidates: Sequence[MemoryCandidate],
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    client: LLMClient,
    embed: Embed,
    embedding_model: str,
    source_message_id: int | None = None,
    context: CallContext | None = None,
) -> list[Saved]:
    """Save what is new in `candidates`. The caller commits."""
    if not candidates:
        return []
    try:
        vectors = await embed([c.fact for c in candidates])
    except EmbeddingError as exc:
        logger.warning("memory: the facts could not be embedded (%s)", type(exc).__name__)
        return []

    results: list[Saved] = []
    for candidate, vector in zip(candidates, vectors, strict=True):
        # read again for every fact, so the second one sees what the first one saved
        current = list(
            await session.scalars(
                select(Memory).where(
                    Memory.tenant_id == tenant_id,
                    Memory.user_id == user_id,
                    Memory.superseded_by.is_(None),
                    Memory.embedding_model == embedding_model,
                )
            )
        )
        action, old = await _decide(client, candidate.fact, vector, current, context)
        if action == "ignore":
            results.append(Saved(candidate.fact, "ignored"))
            continue
        if action == "skip":
            results.append(Saved(candidate.fact, "skipped"))
            continue

        new = Memory(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            user_id=user_id,
            fact=candidate.fact,
            category=candidate.category,
            embedding=vector,
            embedding_model=embedding_model,
            source_message_id=source_message_id,
        )
        session.add(new)
        await session.flush()  # the new row must exist before the old one can point at it
        if old is None:
            results.append(Saved(candidate.fact, "added", new.id))
        else:
            old.superseded_by = new.id
            await session.flush()
            results.append(Saved(candidate.fact, "updated", new.id, old.id))
    return results


def _same_words(a: str, b: str) -> bool:
    return a.casefold().rstrip(". ") == b.casefold().rstrip(". ")


def _similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity. Done here, not in SQL: one user has few memories."""
    lengths = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b, strict=True)) / lengths if lengths else 0.0


async def _decide(
    client: LLMClient,
    fact: str,
    vector: list[float],
    current: list[Memory],
    context: CallContext | None,
) -> tuple[Literal["add", "update", "ignore", "skip"], Memory | None]:
    if any(_same_words(m.fact, fact) for m in current):
        return "ignore", None

    scored = [(_similarity(vector, list(m.embedding)), m) for m in current]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    similar = [m for score, m in scored if score >= SIMILAR_FROM][:MAX_SIMILAR]
    if not similar:
        return "add", None

    prompt = get_prompt(PROMPT_NAME, PROMPT_VERSION)
    stored = "\n".join(f"{n}. {m.fact}" for n, m in enumerate(similar, start=1))
    request = LLMRequest(
        [
            ChatMessage("system", prompt.render()),
            ChatMessage("user", f"New fact: {fact}\n\nStored facts:\n{stored}"),
        ],
        max_tokens=MAX_TOKENS,
        context=replace(
            context or CallContext(),
            feature="memory",
            prompt_name=prompt.name,
            prompt_version=prompt.version,
        ),
    )
    try:
        response = await client.generate_structured(
            request,
            schema_name=MemoryDecision.__name__,
            schema=MemoryDecision.model_json_schema(),
        )
        decision = MemoryDecision.model_validate_json(response.text)
    except LLMError as exc:
        logger.warning("memory: the model could not decide (%s)", exc.kind)
        return "skip", None
    except ValidationError:
        logger.warning("memory: the model's decision was not valid")
        return "skip", None

    if decision.action != "update":
        return decision.action, None
    if decision.target is None or not 1 <= decision.target <= len(similar):
        logger.warning("memory: the model chose a fact that is not in the list")
        return "skip", None
    return "update", similar[decision.target - 1]
