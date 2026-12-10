"""POST /agent/stream and /agent/{run_id}/approve/stream (Day 18, task 6, step 2)."""

import uuid
from collections.abc import Iterator
from typing import Any, cast

import httpx
import pytest

from ai_service.api.v1.agent import agent_sse
from ai_service.core.config import ModelPrice, get_settings
from ai_service.services import agent_runs
from ai_service.services.agent_graph import SAVER, RunOutcome
from ai_service.services.agent_runs import RUNS
from ai_service.services.agent_stream import stream_start
from ai_service.services.llm_types import LLMRequest, LLMResponse, ToolCall
from ai_service.services.tools.agent_tools import AGENT_TOOLS
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.tools.tickets import TICKETS

from .conftest import Registrar
from .fakes import FakeProvider, FakeRegistry
from .test_stream import FakeRequest, parse_sse
from .test_tool_loop import asks, says

STREAM_URL = "/api/v1/agent/stream"
TICKET = {"title": "Login is broken", "description": "403 after the update"}
Headers = dict[str, str]
Events = list[tuple[str, dict[str, Any]]]


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setitem(get_settings().LLM_PRICES, "m", ModelPrice(input=1.0, output=1.0))
    RUNS.clear()
    TICKETS.clear()
    yield
    RUNS.clear()
    TICKETS.clear()


def want_a_ticket(llm: FakeRegistry, final: str = "Ticket made.") -> None:
    llm.hosted.tool_replies = [asks(ToolCall("t1", "create_ticket", TICKET)), says(final)]


async def watch(
    client: httpx.AsyncClient, url: str, headers: Headers, body: dict[str, Any]
) -> tuple[httpx.Response, Events]:
    async with client.stream("POST", url, json=body, headers=headers) as response:
        raw = "".join([chunk async for chunk in response.aiter_text()])
    return response, cast(Events, parse_sse(raw))


async def tenant_of(client: httpx.AsyncClient, headers: Headers) -> uuid.UUID:
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    return uuid.UUID(me["tenant"]["id"])


def names(events: Events) -> list[str]:
    return [name for name, _ in events]


