"""Put what is remembered about a user into the system prompt (Day 19).

Only current facts of this user are used. With few of them, all go in. With many:
who the user is and how they like things always go in, and the rest are chosen by how close
they are to the new message.

If anything fails, the chat goes on without memory.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import Settings
from ai_service.db.models import Memory
from ai_service.services.memory_store import _similarity as similarity
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.search_service import embed_query

logger = logging.getLogger("ai_service.memory")

PROMPT_NAME = "memory_context"
PROMPT_VERSION = "v1"
MAX_MEMORIES = 10
# these shape every answer, whatever the question is about
ALWAYS_USED = ("role", "preference")

EmbedOne = Callable[[str], Awaitable[list[float]]]


async def recall_memories(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    message: str,
    embed_one: EmbedOne,
    embedding_model: str,
    limit: int = MAX_MEMORIES,
) -> list[str]:
    """The facts to tell the model before it answers `message`."""
    current = list(
        await session.scalars(
            select(Memory)
            .where(
                Memory.tenant_id == tenant_id,
                Memory.user_id == user_id,
                Memory.superseded_by.is_(None),
            )
            .order_by(Memory.created_at.desc())
        )
    )
    if len(current) <= limit:
        return [m.fact for m in current]  # no embedding call needed

    chosen = [m for m in current if m.category in ALWAYS_USED][:limit]
    others = [m for m in current if m.category not in ALWAYS_USED]
    room = limit - len(chosen)
    if room and others:
        try:
            vector = await embed_one(message)
        except Exception as exc:  # then the newest ones are used
            logger.warning("memory: the message could not be embedded (%s)", type(exc).__name__)
        else:
            others.sort(
                key=lambda m: (
                    similarity(vector, list(m.embedding))
                    if m.embedding_model == embedding_model
                    else -1.0
                ),
                reverse=True,
            )
        chosen += others[:room]
    return [m.fact for m in chosen]


async def with_memories(
    system: str,
    *,
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
    get_http: Callable[[], httpx.AsyncClient],  # asked only when an embedding is needed
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    message: str,
) -> str:
    """The system prompt, followed by what is known about this user. Never raises."""
    if not settings.MEMORY_ENABLED:
        return system

    async def embed_one(text: str) -> list[float]:
        return await embed_query(text, get_http(), settings)

    try:
        async with session_factory() as session:
            facts = await recall_memories(
                session,
                tenant_id=tenant_id,
                user_id=user_id,
                message=message,
                embed_one=embed_one,
                embedding_model=settings.JINA_EMBEDDING_MODEL,
            )
    except Exception as exc:
        logger.warning("memory: could not be read (%s)", type(exc).__name__)
        return system
    if not facts:
        return system
    block = get_prompt(PROMPT_NAME, PROMPT_VERSION).render(facts=facts)
    return f"{system}\n\n{block}"
