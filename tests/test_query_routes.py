"""/search and /ask with QUERY_REWRITE and MULTI_QUERY (Day 13, task 3).

The whole request runs: SQLite, a fake chat model, and a fake network for the embeddings
and Cohere that fails on any other address. The keyword search is a fake too.
"""

import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from ai_service.api.deps import get_http_client
from ai_service.core.config import get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services import hybrid_search as hybrid_module
from ai_service.services.llm import LLMRequest, LLMResponse, OverloadedError
from ai_service.services.llm_types import STOP, Backend, Usage

from .conftest import Registrar
from .fakes import FakeProvider, FakeRegistry
from .test_ask_api import Sessions, add_chunk, events_of, messages

SEARCH = "/api/v1/search"
ASK = "/api/v1/ask"
ASKED = "hw use CORS pls"
REWRITTEN = "How do I use CORS?"
OTHERS = ["How is CORS used?", "Using CORS: how?"]


class Model(FakeProvider):
    """Answers each kind of helper call with its own text; streams the final answer."""

    def __init__(self) -> None:
        super().__init__("fake-hosted", texts=("An answer [1].",))
        self.replies = {
            "query_rewrite": REWRITTEN,
            "multi_query": "\n".join(OTHERS),
            "ask_rewrite": "Why do two CORS origins differ?",
        }
        self.failing: set[str] = set()
        self.helper_calls: list[LLMRequest] = []

    async def generate(self, request: LLMRequest) -> LLMResponse:
        self.helper_calls.append(request)
        if request.context.feature in self.failing:
            raise OverloadedError("busy")
        return LLMResponse(
            self.replies[request.context.feature], STOP, Usage(1, 1), "fake", "hosted"
        )

    @property
    def features(self) -> list[str]:
        return [call.context.feature for call in self.helper_calls]


class Network:
    def __init__(self) -> None:
        self.embedded: list[str] = []
        self.cannot_embed: set[str] = set()
        self.reranked: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.host == "fake-embeddings":
            text = body["input"][0]
            self.embedded.append(text)
            if text in self.cannot_embed:
                return httpx.Response(503)
            return httpx.Response(200, json={"data": [{"embedding": [1.0] * 1024}]})
        assert request.url.host == "fake-cohere", f"a real address: {request.url.host}"
        self.reranked.append(body)
        results = [{"index": n, "relevance_score": 0.5} for n in range(body["top_n"])]
        return httpx.Response(200, json={"results": results})


@pytest.fixture
def model(llm: FakeRegistry) -> Model:
    llm.hosted = Model()
    return llm.hosted


@pytest.fixture
async def network(app: FastAPI) -> AsyncGenerator[Network]:
    fake = Network()
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
        app.dependency_overrides[get_http_client] = lambda: http
        yield fake


