"""/search and /ask with the re-ranker setting (Day 13, task 2).

The whole request runs: SQLite, a fake model, and a fake network that answers for the
embedding service and for Cohere. A request to any other address fails the test.
"""

import json
from collections.abc import AsyncGenerator, Sequence
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from ai_service.api.deps import get_http_client
from ai_service.core.config import get_settings
from ai_service.services import bge_rerank

from .conftest import Registrar
from .fakes import FakeProvider
from .test_ask_api import (  # noqa: F401 (model is a fixture)
    Sessions,
    add_chunk,
    events_of,
    model,
    stored,
)

SEARCH = "/api/v1/search"
ASK = "/api/v1/ask"
KEY = "made-up-cohere-key"


class FakeNetwork:
    """Embeddings, and a "Cohere" that ranks the texts in reverse alphabetical order, so
    that its order does not depend on the order of the search."""

    def __init__(self) -> None:
        self.embedded: list[str] = []
        self.reranked: list[dict[str, Any]] = []
        self.cohere_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.host == "fake-embeddings":
            self.embedded.append(body["input"][0])
            return httpx.Response(200, json={"data": [{"embedding": [1.0] * 1024}]})
        assert request.url.host == "fake-cohere", f"a real address: {request.url.host}"
        assert request.headers["authorization"] == f"Bearer {KEY}"
        self.reranked.append(body)
        if self.cohere_status != 200:
            return httpx.Response(self.cohere_status)
        documents = body["documents"]
        order = sorted(range(len(documents)), key=lambda i: documents[i], reverse=True)
        results = [
            {"index": index, "relevance_score": 0.9 - place / 10}
            for place, index in enumerate(order[: body["top_n"]])
        ]
        return httpx.Response(200, json={"results": results})


@pytest.fixture
async def network(app: FastAPI) -> AsyncGenerator[FakeNetwork]:
    fake = FakeNetwork()
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
        app.dependency_overrides[get_http_client] = lambda: http
        yield fake


@pytest.fixture
def server(app: FastAPI, network: FakeNetwork) -> Any:
    """server(reranker, key=...) sets the settings. Without a call: no re-ranker."""

    def choose(reranker: str, *, key: str | None = KEY) -> None:
        settings = get_settings().model_copy(
            update={
                "JINA_API_KEY": SecretStr("made-up-jina-key"),
                "JINA_EMBEDDING_URL": "http://fake-embeddings/v1",
                "COHERE_API_KEY": SecretStr(key) if key else None,
                "COHERE_RERANK_URL": "http://fake-cohere/v2/rerank",
                "COHERE_RERANK_MODEL": "fake-rerank-model",
                "RERANKER": reranker,
                "RERANK_CANDIDATES": 20,
                "SEARCH_MODE": "vector",
            }
        )
        app.dependency_overrides[get_settings] = lambda: settings

    choose("none")
    return choose


async def add_facts(client: httpx.AsyncClient, headers: dict[str, str], sessions: Sessions) -> None:
    for number in range(4):
        await add_chunk(client, headers, sessions, f"Doc {number}", f"fact {number}")


def texts(response: httpx.Response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["text"] for item in response.json()["results"]]


async def test_by_default_nothing_is_reranked(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
) -> None:
    await add_facts(client, auth_headers, session_factory)

    response = await client.post(SEARCH, headers=auth_headers, json={"query": "q", "limit": 2})

    assert len(texts(response)) == 2
    assert network.reranked == []


async def test_search_sends_the_candidates_and_returns_coheres_best(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
) -> None:
    server("cohere")
    await add_facts(client, auth_headers, session_factory)

    response = await client.post(
        SEARCH, headers=auth_headers, json={"query": "which fact?", "limit": 2}
    )

    assert texts(response) == ["fact 3", "fact 2"]
    assert [item["score"] for item in response.json()["results"]] == [0.9, 0.8]
    [sent] = network.reranked
    assert (sent["query"], sent["model"], sent["top_n"]) == ("which fact?", "fake-rerank-model", 2)
    # all 4 candidates were sent, although only 2 results were asked for
    assert sorted(sent["documents"]) == [f"fact {n}" for n in range(4)]


