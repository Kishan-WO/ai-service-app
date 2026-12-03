"""The Cohere re-ranker (Day 13, task 2). The network is a fake: nothing reaches Cohere."""

import json
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from ai_service.core.config import Settings, get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.cohere_rerank import CohereReranker
from ai_service.services.rerank import Ranked, rerank

KEY = "made-up-key-123"
URL = "http://fake-cohere/v2/rerank"
ANSWER = {
    "id": "x",
    "results": [{"index": 2, "relevance_score": 0.91}, {"index": 0, "relevance_score": 0.2}],
    "meta": {"billed_units": {"search_units": 1}},
}


class FakeCohere:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.reply: Callable[[], httpx.Response] = lambda: httpx.Response(200, json=ANSWER)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "fake-cohere", f"a real address: {request.url.host}"
        self.requests.append(request)
        return self.reply()


@pytest.fixture
def cohere() -> FakeCohere:
    return FakeCohere()


@pytest.fixture
async def client(cohere: FakeCohere) -> AsyncIterator[CohereReranker]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(cohere)) as http:
        yield CohereReranker(http, api_key=SecretStr(KEY), model="fake-model", url=URL)


def candidates() -> list[SearchResultItem]:
    return [
        SearchResultItem(
            id=uuid.UUID(int=n),
            document_id=uuid.UUID(int=100 + n),
            chunk_index=n,
            heading="",
            text=text,
            score=0.5,
        )
        for n, text in enumerate(("first text", "second text", "तीसरा text"), 1)
    ]


async def test_one_request_in_the_documented_shape(
    client: CohereReranker, cohere: FakeCohere
) -> None:
    ranked = await client.rank("the question", ["a", "b", "c"], top_n=2)

    assert ranked == [Ranked(2, 0.91), Ranked(0, 0.2)]
    [request] = cohere.requests
    assert (request.method, str(request.url)) == ("POST", URL)
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content) == {
        "model": "fake-model",
        "query": "the question",
        "documents": ["a", "b", "c"],
        "top_n": 2,
    }


@pytest.mark.parametrize("status", [401, 429, 500, 503])
async def test_a_refusal_raises_once_and_logs_only_its_number(
    client: CohereReranker, cohere: FakeCohere, caplog: pytest.LogCaptureFixture, status: int
) -> None:
    cohere.reply = lambda: httpx.Response(status, json={"message": "SECRET detail"})

    with caplog.at_level(logging.DEBUG), pytest.raises(httpx.HTTPStatusError):
        await client.rank("private question", ["private text"], top_n=1)

    assert len(cohere.requests) == 1  # nothing is retried
    ours = [r.getMessage() for r in caplog.records if r.name == "ai_service.rerank"]
    assert ours == [f"cohere re-rank refused: HTTP {status}"]
    for secret in (KEY, "private", "SECRET"):
        assert secret not in caplog.text


@pytest.mark.parametrize(
    "reply",
    [
        pytest.param(httpx.Response(200, text="<html>"), id="not JSON"),
        pytest.param(httpx.Response(200, json={}), id="no results"),
        pytest.param(httpx.Response(200, json={"results": [{"index": 0}]}), id="no score"),
        pytest.param(
            httpx.Response(200, json={"results": [{"index": "x", "relevance_score": 1}]}),
            id="an index that is not a number",
        ),
        pytest.param(httpx.Response(200, json=ANSWER), id="positions that were not sent"),
    ],
)
async def test_an_answer_that_cannot_be_used_keeps_the_search_order(
    client: CohereReranker, cohere: FakeCohere, reply: httpx.Response
) -> None:
    cohere.reply = lambda: reply

    outcome = await rerank(client, "q", candidates()[:2], limit=2, timeout=1)

    assert ([r.chunk_index for r in outcome.results], outcome.reranked) == ([1, 2], False)


async def test_a_network_error_keeps_the_search_order(
    client: CohereReranker, cohere: FakeCohere
) -> None:
    def broken() -> httpx.Response:
        raise httpx.ConnectError("no network")

    cohere.reply = broken

    outcome = await rerank(client, "q", candidates(), limit=2, timeout=1)

    assert ([r.chunk_index for r in outcome.results], outcome.reranked) == ([1, 2], False)


async def test_through_the_stage_the_texts_go_in_order_and_come_back_reordered(
    client: CohereReranker, cohere: FakeCohere, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        outcome = await rerank(client, "q", candidates(), limit=2, timeout=1)

    assert outcome.reranked
    assert [(r.chunk_index, r.score) for r in outcome.results] == [(3, 0.91), (1, 0.2)]
    sent: dict[str, Any] = json.loads(cohere.requests[0].content)
    assert sent["documents"] == ["first text", "second text", "तीसरा text"]
    assert sent["top_n"] == 2
    assert KEY not in caplog.text


def test_the_settings_have_working_defaults_and_refuse_a_zero_wait() -> None:
    fields = Settings.model_fields
    assert fields["COHERE_RERANK_URL"].default == "https://api.cohere.com/v2/rerank"
    assert fields["COHERE_RERANK_MODEL"].default == "rerank-v5.0-fast"
    assert fields["RERANK_TIMEOUT_SECONDS"].default == 3.0
    base = get_settings().model_dump()
    for wrong in (0, -1):
        with pytest.raises(ValidationError):
            Settings.model_validate({**base, "RERANK_TIMEOUT_SECONDS": wrong})
