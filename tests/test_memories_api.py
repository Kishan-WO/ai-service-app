import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.db.models import Memory, User

from .conftest import Registrar

URL = "/api/v1/memories"
Sessions = async_sessionmaker[AsyncSession]


async def add(
    session_factory: Sessions,
    email: str,
    fact: str,
    *,
    age: int = 0,
    replaced_by: uuid.UUID | None = None,
) -> uuid.UUID:
    async with session_factory() as session:
        user = (await session.scalars(select(User).where(User.email == email))).one()
        memory = Memory(
            id=uuid.uuid4(),
            tenant_id=user.tenant_id,
            user_id=user.id,
            fact=fact,
            category="preference",
            embedding=[1.0, 0.0],
            embedding_model="test",
            superseded_by=replaced_by,
            created_at=datetime.now(UTC) - timedelta(minutes=age),
        )
        session.add(memory)
        await session.commit()
        return memory.id


async def count(session_factory: Sessions) -> int:
    async with session_factory() as session:
        return len(list(await session.scalars(select(Memory))))


async def test_it_lists_my_current_facts_newest_first(
    client: httpx.AsyncClient, register: Registrar, session_factory: Sessions
) -> None:
    me = await register("me@example.com")
    await add(session_factory, "me@example.com", "User is a MERN developer", age=5)
    new = await add(session_factory, "me@example.com", "User prefers Python")
    await add(session_factory, "me@example.com", "User prefers JavaScript", replaced_by=new)

    body = (await client.get(URL, headers=me)).json()

    assert [m["fact"] for m in body["items"]] == [
        "User prefers Python",
        "User is a MERN developer",
    ]
    assert body["total"] == 2
    assert "embedding" not in body["items"][0]


async def test_the_list_comes_in_pages(
    client: httpx.AsyncClient, register: Registrar, session_factory: Sessions
) -> None:
    me = await register("me@example.com")
    for n in range(3):
        await add(session_factory, "me@example.com", f"User likes thing {n}", age=n)

    body = (await client.get(f"{URL}?limit=2&offset=2", headers=me)).json()

    assert [m["fact"] for m in body["items"]] == ["User likes thing 2"]
    assert body["total"] == 3


async def test_deleting_a_fact_also_forgets_its_older_versions(
    client: httpx.AsyncClient, register: Registrar, session_factory: Sessions
) -> None:
    me = await register("me@example.com")
    new = await add(session_factory, "me@example.com", "User prefers Python")
    await add(session_factory, "me@example.com", "User prefers JavaScript", replaced_by=new)

    response = await client.delete(f"{URL}/{new}", headers=me)

    assert response.status_code == 204
    assert await count(session_factory) == 0


async def test_i_cannot_see_or_delete_another_users_fact(
    client: httpx.AsyncClient, register: Registrar, session_factory: Sessions
) -> None:
    me = await register("me@example.com")
    await register("other@example.com")
    theirs = await add(session_factory, "other@example.com", "User prefers Java")

    listed = (await client.get(URL, headers=me)).json()
    response = await client.delete(f"{URL}/{theirs}", headers=me)

    assert listed["items"] == []
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "MEMORY_NOT_FOUND"
    assert await count(session_factory) == 1


async def test_a_fact_that_does_not_exist_is_a_404(
    client: httpx.AsyncClient, register: Registrar
) -> None:
    me = await register("me@example.com")

    assert (await client.delete(f"{URL}/{uuid.uuid4()}", headers=me)).status_code == 404


async def test_both_need_a_login(client: httpx.AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401
    assert (await client.delete(f"{URL}/{uuid.uuid4()}")).status_code == 401
