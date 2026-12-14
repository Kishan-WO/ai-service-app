"""The answer cache of /ask (Day 21, task 1).

A saved answer is used again only when ALL of these hold:
    the same tenant
    the tenant's documents have not changed since
    the same model, prompt and search settings
    the same question: only capital letters and spaces may differ

It was first a semantic cache (close embeddings were enough). Measured on 45 questions, it
gave the answer about "first" to a question about "last", and "on" for "off". The wrong pairs
scored as high as the right ones, so no threshold could separate them.
"""

import logging
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.background import BackgroundTask

from ai_service.db.models import AnswerCache, Chunk
from ai_service.schemas.ask import Citation
from ai_service.services.ask_citations import check_citations
from ai_service.services.ask_context import AskContext
from ai_service.services.llm_types import STOP, Finish, StreamEvent, TextDelta

logger = logging.getLogger("ai_service.cache")


@dataclass(frozen=True)
class Key:
    tenant_id: uuid.UUID
    documents_version: str
    made_with: str
    question: str  # as `normalise` writes it


@dataclass(frozen=True)
class Hit:
    answer: str
    citations: list[Citation]

    @property
    def context(self) -> AskContext:
        """What citation_data needs. No source text goes to a model on a hit."""
        return AskContext("", self.citations)


def normalise(question: str) -> str:
    """The same question typed with other capitals or spaces is still the same question."""
    return " ".join(question.casefold().split())


async def documents_version(session: AsyncSession, tenant_id: uuid.UUID) -> str:
    """How many chunks the tenant has and when the newest one changed."""
    count, newest = (
        await session.execute(
            select(func.count(Chunk.id), func.max(Chunk.updated_at)).where(
                Chunk.tenant_id == tenant_id
            )
        )
    ).one()
    return f"{count}:{newest.isoformat() if newest else '-'}"


async def make_key(
    session: AsyncSession, *, tenant_id: uuid.UUID, made_with: str, question: str
) -> Key:
    version = await documents_version(session, tenant_id)
    return Key(tenant_id, version, made_with, normalise(question))


async def lookup(session: AsyncSession, key: Key) -> Hit | None:
    row = await session.scalar(
        select(AnswerCache)
        .where(
            AnswerCache.tenant_id == key.tenant_id,
            AnswerCache.documents_version == key.documents_version,
            AnswerCache.made_with == key.made_with,
            AnswerCache.question == key.question,
        )
        .order_by(AnswerCache.created_at.desc())
        .limit(1)
    )
    if row is None:
        return None
    logger.info("cache hit")
    citations = [Citation.model_validate(c) for c in row.citations]
    return Hit(row.answer, citations)


async def replay(answer: str) -> AsyncGenerator[StreamEvent]:
    """A saved answer, in the shape of a model's stream."""
    yield TextDelta(answer)
    yield Finish(STOP, None)


async def save(
    session_factory: async_sessionmaker[AsyncSession],
    key: Key,
    answer: str,
    context: AskContext,
) -> None:
    """Keep an answer that cites its sources. It never raises: the cache is an extra."""
    check = check_citations(answer, context.citations)
    if check.invalid or not check.cited:
        return  # an invented source, or none at all (most likely "I don't know")
    try:
        async with session_factory() as session:
            # answers made from documents that have changed can never be used again
            await session.execute(
                delete(AnswerCache).where(
                    AnswerCache.tenant_id == key.tenant_id,
                    AnswerCache.documents_version != key.documents_version,
                )
            )
            session.add(
                AnswerCache(
                    tenant_id=key.tenant_id,
                    documents_version=key.documents_version,
                    made_with=key.made_with,
                    question=key.question,
                    answer=answer,
                    citations=[c.model_dump(mode="json") for c in context.citations],
                )
            )
            await session.commit()
    except Exception as exc:
        logger.warning("cache: the answer could not be saved (%s)", type(exc).__name__)


def save_task(
    session_factory: async_sessionmaker[AsyncSession],
    key: Key | None,
    answered: dict[str, str],
    context: AskContext,
) -> BackgroundTask | None:
    """Runs after the response. `answered["text"]` is filled only when the stream completed."""
    if key is None:
        return None

    async def run() -> None:
        if "text" in answered:
            await save(session_factory, key, answered["text"], context)

    return BackgroundTask(run)
