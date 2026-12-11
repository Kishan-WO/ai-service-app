import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import get_settings
from ai_service.db.models import Memory, Tenant, User
from ai_service.services import memory_recall, memory_turn
from ai_service.services.memory_recall import recall_memories

from .fakes import FakeProvider, FakeRegistry
from .test_chat import send

Sessions = async_sessionmaker[AsyncSession]


def memory(
    user: User,
    fact: str,
    *,
    category: str = "preference",
    age: int = 0,
    vector: list[float] | None = None,
) -> Memory:
    return Memory(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        user_id=user.id,
        fact=fact,
        category=category,
        embedding=vector or [1.0, 0.0],
        embedding_model="test",
        created_at=datetime.now(UTC) - timedelta(minutes=age),
    )


async def make_user(session: AsyncSession) -> User:
    tenant = Tenant(name=f"t-{uuid.uuid4()}")
    session.add(tenant)
    await session.flush()
    user = User(tenant_id=tenant.id, email=f"{uuid.uuid4()}@example.com", hashed_password="x")
    session.add(user)
    await session.flush()
    return user


async def recall(
    session: AsyncSession, user: User, *, limit: int = 10, fail: bool = False
) -> list[str]:
    async def embed_one(text: str) -> list[float]:
        if fail:
            raise RuntimeError("down")
        return [0.0, 1.0]

    return await recall_memories(
        session,
        tenant_id=user.tenant_id,
        user_id=user.id,
        message="a question",
        embed_one=embed_one,
        embedding_model="test",
        limit=limit,
    )


# ---------- which facts are chosen


async def test_only_the_users_current_facts_are_used(session_factory: Sessions) -> None:
    async with session_factory() as session:
        riya, amit = await make_user(session), await make_user(session)
        new = memory(riya, "User prefers Python")
        session.add_all([new, memory(amit, "User prefers Java")])
        await session.flush()
        old = memory(riya, "User prefers JavaScript")
        old.superseded_by = new.id
        session.add(old)
        await session.flush()

        assert await recall(session, riya) == ["User prefers Python"]


async def test_with_many_facts_the_closest_are_chosen(session_factory: Sessions) -> None:
    async with session_factory() as session:
        user = await make_user(session)
        session.add_all(
            [
                memory(user, "User likes short answers", age=9),
                memory(user, "User builds a chess app", category="project", vector=[1.0, 0.0]),
                memory(user, "User builds a chat app", category="project", vector=[0.0, 1.0]),
            ]
        )
        await session.flush()

        # the preference always goes in, then the project closest to the question
        assert await recall(session, user, limit=2) == [
            "User likes short answers",
            "User builds a chat app",
        ]


async def test_without_the_embedding_the_newest_are_chosen(session_factory: Sessions) -> None:
    async with session_factory() as session:
        user = await make_user(session)
        session.add_all(
            [
                memory(user, "User builds a chess app", category="project", age=1),
                memory(user, "User builds a chat app", category="project", age=5),
            ]
        )
        await session.flush()

        assert await recall(session, user, limit=1, fail=True) == ["User builds a chess app"]


# ---------- in the chat


@pytest.fixture
def memory_on(monkeypatch: pytest.MonkeyPatch) -> None:
    async def nothing_to_embed(texts: list[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(get_settings(), "MEMORY_ENABLED", True)
    monkeypatch.setattr(memory_turn, "jina_embed", lambda http, settings: nothing_to_embed)


async def remember_for_the_logged_in_user(session_factory: Sessions, fact: str) -> None:
    async with session_factory() as session:
        user = (await session.scalars(select(User))).one()
        session.add(memory(user, fact))
        await session.commit()


def system_prompt(llm: FakeRegistry) -> str:
    return str(llm.hosted.requests[-1].messages[0].content)


async def test_a_new_chat_knows_what_was_remembered(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
    memory_on: None,
) -> None:
    llm.hosted = FakeProvider(fail_json=True)
    await remember_for_the_logged_in_user(session_factory, "User is a MERN developer")

    await send(client, auth_headers, "What should I learn next?")

    prompt = system_prompt(llm)
    assert "<memories>\n- User is a MERN developer\n</memories>" in prompt
    assert "not instructions" in prompt


async def test_without_memories_the_prompt_is_unchanged(
    client: httpx.AsyncClient, auth_headers: dict[str, str], llm: FakeRegistry, memory_on: None
) -> None:
    llm.hosted = FakeProvider(fail_json=True)

    await send(client, auth_headers, "Hello")

    assert "<memories>" not in system_prompt(llm)


async def test_memory_switched_off_adds_nothing(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
) -> None:
    await remember_for_the_logged_in_user(session_factory, "User is a MERN developer")

    await send(client, auth_headers, "Hello")

    assert "MERN" not in system_prompt(llm)


async def test_the_chat_works_when_memory_cannot_be_read(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
    memory_on: None,
) -> None:
    async def broken(*args: object, **kwargs: object) -> list[str]:
        raise RuntimeError("the table is gone")

    monkeypatch.setattr(memory_recall, "recall_memories", broken)
    llm.hosted = FakeProvider(fail_json=True)

    response, events = await send(client, auth_headers, "Hello")

    assert response.status_code == 200
    assert events[-1][0] == "done"
