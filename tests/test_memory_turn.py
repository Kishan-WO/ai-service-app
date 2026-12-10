import json

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.db.models import Memory
from ai_service.services import memory_turn
from ai_service.services.llm_types import LLMResponse, Usage

from .fakes import FakeProvider, FakeRegistry
from .test_chat import send

FACT = "User is a MERN developer"


def finds_one_fact() -> FakeProvider:
    body = json.dumps({"memories": [{"fact": FACT, "category": "role"}]})
    return FakeProvider(json_replies=[LLMResponse(body, "stop", Usage(1, 1), "", "")])


@pytest.fixture
def memory_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Switch memory on, with a fake in place of the embedding service."""

    async def embed(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(get_settings(), "MEMORY_ENABLED", True)
    monkeypatch.setattr(memory_turn, "jina_embed", lambda http, settings: embed)


async def stored(session_factory: async_sessionmaker[AsyncSession]) -> list[Memory]:
    async with session_factory() as session:
        return list(await session.scalars(select(Memory)))


async def test_a_chat_message_is_remembered(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: async_sessionmaker[AsyncSession],
    memory_on: None,
) -> None:
    llm.hosted = finds_one_fact()

    _, events = await send(client, auth_headers, "I am a MERN developer")

    [memory] = await stored(session_factory)
    assert (memory.fact, memory.category) == (FACT, "role")
    assert memory.source_message_id == events[0][1]["user_message_id"]


async def test_the_answer_arrives_even_when_memory_fails(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: async_sessionmaker[AsyncSession],
    memory_on: None,
) -> None:
    llm.hosted = FakeProvider(fail_json=True)

    response, events = await send(client, auth_headers, "I am a MERN developer")

    assert response.status_code == 200
    assert events[-1][0] == "done"
    assert await stored(session_factory) == []


async def test_an_unexpected_error_does_not_break_the_chat(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    memory_on: None,
) -> None:
    async def broken(texts: list[str]) -> list[list[float]]:
        raise RuntimeError("boom")

    monkeypatch.setattr(memory_turn, "jina_embed", lambda http, settings: broken)
    llm.hosted = finds_one_fact()

    _, events = await send(client, auth_headers, "I am a MERN developer")

    assert events[-1][0] == "done"
    assert await stored(session_factory) == []


async def test_nothing_happens_when_memory_is_off(
    client: httpx.AsyncClient, auth_headers: dict[str, str], llm: FakeRegistry
) -> None:
    llm.hosted = finds_one_fact()

    await send(client, auth_headers, "I am a MERN developer")

    assert llm.hosted.json_calls == []
