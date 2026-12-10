"""POST /agent and POST /agent/{run_id}/approve (Day 18, task 5, step 3): the whole path over HTTP.

The model is a scripted fake. What matters: nothing is written before a yes, only the owner can
answer, an answer counts once, and a wait that nobody answers runs out.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from ai_service.core.config import ModelPrice, get_settings
from ai_service.services import agent_runs
from ai_service.services.agent_graph import SAVER
from ai_service.services.agent_runs import RUNS
from ai_service.services.llm_types import ToolCall
from ai_service.services.tools.tickets import TICKETS

from .conftest import Registrar
from .fakes import FakeRegistry
from .test_tool_loop import asks, says

AGENT_URL = "/api/v1/agent"
TICKET = {"title": "Login is broken", "description": "403 after the update"}
Headers = dict[str, str]


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # the scripted replies come from a model called "m", which the price table does not know
    monkeypatch.setitem(get_settings().LLM_PRICES, "m", ModelPrice(input=1.0, output=1.0))
    RUNS.clear()
    TICKETS.clear()
    yield
    RUNS.clear()
    TICKETS.clear()


def want_a_ticket(llm: FakeRegistry, final: str = "Ticket made.") -> None:
    llm.hosted.tool_replies = [asks(ToolCall("t1", "create_ticket", TICKET)), says(final)]


async def start(
    client: httpx.AsyncClient, headers: Headers, question: str = "Make a ticket"
) -> Any:
    return await client.post(AGENT_URL, json={"question": question}, headers=headers)


async def decide(client: httpx.AsyncClient, headers: Headers, run_id: str, approve: bool) -> Any:
    return await client.post(
        f"{AGENT_URL}/{run_id}/approve", json={"approve": approve}, headers=headers
    )


async def tenant_of(client: httpx.AsyncClient, headers: Headers) -> uuid.UUID:
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    return uuid.UUID(me["tenant"]["id"])


async def test_a_risky_action_waits_and_shows_exactly_what_it_will_do(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)

    response = await start(client, auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "waiting_for_approval" and body["answer"] is None
    assert body["pending"] == [{"id": "t1", "tool": "create_ticket", "arguments": TICKET}]
    assert TICKETS.of(await tenant_of(client, auth_headers)) == []  # nothing before a yes
    assert len(llm.hosted.generated) == 1


async def test_a_yes_makes_the_ticket_once_and_finishes_the_run(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)
    run_id = (await start(client, auth_headers)).json()["run_id"]

    response = await decide(client, auth_headers, run_id, True)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "done" and body["answer"] == "Ticket made."
    assert body["stop_reason"] == "answered" and body["actions"] == [
        {"step": 1, "tool": "create_ticket", "ok": True}
    ]
    tickets = TICKETS.of(await tenant_of(client, auth_headers))
    assert [t.title for t in tickets] == ["Login is broken"]
    found = await client.get(f"{AGENT_URL}/{run_id}", headers=auth_headers)
    assert found.json()["status"] == "done"
    assert SAVER.get_tuple({"configurable": {"thread_id": run_id}}) is None  # saved state is gone


async def test_a_no_writes_nothing_and_the_run_still_finishes(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm, "I did not make it.")
    run_id = (await start(client, auth_headers)).json()["run_id"]

    response = await decide(client, auth_headers, run_id, False)

    body = response.json()
    assert body["status"] == "done" and body["answer"] == "I did not make it."
    assert body["actions"] == [{"step": 1, "tool": "create_ticket", "ok": False}]
    assert TICKETS.of(await tenant_of(client, auth_headers)) == []


async def test_a_second_answer_is_refused_and_makes_no_second_ticket(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)
    run_id = (await start(client, auth_headers)).json()["run_id"]
    await decide(client, auth_headers, run_id, True)

    again = await decide(client, auth_headers, run_id, True)

    assert again.status_code == 409 and again.json()["error"]["code"] == "AGENT_RUN_NOT_WAITING"
    assert len(TICKETS.of(await tenant_of(client, auth_headers))) == 1


async def test_another_user_cannot_see_or_answer_the_run(
    client: httpx.AsyncClient, auth_headers: Headers, register: Registrar, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)
    run_id = (await start(client, auth_headers)).json()["run_id"]
    other = await register("other@example.com")

    seen = await client.get(f"{AGENT_URL}/{run_id}", headers=other)
    answered = await decide(client, other, run_id, True)

    assert seen.status_code == 404 and answered.status_code == 404
    assert answered.json()["error"]["code"] == "AGENT_RUN_NOT_FOUND"
    assert TICKETS.of(await tenant_of(client, other)) == []
    mine = TICKETS.of(await tenant_of(client, auth_headers))
    assert mine == []  # still nothing: the stranger changed nothing
    # and the owner can still answer
    assert (await decide(client, auth_headers, run_id, True)).json()["status"] == "done"


async def test_a_question_that_needs_no_approval_finishes_at_once(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    llm.hosted.tool_replies = [asks(ToolCall("c1", "get_current_time", {})), says("It is late.")]

    body = (await start(client, auth_headers, "What time is it?")).json()

    assert body["status"] == "done" and body["answer"] == "It is late."
    assert body["pending"] == [] and body["steps"] == 1


async def test_an_unknown_run_and_a_bad_id(
    client: httpx.AsyncClient, auth_headers: Headers
) -> None:
    missing = await decide(client, auth_headers, str(uuid.uuid4()), True)
    junk = await decide(client, auth_headers, "not-an-id", True)
    unknown = await client.get(f"{AGENT_URL}/{uuid.uuid4()}", headers=auth_headers)

    assert missing.status_code == 404 and unknown.status_code == 404
    assert junk.status_code == 422


async def test_every_route_needs_a_login(client: httpx.AsyncClient) -> None:
    run_id = uuid.uuid4()

    assert (await client.post(AGENT_URL, json={"question": "x"})).status_code == 401
    assert (await client.get(f"{AGENT_URL}/{run_id}")).status_code == 401
    assert (
        await client.post(f"{AGENT_URL}/{run_id}/approve", json={"approve": True})
    ).status_code == 401


async def test_a_bad_body_is_refused(client: httpx.AsyncClient, auth_headers: Headers) -> None:
    blank = await client.post(AGENT_URL, json={"question": "   "}, headers=auth_headers)
    missing = await client.post(AGENT_URL, json={}, headers=auth_headers)
    run_id = uuid.uuid4()
    no_choice = await client.post(f"{AGENT_URL}/{run_id}/approve", json={}, headers=auth_headers)

    assert blank.status_code == 422 and missing.status_code == 422 and no_choice.status_code == 422


async def test_too_many_waiting_runs_are_refused(
    client: httpx.AsyncClient,
    auth_headers: Headers,
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent_runs, "MAX_WAITING_PER_USER", 1)
    want_a_ticket(llm)
    first = await start(client, auth_headers)
    want_a_ticket(llm)

    second = await start(client, auth_headers)

    assert first.status_code == 200
    assert second.status_code == 429 and second.json()["error"]["code"] == "TOO_MANY_AGENT_RUNS"


async def test_a_wait_that_nobody_answers_runs_out(
    client: httpx.AsyncClient,
    auth_headers: Headers,
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    want_a_ticket(llm)
    run_id = (await start(client, auth_headers)).json()["run_id"]
    monkeypatch.setattr(agent_runs, "WAITING_TTL_SECONDS", 0)

    late = await decide(client, auth_headers, run_id, True)

    assert late.status_code == 404
    assert TICKETS.of(await tenant_of(client, auth_headers)) == []


async def test_the_chat_route_still_cannot_create_a_ticket(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    """/chat has its own tool set: a model that asks for create_ticket there gets 'unknown tool'."""
    llm.hosted.tool_replies = [asks(ToolCall("t1", "create_ticket", TICKET)), says("No.")]

    response = await client.post(
        "/api/v1/chat", json={"message": "Make a ticket", "use_tools": True}, headers=auth_headers
    )

    assert response.status_code == 200
    assert TICKETS.of(await tenant_of(client, auth_headers)) == []
    first_request = llm.hosted.generated[0]
    assert "create_ticket" not in [schema["name"] for schema in first_request.tools]