@pytest.fixture
def keywords(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The question of every keyword search."""
    asked: list[str] = []

    async def keyword_search(session: object, **arguments: Any) -> list[SearchResultItem]:
        asked.append(arguments["question"])
        return []

    monkeypatch.setattr(hybrid_module, "keyword_search", keyword_search)
    return asked


@pytest.fixture
def server(app: FastAPI, network: Network) -> Any:
    """server(rewrite=..., multi=...) sets the flags. Without a call: both off."""

    def choose(*, rewrite: bool = False, multi: bool = False, **more: Any) -> None:
        settings = get_settings().model_copy(
            update={
                "JINA_API_KEY": SecretStr("made-up"),
                "JINA_EMBEDDING_URL": "http://fake-embeddings/v1",
                "COHERE_API_KEY": SecretStr("made-up"),
                "COHERE_RERANK_URL": "http://fake-cohere/v2/rerank",
                "RERANKER": "none",
                "SEARCH_MODE": "vector",
                "QUERY_REWRITE": rewrite,
                "MULTI_QUERY": multi,
                "MULTI_QUERY_VARIANTS": 3,
            }
            | more
        )
        app.dependency_overrides[get_settings] = lambda: settings

    choose()
    return choose


async def search(client: httpx.AsyncClient, headers: dict[str, str], **body: Any) -> httpx.Response:
    return await client.post(SEARCH, headers=headers, json={"query": ASKED} | body)


@pytest.mark.parametrize("url", [SEARCH, ASK])
async def test_with_both_flags_off_only_the_question_is_searched(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
    url: str,
) -> None:
    field = "query" if url == SEARCH else "question"

    response = await client.post(url, headers=auth_headers, json={field: ASKED})

    assert response.status_code == 200, response.text
    assert network.embedded == [ASKED]
    assert model.features == []


async def test_search_asks_for_no_model_while_the_flags_are_off(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    network: Network,
    server: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_model(backend: Backend) -> Any:
        raise AssertionError("a model was asked for")

    monkeypatch.setattr(llm, "get", no_model)

    assert (await search(client, auth_headers)).status_code == 200


@pytest.mark.parametrize(
    ("rewrite", "multi", "embedded", "features"),
    [
        (True, False, [REWRITTEN], ["query_rewrite"]),
        (False, True, [ASKED, *OTHERS], ["multi_query"]),
        (True, True, [REWRITTEN, ASKED, *OTHERS], ["query_rewrite", "multi_query"]),
    ],
)
async def test_search_embeds_and_searches_each_wording(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    keywords: list[str],
    server: Any,
    rewrite: bool,
    multi: bool,
    embedded: list[str],
    features: list[str],
) -> None:
    server(rewrite=rewrite, multi=multi)

    response = await search(client, auth_headers, mode="hybrid")

    assert response.status_code == 200, response.text
    assert response.json()["query"] == ASKED  # the answer names the user's query
    assert network.embedded == embedded
    assert keywords == embedded  # every wording is also a keyword search, in the same order
    assert model.features == features
    context = model.helper_calls[0].context
    assert context.tenant_id and context.user_id and context.request_id


async def test_the_reranker_is_asked_about_the_users_words(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
    session_factory: Sessions,
) -> None:
    server(rewrite=True, RERANKER="cohere")
    await add_chunk(client, auth_headers, session_factory, "CORS", "a fact")

    assert (await search(client, auth_headers)).status_code == 200

    assert network.embedded == [REWRITTEN]
    assert [sent["query"] for sent in network.reranked] == [ASKED]


async def test_ask_searches_the_rewrite_and_answers_the_users_question(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
    session_factory: Sessions,
) -> None:
    server(rewrite=True)
    await add_chunk(client, auth_headers, session_factory, "CORS", "a fact")

    response = await client.post(ASK, headers=auth_headers, json={"question": ASKED})

    assert events_of(response)[0][1]["search_query"] == REWRITTEN
    assert network.embedded == [REWRITTEN]
    prompt = model.requests[-1].messages[-1].content
    assert prompt.endswith(f"Question: {ASKED}") and REWRITTEN not in prompt
    assert (await messages(session_factory))[0][1] == ASKED


async def test_a_follow_up_is_not_rewritten_twice(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
) -> None:
    server(rewrite=True, multi=True)
    first = await client.post(ASK, headers=auth_headers, json={"question": ASKED})
    conversation = events_of(first)[0][1]["conversation_id"]
    model.helper_calls.clear()
    network.embedded.clear()
    standalone = model.replies["ask_rewrite"]
    model.replies["multi_query"] = "How do CORS origins differ?"

    response = await client.post(
        ASK,
        headers=auth_headers,
        json={"question": "why?", "conversation_id": conversation},
    )

    assert events_of(response)[0][1]["search_query"] == standalone
    assert model.features == ["ask_rewrite", "multi_query"]  # no query_rewrite
    assert network.embedded == [standalone, "How do CORS origins differ?"]


@pytest.mark.parametrize("url", [SEARCH, ASK])
@pytest.mark.parametrize("failing", ["query_rewrite", "multi_query"])
async def test_a_failing_helper_call_still_searches_the_question(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
    url: str,
    failing: str,
) -> None:
    server(rewrite=failing == "query_rewrite", multi=failing == "multi_query")
    model.failing = {failing}
    field = "query" if url == SEARCH else "question"

    response = await client.post(url, headers=auth_headers, json={field: ASKED})

    assert response.status_code == 200, response.text
    assert network.embedded == [ASKED]


async def test_a_wording_that_cannot_be_embedded_is_left_out(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    keywords: list[str],
    server: Any,
) -> None:
    server(multi=True)
    network.cannot_embed = {OTHERS[0]}

    response = await search(client, auth_headers, mode="hybrid")

    assert response.status_code == 200, response.text
    assert keywords == [ASKED, OTHERS[1]]


async def test_a_rewrite_that_cannot_be_embedded_searches_the_question(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    keywords: list[str],
    server: Any,
) -> None:
    server(rewrite=True)
    network.cannot_embed = {REWRITTEN}

    response = await search(client, auth_headers, mode="hybrid")

    assert response.status_code == 200, response.text
    assert network.embedded == [REWRITTEN, ASKED]
    assert keywords == [ASKED]


async def test_when_the_question_cannot_be_embedded_the_request_fails_as_before(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
) -> None:
    server(multi=True)
    network.cannot_embed = {ASKED}

    response = await search(client, auth_headers)

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "EMBEDDING_SERVICE_ERROR"
    assert model.features == []  # no model call was paid for


@pytest.mark.parametrize(
    ("headers_of", "body", "status"),
    [("nobody", {}, 401), ("me", {"mode": "hybrid", "threshold": 0.4}, 422)],
)
async def test_a_refused_request_calls_no_service(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: Model,
    network: Network,
    server: Any,
    headers_of: str,
    body: dict[str, Any],
    status: int,
) -> None:
    server(rewrite=True, multi=True)

    response = await search(client, auth_headers if headers_of == "me" else {}, **body)

    assert response.status_code == status
    assert (model.features, network.embedded) == ([], [])


async def test_every_wording_searches_only_the_askers_documents(
    client: httpx.AsyncClient,
    register: Registrar,
    model: Model,
    network: Network,
    server: Any,
    session_factory: Sessions,
) -> None:
    server(rewrite=True, multi=True)
    mine, theirs = await register("a@corp.com"), await register("b@corp.com")
    await add_chunk(client, mine, session_factory, "Mine", "my own fact")
    await add_chunk(client, theirs, session_factory, "Theirs", "SECRET-SALARY")

    response = await search(client, mine, limit=20)

    assert [r["text"] for r in response.json()["results"]] == ["my own fact"]
