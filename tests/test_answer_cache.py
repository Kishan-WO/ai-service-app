"""The semantic cache of /ask. SQLite, a fake model and a fake embedding service."""

import uuid

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.db.models import AnswerCache, Tenant
from ai_service.services.answer_cache import Key, lookup, markers

from .conftest import Registrar
from .fakes import FakeProvider, FakeRegistry
from .test_ask_api import URL, FakeEmbeddings, add_chunk, embeddings, events_of

__all__ = ["embeddings"]  # the fixture of the /ask tests, used here too
Sessions = async_sessionmaker[AsyncSession]
QUESTION = "What are the parts of an origin?"


@pytest.fixture
def model(llm: FakeRegistry) -> FakeProvider:
    llm.hosted = FakeProvider("fake-hosted", texts=("Three parts. ", "[1]"))
    return llm.hosted


@pytest.fixture
def cache_on(app: FastAPI, embeddings: FakeEmbeddings, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = app.dependency_overrides[get_settings]()
    monkeypatch.setattr(settings, "ASK_CACHE_ENABLED", True)


async def ask(
    client: httpx.AsyncClient, headers: dict[str, str], question: str = QUESTION
) -> tuple[dict[str, object], str, dict[str, object]]:
    """(start data, the answer, done data)"""
    events = events_of(await client.post(URL, json={"question": question}, headers=headers))
    answer = "".join(str(data["text"]) for name, data in events if name == "token")
    return events[0][1], answer, events[-1][1]


async def saved(sessions: Sessions) -> list[AnswerCache]:
    async with sessions() as session:
        return list(await session.scalars(select(AnswerCache)))


async def test_the_second_time_no_model_is_called(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    session_factory: Sessions,
    cache_on: None,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "CORS", "An origin has three parts.")

    first_start, first, first_done = await ask(client, auth_headers)
    again_start, again, again_done = await ask(client, auth_headers)

    assert len(model.requests) == 1
    assert again == first
    assert again_done["citations"] == first_done["citations"]
    assert "cached" not in first_start and again_start["cached"] is True
    assert len(await saved(session_factory)) == 1


async def test_another_tenant_never_gets_the_answer(
    client: httpx.AsyncClient,
    register: Registrar,
    model: FakeProvider,
    session_factory: Sessions,
    cache_on: None,
) -> None:
    mine = await register("mine@example.com")
    theirs = await register("theirs@example.com")
    await add_chunk(client, mine, session_factory, "CORS", "An origin has three parts.")
    await add_chunk(client, theirs, session_factory, "CORS", "An origin has three parts.")

    await ask(client, mine)
    start, _, _ = await ask(client, theirs)

    assert "cached" not in start
    assert len(model.requests) == 2


async def test_a_changed_document_drops_the_old_answer(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    session_factory: Sessions,
    cache_on: None,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "CORS", "An origin has three parts.")
    await ask(client, auth_headers)
    await add_chunk(client, auth_headers, session_factory, "More", "It has a port.")

    start, _, _ = await ask(client, auth_headers)

    assert "cached" not in start
    assert len(model.requests) == 2
    assert len(await saved(session_factory)) == 1  # the old one was removed


async def test_an_answer_without_a_source_is_not_saved(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
    cache_on: None,
) -> None:
    llm.hosted = FakeProvider("fake-hosted", texts=("I do not know.",))
    await add_chunk(client, auth_headers, session_factory, "CORS", "An origin has three parts.")

    await ask(client, auth_headers)

    assert await saved(session_factory) == []


async def test_with_the_cache_off_nothing_is_saved_or_used(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "CORS", "An origin has three parts.")

    await ask(client, auth_headers)
    await ask(client, auth_headers)

    assert len(model.requests) == 2
    assert await saved(session_factory) == []


@pytest.mark.parametrize(
    "other",
    [
        "How do I not enable CORS?",
        "How don't I enable CORS?",
        "How do I enable CORS in version 2?",
        "How do I disable CORS?",
    ],
)
def test_a_not_or_a_number_makes_it_another_question(other: str) -> None:
    assert markers(other) != markers("How do I enable CORS?")


async def test_only_a_close_enough_question_is_a_hit(session_factory: Sessions) -> None:
    async with session_factory() as session:
        tenant = Tenant(name="t")
        session.add(tenant)
        await session.flush()
        session.add(
            AnswerCache(
                tenant_id=tenant.id,
                documents_version="v",
                made_with="m",
                question="How do I enable CORS?",
                embedding=[1.0, 0.0],
                answer="Like this. [1]",
                citations=[],
            )
        )
        await session.flush()

        def key(vector: list[float], tenant_id: uuid.UUID = tenant.id) -> Key:
            return Key(tenant_id, "v", "m", "How can I enable CORS?", vector)

        assert await lookup(session, key([0.99, 0.05]), threshold=0.97) is not None
        assert await lookup(session, key([0.8, 0.6]), threshold=0.97) is None
        assert await lookup(session, key([1.0, 0.0], uuid.uuid4()), threshold=0.97) is None