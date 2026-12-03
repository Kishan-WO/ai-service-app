"""POST /search in vector and hybrid mode (Day 13, task 1).

The whole request runs (SQLite for the users), with three fakes: the question's embedding,
the vector store and the keyword search (SQLite cannot run it). What the two searches find on
PostgreSQL was checked separately (notes/day-13).
"""

import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from ai_service.api.deps import get_vector_store
from ai_service.api.v1 import search as route
from ai_service.core.config import get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services import hybrid_search as hybrid_module

URL = "/api/v1/search"


def result(number: int, score: float = 0.5) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.UUID(int=number),
        document_id=uuid.UUID(int=100 + number),
        chunk_index=number,
        heading="",
        text=f"chunk {number}",
        score=score,
    )


class Fakes:
    """Vector search finds chunks 1 and 2, keyword search finds chunks 2 and 3."""

    def __init__(self) -> None:
        self.embedded: list[str] = []
        self.vector_calls: list[dict[str, Any]] = []
        self.keyword_calls: list[dict[str, Any]] = []

    async def embed_query(self, query: str, *_: object) -> list[float]:
        self.embedded.append(query)
        return [1.0] * 1024

    async def search(self, **arguments: Any) -> list[SearchResultItem]:
        self.vector_calls.append(arguments)
        return [result(1, 0.9), result(2, 0.8)]

    async def keyword_search(self, session: object, **arguments: Any) -> list[SearchResultItem]:
        self.keyword_calls.append(arguments)
        return [result(2, 4.0), result(3, 3.0)]


@pytest.fixture
def fakes(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> Fakes:
    found = Fakes()
    monkeypatch.setattr(route, "embed_query", found.embed_query)
    monkeypatch.setattr(hybrid_module, "keyword_search", found.keyword_search)
    app.dependency_overrides[get_vector_store] = lambda: found
    return found


@pytest.fixture
def server_mode(app: FastAPI) -> Iterator[Any]:
    """server_mode("hybrid") sets SEARCH_MODE for the app. Without a call: "vector", whatever
    the .env of this machine says."""

    def choose(mode: str, candidates: int = 50) -> None:
        settings = get_settings().model_copy(
            update={"SEARCH_MODE": mode, "HYBRID_CANDIDATES": candidates}
        )
        app.dependency_overrides[get_settings] = lambda: settings

    choose("vector")
    yield choose
    app.dependency_overrides.pop(get_settings, None)


def chunk_numbers(response: httpx.Response) -> list[int]:
    assert response.status_code == 200, response.text
    return [item["chunk_index"] for item in response.json()["results"]]


@pytest.mark.parametrize(
    ("server", "asked", "used"),
    [
        ("vector", None, "vector"),
        ("hybrid", None, "hybrid"),
        ("vector", "hybrid", "hybrid"),
        ("hybrid", "vector", "vector"),
    ],
)
async def test_the_request_chooses_the_mode_else_the_server(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    fakes: Fakes,
    server_mode: Any,
    server: str,
    asked: str | None,
    used: str,
) -> None:
    server_mode(server)
    body: dict[str, Any] = {"query": "response_model"}
    if asked:
        body["mode"] = asked

    response = await client.post(URL, json=body, headers=auth_headers)

    if used == "hybrid":
        # chunk 2 is in both lists, so it comes first
        assert chunk_numbers(response) == [2, 1, 3]
        assert response.json()["results"][0]["score"] == pytest.approx(1 / 62 + 1 / 61)
        assert len(fakes.keyword_calls) == 1
    else:
        assert chunk_numbers(response) == [1, 2]
        assert response.json()["results"][0]["score"] == 0.9
        assert fakes.keyword_calls == []


async def test_vector_mode_still_gets_the_threshold(
    client: httpx.AsyncClient, auth_headers: dict[str, str], fakes: Fakes, server_mode: Any
) -> None:
    server_mode("hybrid")
    body = {"query": "q", "mode": "vector", "threshold": 0.4, "limit": 7}

    await client.post(URL, json=body, headers=auth_headers)

    [call] = fakes.vector_calls
    assert (call["threshold"], call["limit"]) == (0.4, 7)


@pytest.mark.parametrize(("server", "asked"), [("hybrid", None), ("vector", "hybrid")])
@pytest.mark.parametrize("threshold", [0.0, 0.5])
async def test_hybrid_refuses_a_threshold_before_anything_is_sent(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    fakes: Fakes,
    server_mode: Any,
    server: str,
    asked: str | None,
    threshold: float,
) -> None:
    server_mode(server)
    body: dict[str, Any] = {"query": "q", "threshold": threshold}
    if asked:
        body["mode"] = asked

    response = await client.post(URL, json=body, headers=auth_headers)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "THRESHOLD_NOT_SUPPORTED"
    assert (fakes.embedded, fakes.vector_calls, fakes.keyword_calls) == ([], [], [])


@pytest.mark.parametrize("mode", ["both", "Hybrid", "keyword", ""])
async def test_an_unknown_mode_is_refused(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    fakes: Fakes,
    server_mode: Any,
    mode: str,
) -> None:
    response = await client.post(URL, json={"query": "q", "mode": mode}, headers=auth_headers)

    assert response.status_code == 422
    assert fakes.embedded == []


async def test_hybrid_searches_only_the_signed_in_tenant_with_the_set_candidates(
    client: httpx.AsyncClient, auth_headers: dict[str, str], fakes: Fakes, server_mode: Any
) -> None:
    server_mode("hybrid", candidates=20)
    me = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()
    body = {"query": "q", "limit": 2, "tenant_id": str(uuid.uuid4())}  # must be ignored

    response = await client.post(URL, json=body, headers=auth_headers)

    mine = uuid.UUID(me["tenant"]["id"])
    [vector], [keyword] = fakes.vector_calls, fakes.keyword_calls
    assert (vector["tenant_id"], keyword["tenant_id"]) == (mine, mine)
    assert (vector["limit"], keyword["limit"]) == (20, 20)
    assert chunk_numbers(response) == [2, 1]  # cut to the limit after combining


async def test_hybrid_needs_a_signed_in_user(
    client: httpx.AsyncClient, fakes: Fakes, server_mode: Any
) -> None:
    response = await client.post(URL, json={"query": "q", "mode": "hybrid"})

    assert response.status_code == 401
    assert (fakes.embedded, fakes.keyword_calls) == ([], [])


def test_hybrid_is_the_default_search_mode() -> None:
    """Day 14 decision: the setting's own default is hybrid; the tests force vector in conftest."""
    from ai_service.core.config import Settings

    assert Settings.model_fields["SEARCH_MODE"].default == "hybrid"
