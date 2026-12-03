"""POST /ask from end to end (Day 12, task 1): SQLite, a fake model and a fake embedding
service. The search runs on the SQLite fallback of `search_chunks`, not on pgvector."""

import json
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.api.deps import get_http_client
from ai_service.core import tracing
from ai_service.core.config import get_settings
from ai_service.db.models import Chunk, Conversation, Document, Message
from ai_service.services.ask_service import NO_ANSWER

from .conftest import Registrar
from .fakes import FakeProvider, FakeRegistry
from .test_tracing import FakeClient

URL = "/api/v1/ask"
Sessions = async_sessionmaker[AsyncSession]
ANSWER = ("An origin ", "has three parts. [1]")


class FakeEmbeddings:
    """The embedding service for search queries. Anything but this fake host is refused."""

    def __init__(self) -> None:
        self.queries: list[str] = []
        self.status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "fake-embeddings"
        body = json.loads(request.content)
        assert body["task"] == "retrieval.query"
        self.queries.append(body["input"][0])
        if self.status != 200:
            return httpx.Response(self.status)
        return httpx.Response(200, json={"data": [{"embedding": [1.0] * 1024}]})


@pytest.fixture
async def embeddings(app: FastAPI) -> AsyncGenerator[FakeEmbeddings]:
    fake = FakeEmbeddings()
    settings = get_settings().model_copy(
        update={
            "JINA_API_KEY": SecretStr("fake"),
            "JINA_EMBEDDING_URL": "http://fake-embeddings/v1",
        }
    )
    app.dependency_overrides[get_settings] = lambda: settings
    async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
        app.dependency_overrides[get_http_client] = lambda: http
        yield fake


@pytest.fixture
def model(llm: FakeRegistry) -> FakeProvider:
    llm.hosted = FakeProvider("fake-hosted", texts=ANSWER)
    return llm.hosted


async def add_chunk(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    sessions: Sessions,
    title: str,
    text: str,
    **metadata: object,
) -> tuple[uuid.UUID, uuid.UUID]:
    """A searchable chunk for this tenant. Returns (document id, chunk id)."""
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    tenant = uuid.UUID(me["tenant"]["id"])
    async with sessions() as session:
        document = Document(
            tenant_id=tenant,
            title=title,
            source=f"{title}.md",
            content=text,
            content_hash=uuid.uuid4().hex,
            metadata_json={},
        )
        session.add(document)
        await session.flush()
        chunk = Chunk(
            id=uuid.uuid4(),
            tenant_id=tenant,
            document_id=document.id,
            chunk_index=0,
            heading=title,
            text=text,
            text_hash=uuid.uuid4().hex,
            embedding=[1.0] * 1024,
            embedding_model="fake",
            metadata_json={"title": title, **metadata},
        )
        session.add(chunk)
        await session.commit()
        return document.id, chunk.id


