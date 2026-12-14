"""/health says what is broken, and errors for a missing service are a 503."""

from types import SimpleNamespace
from typing import Any

import httpx
from fastapi import FastAPI

from ai_service.api.deps import get_session_factory


def broken_sessions() -> Any:
    def factory() -> Any:
        raise ConnectionRefusedError("nothing listens there")

    return factory


class Queue:
    def __init__(self, up: bool) -> None:
        self.up = up

    async def ping(self) -> None:
        if not self.up:
            raise ConnectionRefusedError("no redis")


async def test_all_well(client: httpx.AsyncClient, app: FastAPI) -> None:
    app.state.job_queue = Queue(up=True)

    response = await client.get("/health")

    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_without_redis_it_is_degraded_but_alive(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    app.state.job_queue = Queue(up=False)

    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "down": ["redis"]}


async def test_without_the_database_it_is_unavailable(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    app.dependency_overrides[get_session_factory] = broken_sessions
    app.state.job_queue = SimpleNamespace(ping=Queue(up=True).ping)

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "down": ["database"]}


async def test_a_missing_service_is_a_503_and_not_a_500(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    @app.get("/needs-the-database")
    async def needs_it() -> None:
        raise ConnectionRefusedError("nothing listens there")

    response = await client.get("/needs-the-database")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "nothing listens" not in response.text  # the real error stays in the log
