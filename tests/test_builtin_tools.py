"""The three tools (Day 16, task 2). No database and no network: both are replaced."""

import uuid
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest

from ai_service.core.config import get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.tools import builtin
from ai_service.services.tools.builtin import MAX_CHUNK_CHARACTERS, ToolContext, registry

TENANT = uuid.UUID(int=1)
Handler = Callable[[httpx.Request], httpx.Response]


def context(handler: Handler | None = None) -> ToolContext:
    @asynccontextmanager
    async def session() -> AsyncGenerator[Any]:
        yield object()

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request was expected")

    return ToolContext(
        tenant_id=TENANT,
        session_factory=session,
        store_factory=lambda _session: object(),  # type: ignore[arg-type, return-value]
        reranker=None,
        settings=get_settings(),
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler or refuse)),
    )


def chunk(text: str, title: str) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=0,
        heading="",
        text=text,
        score=0.9,
        metadata={"title": title},
    )


def fake_search(monkeypatch: pytest.MonkeyPatch, found: list[SearchResultItem]) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    async def embed(query: str, *args: object) -> list[float]:
        return [0.0]

    async def find(*args: object, **kwargs: Any) -> list[SearchResultItem]:
        seen.update(kwargs)
        return found

    monkeypatch.setattr(builtin, "embed_query", embed)
    monkeypatch.setattr(builtin, "find_chunks", find)
    return seen


def test_three_tools_and_no_trusted_value_in_a_schema() -> None:
    assert registry.names() == ["search_docs", "get_current_time", "get_exchange_rate"]
    for schema in registry.schemas():
        properties = schema["parameters"]["properties"]
        assert "ctx" not in properties and "tenant_id" not in properties


async def test_search_uses_the_tenant_of_the_login(monkeypatch: pytest.MonkeyPatch) -> None:
    found = chunk("Twelve days.", "Leave policy")
    seen = fake_search(monkeypatch, [found])

    outcome = await registry.execute("search_docs", {"query": "leave days"}, context())

    assert seen["tenant_id"] == TENANT
    assert seen["limit"] == 5
    assert outcome.result == {
        "results": [
            {
                "source": 1,
                "document_id": str(found.document_id),
                "title": "Leave policy",
                "text": "Twelve days.",
            }
        ]
    }


async def test_long_text_is_cut_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_search(monkeypatch, [chunk("a" * (MAX_CHUNK_CHARACTERS + 7), "Long")])

    outcome = await registry.execute("search_docs", {"query": "long"}, context())

    assert outcome.result["results"][0]["text"].endswith("[cut: 7 more characters]")


async def test_search_with_nothing_found(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_search(monkeypatch, [])

    outcome = await registry.execute("search_docs", {"query": "nothing"}, context())

    assert outcome.result["results"] == []


async def test_model_cannot_choose_the_tenant() -> None:
    outcome = await registry.execute(
        "search_docs", {"query": "leave", "tenant_id": str(uuid.UUID(int=2))}, context()
    )

    assert outcome.error == "invalid arguments"


async def test_current_time_has_the_indian_offset() -> None:
    outcome = await registry.execute("get_current_time", {})

    moment = datetime.fromisoformat(outcome.result["time"])
    assert moment.utcoffset() == timedelta(hours=5, minutes=30)
    assert outcome.result["weekday"] == moment.strftime("%A")


async def test_exchange_rate() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.frankfurter.dev"
        assert dict(request.url.params) == {"base": "USD", "quotes": "INR"}
        return httpx.Response(
            200, json=[{"date": "2026-12-04", "base": "USD", "quote": "INR", "rate": 92.8}]
        )

    outcome = await registry.execute(
        "get_exchange_rate", {"base": "USD", "quote": "INR"}, context(answer)
    )

    assert outcome.result == {"base": "USD", "quote": "INR", "rate": 92.8, "date": "2026-12-04"}


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(422, json={"message": "invalid currency"}), "unknown currency code"),
        (httpx.Response(500), "the rate service answered 500"),
        (httpx.Response(200, text="<html>"), "the rate service sent bad data"),
        (httpx.Response(200, json=[{"base": "USD"}]), "the rate service sent bad data"),
        (httpx.Response(200, json=[]), "no rate for this pair"),
    ],
)
async def test_exchange_rate_problems(response: httpx.Response, error: str) -> None:
    outcome = await registry.execute(
        "get_exchange_rate", {"base": "USD", "quote": "INR"}, context(lambda _: response)
    )

    assert not outcome.ok
    assert outcome.error == error


async def test_exchange_rate_network_failure() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow", request=request)

    outcome = await registry.execute(
        "get_exchange_rate", {"base": "USD", "quote": "INR"}, context(fail)
    )

    assert outcome.error == "the rate service cannot be reached"


@pytest.mark.parametrize("code", ["usd", "US", "../x", "USD&base=EUR"])
async def test_currency_code_is_checked_before_any_request(code: str) -> None:
    outcome = await registry.execute("get_exchange_rate", {"base": code, "quote": "INR"}, context())

    assert outcome.error == "invalid arguments"