def events_of(response: httpx.Response) -> list[tuple[str, dict[str, Any]]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    found = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


async def messages(sessions: Sessions) -> list[tuple[str, str, str, str | None]]:
    async with sessions() as session:
        rows = await session.scalars(select(Message).order_by(Message.id))
        return [(m.role, m.content, m.status, m.model) for m in rows]


async def stored(sessions: Sessions) -> tuple[int, int]:
    async with sessions() as session:
        conversations = list(await session.scalars(select(Conversation.id)))
        return len(conversations), len(await messages(sessions))


async def test_an_answer_is_streamed_and_ends_with_its_citations(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    document, chunk = await add_chunk(
        client, auth_headers, session_factory, "CORS", "An origin is ...", page_start=2, page_end=3
    )
    response = await client.post(URL, headers=auth_headers, json={"question": "What is an origin?"})
    events = events_of(response)

    assert [name for name, _ in events] == ["start", "token", "token", "done"]
    start, done = events[0][1], events[-1][1]
    assert start["search_query"] == "What is an origin?" and start["model"] == "fake-hosted"
    assert response.headers["x-conversation-id"] == start["conversation_id"]
    assert "".join(data["text"] for name, data in events if name == "token") == "".join(ANSWER)
    assert done["citations"] == [
        {
            "number": 1,
            "chunk_id": str(chunk),
            "document_id": str(document),
            "title": "CORS",
            "page_start": 2,
            "page_end": 3,
        }
    ]
    assert done["invalid_citations"] == []
    assert embeddings.queries == ["What is an origin?"]
    [request] = model.requests
    assert [m.role for m in request.messages] == ["system", "user"]
    assert '<source id="1" title="CORS">\nAn origin is ...' in request.messages[1].content
    assert (request.context.feature, request.context.prompt_name) == ("ask", "ask")
    assert await messages(session_factory) == [
        ("user", "What is an origin?", "complete", None),
        ("assistant", "".join(ANSWER), "complete", "fake-hosted"),
    ]


async def test_a_follow_up_searches_with_the_rewrite_and_keeps_the_users_words(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "CORS", "An origin is ...")
    llm.hosted = FakeProvider("fake-hosted", texts=ANSWER)
    first = await client.post(URL, headers=auth_headers, json={"question": "What is an origin?"})
    conversation = events_of(first)[0][1]["conversation_id"]
    llm.hosted.texts = ("Why do two origins differ?",)  # also what `generate` answers

    response = await client.post(
        URL,
        headers=auth_headers,
        json={"question": "Why do they differ?", "conversation_id": conversation},
    )
    start = events_of(response)[0][1]
    assert start["search_query"] == "Why do two origins differ?"
    assert start["conversation_id"] == conversation
    assert embeddings.queries[-1] == "Why do two origins differ?"
    request = llm.hosted.requests[-1]
    assert [m.role for m in request.messages] == ["system", "user", "assistant", "user"]
    assert request.messages[2].content == "An origin has three parts."  # without the old [1]
    assert request.messages[3].content.endswith("Question: Why do they differ?")
    assert [m[1] for m in await messages(session_factory)][2] == "Why do they differ?"


async def test_only_the_askers_own_documents_are_used(
    client: httpx.AsyncClient,
    register: Registrar,
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    mine, theirs = await register("a@corp.com"), await register("b@corp.com")
    await add_chunk(client, mine, session_factory, "Mine", "my own fact")
    await add_chunk(client, theirs, session_factory, "Theirs", "SECRET-SALARY")
    events = events_of(
        await client.post(URL, headers=mine, json={"question": "salaries?", "limit": 20})
    )
    assert [c["title"] for c in events[-1][1]["citations"]] == ["Mine"]
    sent = "".join(m.content for m in model.requests[0].messages)
    assert "my own fact" in sent and "SECRET-SALARY" not in sent


async def test_the_limit_is_the_number_of_sources(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    for number in range(4):
        await add_chunk(client, auth_headers, session_factory, f"Doc {number}", f"fact {number}")
    model.texts = ("All of them [1][2][3][4].",)
    response = await client.post(URL, headers=auth_headers, json={"question": "q", "limit": 3})
    done = events_of(response)[-1][1]
    assert [c["number"] for c in done["citations"]] == [1, 2, 3]
    assert done["invalid_citations"] == [4]  # only 3 sources were retrieved
    assert model.requests[0].messages[-1].content.count("<source id=") == 3


async def test_done_lists_only_what_was_cited_and_flags_the_rest_without_changing_the_answer(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    for number in range(3):
        await add_chunk(client, auth_headers, session_factory, f"Doc {number}", f"fact {number}")
    # the number is split over two pieces: only the whole answer shows it
    pieces = ("Right [", "2]. Wrong [9", "].")
    llm.hosted = FakeProvider("fake-hosted", texts=pieces)
    events = events_of(await client.post(URL, headers=auth_headers, json={"question": "q"}))
    done = events[-1][1]
    assert [c["number"] for c in done["citations"]] == [2]
    assert done["invalid_citations"] == [9]
    assert "".join(d["text"] for name, d in events if name == "token") == "".join(pieces)
    assert (await messages(session_factory))[1][1] == "".join(pieces)  # flagged, not removed


async def test_a_refusal_cites_nothing_even_though_sources_were_found(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "Other", "something else")
    llm.hosted = FakeProvider("fake-hosted", texts=(NO_ANSWER,))
    done = events_of(await client.post(URL, headers=auth_headers, json={"question": "q"}))[-1][1]
    assert done["citations"] == [] and done["invalid_citations"] == []


async def test_with_nothing_to_search_it_says_so_without_calling_the_model(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    events = events_of(await client.post(URL, headers=auth_headers, json={"question": "q"}))
    assert [data.get("text") for name, data in events if name == "token"] == [NO_ANSWER]
    assert events[0][1]["model"] == "none"
    assert events[-1][1]["citations"] == [] and events[-1][1]["invalid_citations"] == []
    assert model.requests == []
    assert (await messages(session_factory))[1] == ("assistant", NO_ANSWER, "complete", "none")


async def test_another_tenants_conversation_looks_missing(
    client: httpx.AsyncClient,
    register: Registrar,
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    owner, other = await register("a@corp.com"), await register("b@corp.com")
    first = await client.post(URL, headers=owner, json={"question": "my private question"})
    conversation = events_of(first)[0][1]["conversation_id"]
    before, queries = await stored(session_factory), len(embeddings.queries)

    response = await client.post(
        URL, headers=other, json={"question": "and?", "conversation_id": conversation}
    )
    assert (response.status_code, response.json()["error"]["code"]) == (
        404,
        "CONVERSATION_NOT_FOUND",
    )
    assert "private" not in response.text
    assert await stored(session_factory) == before and len(embeddings.queries) == queries


@pytest.mark.parametrize("failing", ["model", "embeddings"])
async def test_a_service_that_is_down_is_a_502_and_stores_nothing(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
    failing: str,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "CORS", "text")
    llm.hosted = FakeProvider("down", fail_before_first=failing == "model")
    if failing == "embeddings":
        embeddings.status = 500
    response = await client.post(URL, headers=auth_headers, json={"question": "q"})
    code = "LLM_UNAVAILABLE" if failing == "model" else "EMBEDDING_SERVICE_ERROR"
    assert (response.status_code, response.json()["error"]["code"]) == (502, code)
    assert await stored(session_factory) == (0, 0)


async def test_a_stream_that_breaks_sends_an_error_and_keeps_the_part(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
) -> None:
    await add_chunk(client, auth_headers, session_factory, "CORS", "text")
    llm.hosted = FakeProvider("fake-hosted", texts=ANSWER, fail_at=1)
    events = events_of(await client.post(URL, headers=auth_headers, json={"question": "q"}))
    assert [name for name, _ in events] == ["start", "token", "error"]
    assert (await messages(session_factory))[1][1:3] == ("An origin ", "error")
    assert llm.hosted.closed


async def test_no_login_and_a_blank_question_are_refused(
    client: httpx.AsyncClient, auth_headers: dict[str, str], embeddings: FakeEmbeddings
) -> None:
    assert (await client.post(URL, json={"question": "q"})).status_code == 401
    blank = await client.post(URL, headers=auth_headers, json={"question": "   "})
    assert blank.status_code == 422
    assert embeddings.queries == []


async def test_a_chat_answer_has_no_ask_fields(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> None:
    """/chat uses the same stream; the new optional fields must not appear there."""
    response = await client.post("/api/v1/chat", headers=auth_headers, json={"message": "hi"})
    events = events_of(response)
    assert "search_query" not in events[0][1] and "citations" not in events[-1][1]


async def test_an_ask_makes_one_trace_with_a_span_for_each_stage(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,
    embeddings: FakeEmbeddings,
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    traces = FakeClient()
    monkeypatch.setattr(tracing, "build_client", lambda settings: traces)
    tracing.get_tracer.cache_clear()
    try:
        _, chunk = await add_chunk(
            client, auth_headers, session_factory, "CORS", "An origin is ..."
        )
        response = await client.post(
            URL, headers=auth_headers, json={"question": "What is an origin?"}
        )
        events_of(response)
    finally:
        tracing.get_tracer.cache_clear()

    by_name = {span["start"]["name"]: span for span in traces.spans}
    root = by_name["POST /api/v1/ask"]
    assert root["parent"] is None
    assert root["updates"][-1]["output"]["status_code"] == 200
    assert by_name["embedding"]["parent"] == root["start"]["name"]
    assert by_name["retrieval"]["parent"] == root["start"]["name"]
    assert by_name["rerank"]["parent"] == "retrieval"
    # what a person debugging a bad answer needs: the query and the chunks that were found
    assert by_name["retrieval"]["start"]["input"]["query"] == "What is an origin?"
    found = [item["chunk_id"] for item in by_name["retrieval"]["updates"][0]["output"]]
    assert found == [str(chunk)]
    # ids and scores only: no text of a chunk is in any span
    assert "An origin is" not in str([span for span in traces.spans if span is not root])


async def test_other_routes_are_not_traced(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    traces = FakeClient()
    monkeypatch.setattr(tracing, "build_client", lambda settings: traces)
    tracing.get_tracer.cache_clear()
    try:
        await client.get("/health")
        await client.get("/api/v1/auth/me", headers=auth_headers)
    finally:
        tracing.get_tracer.cache_clear()
    assert traces.spans == []