async def test_the_steps_arrive_and_end_with_a_wait(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)

    response, events = await watch(client, STREAM_URL, auth_headers, {"question": "Ticket"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert names(events) == ["start", "model", "waiting_for_approval"]
    assert events[-1][1]["pending"] == [{"id": "t1", "tool": "create_ticket", "arguments": TICKET}]
    assert events[-1][1]["expires_in_seconds"] == agent_runs.WAITING_TTL_SECONDS
    assert TICKETS.of(await tenant_of(client, auth_headers)) == []
    run_id = events[0][1]["run_id"]
    found = await client.get(f"/api/v1/agent/{run_id}", headers=auth_headers)
    assert found.json()["status"] == "waiting_for_approval"  # kept, so it can be answered


async def test_the_answer_can_be_watched_too(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)
    _, first = await watch(client, STREAM_URL, auth_headers, {"question": "Ticket"})
    run_id = first[0][1]["run_id"]

    response, events = await watch(
        client, f"/api/v1/agent/{run_id}/approve/stream", auth_headers, {"approve": True}
    )

    assert response.status_code == 200
    assert names(events) == ["start", "decision", "tool_result", "done"]
    assert events[-1][1]["answer"] == "Ticket made."
    assert len(TICKETS.of(await tenant_of(client, auth_headers))) == 1
    found = await client.get(f"/api/v1/agent/{run_id}", headers=auth_headers)
    assert found.json()["status"] == "done"
    assert SAVER.get_tuple({"configurable": {"thread_id": run_id}}) is None


async def test_a_no_can_be_watched_and_writes_nothing(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm, "I did not make it.")
    _, first = await watch(client, STREAM_URL, auth_headers, {"question": "Ticket"})
    run_id = first[0][1]["run_id"]

    _, events = await watch(
        client, f"/api/v1/agent/{run_id}/approve/stream", auth_headers, {"approve": False}
    )

    assert events[1][1]["calls"] == [{"id": "t1", "approved": False}]
    assert events[2][1]["ok"] is False
    assert TICKETS.of(await tenant_of(client, auth_headers)) == []


async def test_the_plain_and_the_streamed_routes_work_on_the_same_run(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    want_a_ticket(llm)
    _, first = await watch(client, STREAM_URL, auth_headers, {"question": "Ticket"})
    plain = await client.post(
        f"/api/v1/agent/{first[0][1]['run_id']}/approve",
        json={"approve": True},
        headers=auth_headers,
    )

    want_a_ticket(llm)
    started = await client.post("/api/v1/agent", json={"question": "Ticket"}, headers=auth_headers)
    _, watched = await watch(
        client,
        f"/api/v1/agent/{started.json()['run_id']}/approve/stream",
        auth_headers,
        {"approve": True},
    )

    assert plain.json()["status"] == "done"
    assert watched[-1][0] == "done"
    assert len(TICKETS.of(await tenant_of(client, auth_headers))) == 2


async def test_a_run_that_needs_nobody_ends_with_done(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    llm.hosted.tool_replies = [asks(ToolCall("c1", "get_current_time", {})), says("Late.")]

    _, events = await watch(client, STREAM_URL, auth_headers, {"question": "Time?"})

    assert names(events) == ["start", "model", "tool_result", "done"]
    found = await client.get(f"/api/v1/agent/{events[0][1]['run_id']}", headers=auth_headers)
    assert found.json()["answer"] == "Late."


async def test_refusals_come_before_the_stream_as_normal_errors(
    client: httpx.AsyncClient,
    auth_headers: Headers,
    register: Registrar,
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    want_a_ticket(llm)
    _, first = await watch(client, STREAM_URL, auth_headers, {"question": "Ticket"})
    url = f"/api/v1/agent/{first[0][1]['run_id']}/approve/stream"
    other = await register("other@example.com")

    no_login = await client.post(STREAM_URL, json={"question": "x"})
    blank = await client.post(STREAM_URL, json={"question": " "}, headers=auth_headers)
    stranger = await client.post(url, json={"approve": True}, headers=other)
    monkeypatch.setattr(agent_runs, "MAX_WAITING_PER_USER", 1)
    too_many = await client.post(STREAM_URL, json={"question": "x"}, headers=auth_headers)
    await client.post(url, json={"approve": True}, headers=auth_headers)
    twice = await client.post(url, json={"approve": True}, headers=auth_headers)

    assert no_login.status_code == 401
    assert blank.status_code == 422
    assert stranger.status_code == 404
    assert too_many.status_code == 429
    assert twice.status_code == 409
    assert len(TICKETS.of(await tenant_of(client, auth_headers))) == 1


async def test_a_failure_is_an_error_event_that_says_nothing_internal(
    client: httpx.AsyncClient, auth_headers: Headers, llm: FakeRegistry
) -> None:
    class Boom(FakeProvider):
        async def generate(self, request: LLMRequest) -> LLMResponse:
            raise RuntimeError("secret internal detail")

    llm.hosted = Boom()

    _, events = await watch(client, STREAM_URL, auth_headers, {"question": "x"})

    assert names(events) == ["start", "error"]
    assert "secret" not in str(events)
    run_id = events[0][1]["run_id"]
    gone = await client.get(f"/api/v1/agent/{run_id}", headers=auth_headers)
    assert gone.status_code == 404  # a broken run is not kept


async def test_a_client_that_leaves_stops_the_run() -> None:
    class Context:
        tenant_id = uuid.uuid4()

    run_id = uuid.uuid4()
    model = FakeProvider(tool_replies=[asks(ToolCall("c1", "get_current_time", {})), says("never")])
    events = stream_start(
        str(run_id),
        model,
        "?",
        AGENT_TOOLS,
        cast(ToolContext, Context()),
        system="s",
        prices={"m": ModelPrice(input=1.0, output=1.0)},
    )
    kept: list[RunOutcome] = []

    sent = [
        chunk
        async for chunk in agent_sse(FakeRequest(connected_checks=1), events, run_id, kept.append)
    ]

    assert len(sent) == 1 and sent[0].startswith("event: start")
    assert len(model.generated) == 1  # it was not asked again
    assert kept == []
    assert SAVER.get_tuple({"configurable": {"thread_id": str(run_id)}}) is None
