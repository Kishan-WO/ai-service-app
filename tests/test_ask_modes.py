"""POST /ask in vector and hybrid mode (Day 13, task 1).

The whole request runs as in test_ask_api.py (SQLite, a fake model, a fake embedding
service). The keyword search is a fake too: SQLite cannot run it.
"""

import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from ai_service.core.config import get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services import hybrid_search as hybrid_module

from .fakes import FakeProvider, FakeRegistry
from .test_ask_api import (  # noqa: F401 (embeddings and model are fixtures)
    ANSWER,
    URL,
    FakeEmbeddings,
    Sessions,
    add_chunk,
    embeddings,
    events_of,
    model,
    stored,
)


def keyword_result(title: str, chunk_id: uuid.UUID | None = None) -> SearchResultItem:
    return SearchResultItem(
        id=chunk_id or uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=0,
        heading=title,
        text=f"text of {title}",
        score=3.0,
        metadata={"title": title},
    )


class FakeKeywords:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.found = [keyword_result("Exact name")]

    async def __call__(self, session: object, **arguments: Any) -> list[SearchResultItem]:
        self.calls.append(arguments)
        return self.found


@pytest.fixture
def keywords(monkeypatch: pytest.MonkeyPatch) -> FakeKeywords:
    fake = FakeKeywords()
    monkeypatch.setattr(hybrid_module, "keyword_search", fake)
    return fake


@pytest.fixture
async def server_mode(
    app: FastAPI,
    embeddings: FakeEmbeddings,  # noqa: F811 (its settings are the base)
) -> AsyncGenerator[Any]:
    """server_mode("hybrid") sets SEARCH_MODE. Without a call: "vector", whatever the .env
    of this machine says."""
    base = app.dependency_overrides[get_settings]()

    def choose(mode: str, candidates: int = 50) -> None:
        settings = base.model_copy(update={"SEARCH_MODE": mode, "HYBRID_CANDIDATES": candidates})
        app.dependency_overrides[get_settings] = lambda: settings

    choose("vector")
    yield choose


def cited_titles(response: httpx.Response) -> list[str]:
    return [c["title"] for c in events_of(response)[-1][1]["citations"]]


def sources_sent(provider: FakeProvider) -> str:
    return provider.requests[-1].messages[-1].content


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
    model: FakeProvider,  # noqa: F811
    keywords: FakeKeywords,
    server_mode: Any,
    session_factory: Sessions,
    server: str,
    asked: str | None,
    used: str,
) -> None:
    server_mode(server)
    await add_chunk(client, auth_headers, session_factory, "By meaning", "a fact")
    body: dict[str, Any] = {"question": "q"}
    if asked:
        body["mode"] = asked

    response = await client.post(URL, headers=auth_headers, json=body)

    events_of(response)
    assert len(keywords.calls) == (1 if used == "hybrid" else 0)
    sent = sources_sent(model)
    assert "a fact" in sent
    assert ("text of Exact name" in sent) == (used == "hybrid")


async def test_a_hybrid_follow_up_searches_words_with_the_rewritten_question(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,  # noqa: F811
    keywords: FakeKeywords,
    server_mode: Any,
) -> None:
    server_mode("hybrid")
    llm.hosted = FakeProvider("fake-hosted", texts=ANSWER)
    first = await client.post(URL, headers=auth_headers, json={"question": "What is an origin?"})
    conversation = events_of(first)[0][1]["conversation_id"]
    llm.hosted.texts = ("Why do two origins differ?",)  # also what `generate` answers

    response = await client.post(
        URL,
        headers=auth_headers,
        json={"question": "Why do they differ?", "conversation_id": conversation},
    )

    rewritten = events_of(response)[0][1]["search_query"]
    assert rewritten == "Why do two origins differ?"
    assert keywords.calls[-1]["question"] == rewritten
    assert embeddings.queries[-1] == rewritten


async def test_the_mode_is_not_kept_for_the_next_question_of_the_conversation(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,  # noqa: F811
    keywords: FakeKeywords,
    server_mode: Any,
    session_factory: Sessions,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "By meaning", "a fact")
    first = await client.post(URL, headers=auth_headers, json={"question": "q", "mode": "hybrid"})
    conversation = events_of(first)[0][1]["conversation_id"]

    second = await client.post(
        URL, headers=auth_headers, json={"question": "and?", "conversation_id": conversation}
    )

    events_of(second)
    assert len(keywords.calls) == 1  # only the first question
    assert "Exact name" not in sources_sent(model)


async def test_hybrid_asks_for_the_set_candidates_of_the_signed_in_tenant(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,  # noqa: F811
    keywords: FakeKeywords,
    server_mode: Any,
) -> None:
    server_mode("hybrid", candidates=17)
    me = (await client.get("/api/v1/auth/me", headers=auth_headers)).json()
    body = {"question": "q", "tenant_id": str(uuid.uuid4())}  # must be ignored

    events_of(await client.post(URL, headers=auth_headers, json=body))

    [call] = keywords.calls
    assert (call["tenant_id"], call["limit"]) == (uuid.UUID(me["tenant"]["id"]), 17)


async def test_the_sources_and_citations_follow_the_combined_order_and_the_limit(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,  # noqa: F811
    keywords: FakeKeywords,
    server_mode: Any,
    session_factory: Sessions,
) -> None:
    _, chunk = await add_chunk(client, auth_headers, session_factory, "In both", "shared fact")
    # the keyword search has another chunk first, then the one the vector search has too
    keywords.found = [keyword_result("Words only"), keyword_result("In both", chunk)]
    llm.hosted = FakeProvider("fake-hosted", texts=("Both [1][2].",))

    response = await client.post(
        URL, headers=auth_headers, json={"question": "q", "mode": "hybrid", "limit": 2}
    )

    assert cited_titles(response) == ["In both", "Words only"]  # in both lists comes first
    assert sources_sent(llm.hosted).count("<source id=") == 2


async def test_a_chunk_that_only_the_words_find_is_enough_to_answer(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,  # noqa: F811
    keywords: FakeKeywords,
    server_mode: Any,
) -> None:
    # this tenant has no chunk for the vector search at all
    response = await client.post(
        URL, headers=auth_headers, json={"question": "q", "mode": "hybrid"}
    )

    assert events_of(response)[0][1]["model"] == "fake-hosted"  # the model was asked
    assert "text of Exact name" in sources_sent(model)


@pytest.mark.parametrize("mode", ["both", "Hybrid", ""])
async def test_an_unknown_mode_is_refused_and_nothing_happens(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    embeddings: FakeEmbeddings,  # noqa: F811
    keywords: FakeKeywords,
    session_factory: Sessions,
    mode: str,
) -> None:
    response = await client.post(URL, headers=auth_headers, json={"question": "q", "mode": mode})

    assert response.status_code == 422
    assert (embeddings.queries, keywords.calls) == ([], [])
    assert await stored(session_factory) == (0, 0)