async def test_ask_numbers_its_sources_in_the_reranked_order(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,  # noqa: F811
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
) -> None:
    server("cohere")
    await add_facts(client, auth_headers, session_factory)
    model.texts = ("Both [1][2].",)

    response = await client.post(ASK, headers=auth_headers, json={"question": "q", "limit": 2})

    done = events_of(response)[-1][1]
    assert [c["title"] for c in done["citations"]] == ["Doc 3", "Doc 2"]
    prompt = model.requests[0].messages[-1].content
    assert prompt.count("<source id=") == 2
    assert prompt.index("fact 3") < prompt.index("fact 2")
    assert len(network.reranked) == 1


@pytest.mark.parametrize("url", [SEARCH, ASK])
async def test_when_cohere_fails_the_request_still_works(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,  # noqa: F811
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
    url: str,
) -> None:
    server("cohere")
    network.cohere_status = 429
    await add_facts(client, auth_headers, session_factory)
    field = "query" if url == SEARCH else "question"

    response = await client.post(url, headers=auth_headers, json={field: "q", "limit": 2})

    assert len(network.reranked) == 1  # tried once
    if url == SEARCH:
        assert len(texts(response)) == 2  # the search's own results, cut to the limit
        assert 0.9 not in [item["score"] for item in response.json()["results"]]
    else:
        assert events_of(response)[-1][0] == "done"
        assert model.requests[0].messages[-1].content.count("<source id=") == 2


@pytest.mark.parametrize("url", [SEARCH, ASK])
@pytest.mark.parametrize(("reranker", "key"), [("bge", KEY), ("cohere", None)])
async def test_a_choice_that_cannot_work_is_an_error_and_nothing_is_sent(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
    url: str,
    reranker: str,
    key: str | None,
) -> None:
    monkeypatch.setattr(bge_rerank, "can_run", lambda name, revision: False)
    server(reranker, key=key)
    field = "query" if url == SEARCH else "question"

    response = await client.post(url, headers=auth_headers, json={field: "q"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "RERANKER_NOT_CONFIGURED"
    assert (network.embedded, network.reranked) == ([], [])
    assert await stored(session_factory) == (0, 0)


@pytest.mark.parametrize("url", [SEARCH, ASK])
async def test_without_a_login_the_answer_is_401_also_when_misconfigured(
    client: httpx.AsyncClient, network: FakeNetwork, server: Any, url: str
) -> None:
    server("cohere", key=None)
    field = "query" if url == SEARCH else "question"

    response = await client.post(url, json={field: "q"})

    assert response.status_code == 401
    assert (network.embedded, network.reranked) == ([], [])


async def test_search_uses_bge_when_it_can_run(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[tuple[str, list[str]]] = []

    def score(question: str, texts: Sequence[str]) -> list[float]:
        asked.append((question, sorted(texts)))
        return [int(text.split()[-1]) / 10 for text in texts]  # "fact 3" scores 0.3

    local = bge_rerank.BgeReranker(lambda: score, batch_size=8)
    monkeypatch.setattr(bge_rerank, "can_run", lambda name, revision: True)
    monkeypatch.setattr(bge_rerank, "bge_reranker", lambda *settings: local)
    server("bge", key=None)  # it needs no key
    await add_facts(client, auth_headers, session_factory)

    response = await client.post(
        SEARCH, headers=auth_headers, json={"query": "which fact?", "limit": 2}
    )

    assert texts(response) == ["fact 3", "fact 2"]
    assert [item["score"] for item in response.json()["results"]] == [0.3, 0.2]
    assert asked == [("which fact?", [f"fact {n}" for n in range(4)])]
    assert network.reranked == []  # nothing went to Cohere


async def test_only_the_askers_own_text_is_sent_to_the_reranker(
    client: httpx.AsyncClient,
    register: Registrar,
    network: FakeNetwork,
    server: Any,
    session_factory: Sessions,
) -> None:
    server("cohere")
    mine, theirs = await register("a@corp.com"), await register("b@corp.com")
    await add_chunk(client, mine, session_factory, "Mine", "my own fact")
    await add_chunk(client, theirs, session_factory, "Theirs", "SECRET-SALARY")

    response = await client.post(SEARCH, headers=mine, json={"query": "salaries?", "limit": 20})

    assert texts(response) == ["my own fact"]
    assert [sent["documents"] for sent in network.reranked] == [["my own fact"]]
