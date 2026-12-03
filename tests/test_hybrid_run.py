"""hybrid_search: what it asks of the two searches (Day 13, task 1). Both are fakes here."""

import asyncio
import uuid
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.schemas.search import SearchResultItem
from ai_service.services import hybrid_search as module
from ai_service.services.vector_store import VectorStore


def result(number: int) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.UUID(int=number),
        document_id=uuid.UUID(int=100 + number),
        chunk_index=number,
        heading="",
        text=f"chunk {number}",
        score=0.5,
    )


class Fakes:
    """The vector store and the keyword search. They note their arguments, and when each
    one starts and ends, to show whether they ran one after the other."""

    def __init__(self, vector: list[int], keyword: list[int]) -> None:
        self.vector = [result(n) for n in vector]
        self.keyword = [result(n) for n in keyword]
        self.calls: dict[str, tuple[Any, dict[str, Any]]] = {}
        self.events: list[str] = []

    async def search(self, **arguments: Any) -> list[SearchResultItem]:
        return await self._run("vector", None, arguments, self.vector)

    async def keyword_search(self, session: Any, **arguments: Any) -> list[SearchResultItem]:
        return await self._run("keyword", session, arguments, self.keyword)

    async def _run(
        self, name: str, session: Any, arguments: dict[str, Any], found: list[SearchResultItem]
    ) -> list[SearchResultItem]:
        self.calls[name] = (session, arguments)
        self.events.append(f"{name} starts")
        await asyncio.sleep(0)  # lets the other one start now, if they ran together
        self.events.append(f"{name} ends")
        return found


async def run(
    monkeypatch: pytest.MonkeyPatch, fakes: Fakes, *, limit: int, candidates: int
) -> tuple[list[module.HybridHit], uuid.UUID, object]:
    monkeypatch.setattr(module, "keyword_search", fakes.keyword_search)
    tenant, session = uuid.uuid4(), object()
    hits = await module.hybrid_search(
        cast(AsyncSession, session),
        cast(VectorStore, fakes),
        tenant_id=tenant,
        question="what is response_model?",
        query_vector=[0.25, 0.5],
        limit=limit,
        candidates=candidates,
    )
    return hits, tenant, session


async def test_both_searches_get_the_same_tenant_and_their_own_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes([1], [2])

    _, tenant, session = await run(monkeypatch, fakes, limit=5, candidates=50)

    assert fakes.calls["vector"] == (
        None,
        {"tenant_id": tenant, "query_vector": [0.25, 0.5], "limit": 50},
    )
    assert fakes.calls["keyword"] == (
        session,
        {"tenant_id": tenant, "question": "what is response_model?", "limit": 50},
    )


@pytest.mark.parametrize(("limit", "candidates", "wanted"), [(5, 50, 50), (50, 10, 50), (7, 7, 7)])
async def test_each_search_is_asked_for_enough_results(
    monkeypatch: pytest.MonkeyPatch, limit: int, candidates: int, wanted: int
) -> None:
    fakes = Fakes([], [])

    await run(monkeypatch, fakes, limit=limit, candidates=candidates)

    assert [arguments["limit"] for _, arguments in fakes.calls.values()] == [wanted, wanted]


async def test_the_two_searches_run_one_after_the_other(monkeypatch: pytest.MonkeyPatch) -> None:
    fakes = Fakes([1], [2])

    await run(monkeypatch, fakes, limit=5, candidates=50)

    assert fakes.events == ["vector starts", "vector ends", "keyword starts", "keyword ends"]


async def test_the_results_are_combined_and_cut_to_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakes = Fakes([1, 2, 3], [3, 4])

    hits, _, _ = await run(monkeypatch, fakes, limit=2, candidates=50)

    # chunk 3 is in both lists, so it comes first; then chunk 1, first in the vector list
    assert [(h.item.chunk_index, h.found_by) for h in hits] == [(3, "both"), (1, "vector")]
