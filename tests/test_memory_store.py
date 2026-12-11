import json
import uuid

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.db.models import Memory, Tenant, User
from ai_service.schemas.memory import MemoryCandidate
from ai_service.services.embedding import TransientEmbeddingError
from ai_service.services.llm_types import LLMResponse, Usage
from ai_service.services.memory_store import Saved, save_memories

from .fakes import FakeProvider

# facts about the same subject point the same way
VECTORS = {
    "User prefers JavaScript": [1.0, 0.0, 0.0],
    "User prefers Python now": [0.9, 0.1, 0.0],
    "User is from Surat": [0.0, 1.0, 0.0],
}


async def embed(texts: list[str]) -> list[list[float]]:
    return [VECTORS.get(text, [1.0, 0.0, 0.0]) for text in texts]


def decides(action: str, target: int | None = None) -> FakeProvider:
    text = json.dumps({"action": action, "target": target})
    return FakeProvider(json_replies=[LLMResponse(text, "stop", Usage(1, 1), "", "")])


@pytest_asyncio.fixture
async def session(session_factory: async_sessionmaker[AsyncSession]):  # type: ignore[no-untyped-def]
    async with session_factory() as session:
        yield session


async def make_user(session: AsyncSession) -> User:
    tenant = Tenant(name=f"t-{uuid.uuid4()}")
    session.add(tenant)
    await session.flush()
    user = User(tenant_id=tenant.id, email=f"{uuid.uuid4()}@example.com", hashed_password="x")
    session.add(user)
    await session.flush()
    return user


async def save(
    session: AsyncSession, user: User, *facts: str, model: FakeProvider | None = None
) -> list[Saved]:
    return await save_memories(
        session,
        [MemoryCandidate(fact=f, category="preference") for f in facts],
        tenant_id=user.tenant_id,
        user_id=user.id,
        client=model or FakeProvider(fail_json=True),
        embed=embed,
        embedding_model="test",
    )


async def current_facts(session: AsyncSession, user: User) -> list[str]:
    query = select(Memory.fact).where(Memory.user_id == user.id, Memory.superseded_by.is_(None))
    return sorted(await session.scalars(query))


async def test_the_first_fact_is_added_without_asking_the_model(session: AsyncSession) -> None:
    user = await make_user(session)
    model = FakeProvider()

    [saved] = await save(session, user, "User prefers JavaScript", model=model)

    assert saved.action == "added"
    assert model.json_calls == []
    assert await current_facts(session, user) == ["User prefers JavaScript"]


async def test_the_same_words_again_are_ignored(session: AsyncSession) -> None:
    user = await make_user(session)
    await save(session, user, "User prefers JavaScript")

    [saved] = await save(session, user, "user prefers javascript.")

    assert saved.action == "ignored"
    assert await current_facts(session, user) == ["User prefers JavaScript"]


async def test_an_unrelated_fact_is_added_without_asking_the_model(session: AsyncSession) -> None:
    user = await make_user(session)
    await save(session, user, "User prefers JavaScript")
    model = FakeProvider()

    [saved] = await save(session, user, "User is from Surat", model=model)

    assert saved.action == "added"
    assert model.json_calls == []


async def test_a_contradiction_supersedes_the_old_fact(session: AsyncSession) -> None:
    user = await make_user(session)
    [first] = await save(session, user, "User prefers JavaScript")

    [saved] = await save(session, user, "User prefers Python now", model=decides("update", 1))

    assert (saved.action, saved.replaced_id) == ("updated", first.memory_id)
    assert await current_facts(session, user) == ["User prefers Python now"]
    old = await session.get(Memory, first.memory_id)
    assert old is not None
    assert old.superseded_by == saved.memory_id  # kept, and pointing at the new one


async def test_the_model_sees_the_new_fact_and_the_similar_ones(session: AsyncSession) -> None:
    user = await make_user(session)
    await save(session, user, "User prefers JavaScript", "User is from Surat")
    model = decides("add")

    await save(session, user, "User prefers Python now", model=model)

    question = model.json_calls[0]["messages"][1].content
    # only the similar fact is listed, not the one about Surat
    assert question.startswith("New fact: User prefers Python now")
    assert question.endswith("Stored facts:\n1. User prefers JavaScript")


async def test_the_model_can_say_ignore_or_add(session: AsyncSession) -> None:
    user = await make_user(session)
    await save(session, user, "User prefers JavaScript")

    [ignored] = await save(session, user, "User prefers Python now", model=decides("ignore"))
    [added] = await save(session, user, "User prefers Python now", model=decides("add"))

    assert (ignored.action, added.action) == ("ignored", "added")
    assert len(await current_facts(session, user)) == 2


async def test_nothing_is_saved_when_the_model_cannot_decide(session: AsyncSession) -> None:
    user = await make_user(session)
    await save(session, user, "User prefers JavaScript")

    [failed] = await save(session, user, "User prefers Python now")  # the call fails
    [wrong] = await save(session, user, "User prefers Python now", model=decides("update", 7))

    assert (failed.action, wrong.action) == ("skipped", "skipped")
    assert await current_facts(session, user) == ["User prefers JavaScript"]


async def test_another_users_memory_is_never_touched(session: AsyncSession) -> None:
    riya, amit = await make_user(session), await make_user(session)
    await save(session, riya, "User prefers JavaScript")
    model = FakeProvider()

    [saved] = await save(session, amit, "User prefers Python now", model=model)

    assert saved.action == "added"
    assert model.json_calls == []  # Riya's fact was not even compared
    assert await current_facts(session, riya) == ["User prefers JavaScript"]


async def test_a_second_fact_sees_the_first_one(session: AsyncSession) -> None:
    user = await make_user(session)

    results = await save(session, user, "User is from Surat", "User is from Surat")

    assert [r.action for r in results] == ["added", "ignored"]


async def test_nothing_is_saved_when_embedding_fails(session: AsyncSession) -> None:
    user = await make_user(session)

    async def broken(texts: list[str]) -> list[list[float]]:
        raise TransientEmbeddingError("down")

    results = await save_memories(
        session,
        [MemoryCandidate(fact="User is from Surat", category="other")],
        tenant_id=user.tenant_id,
        user_id=user.id,
        client=FakeProvider(),
        embed=broken,
        embedding_model="test",
    )

    assert results == []
    assert await current_facts(session, user) == []
