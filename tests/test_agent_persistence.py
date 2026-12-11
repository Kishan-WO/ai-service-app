"""Waiting agent runs are copied to the database, and come back after a restart."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.db.models import AgentRun
from ai_service.services.agent_persistence import restore_runs
from ai_service.services.agent_runs import RUNS, RunStore
from ai_service.services.llm_types import LLMResponse, ToolCall, Usage
from ai_service.services.tools.tickets import TICKETS

from .fakes import FakeProvider, FakeRegistry

URL = "/api/v1/agent"
Sessions = async_sessionmaker[AsyncSession]
TICKET = {"title": "Login page error", "description": "Users get a 403 after the update."}


@pytest.fixture(autouse=True)
async def clean() -> AsyncGenerator[None]:
    RUNS.clear()
    yield
    RUNS.clear()


def asks_for_a_ticket() -> LLMResponse:
    call = ToolCall("t1", "create_ticket", TICKET)
    return LLMResponse("", "tool_calls", Usage(1, 1), "m", "hosted", tool_calls=(call,))


def says_done() -> LLMResponse:
    return LLMResponse("Done.", "stop", Usage(1, 1), "m", "hosted")


async def saved(sessions: Sessions) -> list[AgentRun]:
    async with sessions() as session:
        return list(await session.scalars(select(AgentRun)))


async def start(client: httpx.AsyncClient, headers: dict[str, str], llm: FakeRegistry) -> str:
    llm.hosted = FakeProvider(tool_replies=[asks_for_a_ticket(), says_done()])
    response = await client.post(URL, json={"question": "Make a ticket"}, headers=headers)
    assert response.json()["status"] == "waiting_for_approval", response.text
    return str(response.json()["run_id"])


async def test_a_waiting_run_is_saved(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
) -> None:
    run_id = await start(client, auth_headers, llm)

    [row] = await saved(session_factory)

    assert str(row.run_id) == run_id
    assert row.waiting_for["calls"] == [{"id": "t1", "tool": "create_ticket", "arguments": TICKET}]
    assert row.waiting_for["seconds_left"] > 0


async def test_after_a_restart_the_run_can_still_be_approved(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
) -> None:
    run_id = await start(client, auth_headers, llm)
    TICKETS.clear()
    RUNS._runs.clear()  # what a restart does to the store; the graph state stays saved
    assert (await client.get(f"{URL}/{run_id}", headers=auth_headers)).status_code == 404

    assert await restore_runs(session_factory) == 1
    response = await client.post(
        f"{URL}/{run_id}/approve", json={"approve": True}, headers=auth_headers
    )

    assert response.json()["status"] == "done", response.text
    assert sum(len(t) for t in TICKETS._tickets.values()) == 1


async def test_an_answered_run_is_removed(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
) -> None:
    run_id = await start(client, auth_headers, llm)

    await client.post(f"{URL}/{run_id}/approve", json={"approve": False}, headers=auth_headers)

    assert await saved(session_factory) == []


async def test_a_streamed_run_is_saved_and_removed_too(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
) -> None:
    llm.hosted = FakeProvider(tool_replies=[asks_for_a_ticket(), says_done()])
    await client.post(f"{URL}/stream", json={"question": "Make a ticket"}, headers=auth_headers)
    [row] = await saved(session_factory)

    await client.post(
        f"{URL}/{row.run_id}/approve/stream", json={"approve": True}, headers=auth_headers
    )

    assert await saved(session_factory) == []


async def test_an_expired_run_does_not_come_back(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
) -> None:
    await start(client, auth_headers, llm)
    async with session_factory() as session:
        row = (await session.scalars(select(AgentRun))).one()
        row.updated_at = datetime.now(UTC) - timedelta(hours=1)
        await session.commit()

    assert await restore_runs(session_factory, RunStore()) == 0
    assert await saved(session_factory) == []
