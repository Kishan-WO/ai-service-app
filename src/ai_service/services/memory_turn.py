"""After a chat turn: pick the facts out of the user's message and save them (Day 19).

It runs after the answer has been sent, so the user never waits for it, and nothing that goes
wrong here can reach the chat.
"""

import logging
import uuid
from functools import lru_cache

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.background import BackgroundTask

from ai_service.core.config import Settings
from ai_service.services.embedding import Pacer, embed_passages
from ai_service.services.llm_types import CallContext, LLMClient
from ai_service.services.memory_extract import extract_memories
from ai_service.services.memory_store import Embed, Saved, save_memories

logger = logging.getLogger("ai_service.memory")


class _RoughCounter:
    """The embedder needs a token count only to pace its requests. A fact is one short
    sentence, so an estimate is enough and the API does not have to load the tokenizer."""

    def count(self, text: str) -> int:
        return len(text) // 3 + 1

    def offsets(self, text: str) -> list[tuple[int, int]]:
        raise NotImplementedError("only the chunkers need positions")


@lru_cache
def _pacer(tokens_per_minute: int, requests_per_minute: int) -> Pacer:
    """One for the whole process, so every message shares the same limits."""
    return Pacer(tokens_per_minute, requests_per_minute)


def jina_embed(http: httpx.AsyncClient, settings: Settings) -> Embed:
    async def embed(texts: list[str]) -> list[list[float]]:
        result = await embed_passages(
            texts,
            http=http,
            settings=settings,
            counter=_RoughCounter(),
            pacer=_pacer(settings.JINA_TOKENS_PER_MINUTE, settings.JINA_REQUESTS_PER_MINUTE),
        )
        return result.vectors

    return embed


async def remember_turn(
    *,
    client: LLMClient,
    session_factory: async_sessionmaker[AsyncSession],
    embed: Embed,
    embedding_model: str,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    message: str,
    message_id: int,
    context: CallContext,
) -> list[Saved]:
    """Remember what is worth remembering in one message. It never raises."""
    try:
        candidates = await extract_memories(client, message, context=context)
        if not candidates:
            return []
        async with session_factory() as session:
            saved = await save_memories(
                session,
                candidates,
                tenant_id=tenant_id,
                user_id=user_id,
                client=client,
                embed=embed,
                embedding_model=embedding_model,
                source_message_id=message_id,
                context=context,
            )
            await session.commit()
    except Exception as exc:
        # only the kind of error: its text could hold what the user said
        logger.warning("memory: this message was not remembered (%s)", type(exc).__name__)
        return []
    logger.info("memory: %s", ", ".join(s.action for s in saved) or "nothing saved")
    return saved


def memory_task(
    *,
    settings: Settings,
    client: LLMClient,
    session_factory: async_sessionmaker[AsyncSession],
    http: httpx.AsyncClient,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    message: str,
    message_id: int,
    context: CallContext,
) -> BackgroundTask | None:
    """What a route gives to its response, to be run after it. None when memory is off."""
    if not settings.MEMORY_ENABLED:
        return None
    return BackgroundTask(
        remember_turn,
        client=client,
        session_factory=session_factory,
        embed=jina_embed(http, settings),
        embedding_model=settings.JINA_EMBEDDING_MODEL,
        tenant_id=tenant_id,
        user_id=user_id,
        message=message,
        message_id=message_id,
        context=context,
    )
