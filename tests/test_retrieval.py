"""find_chunks (Day 13, task 2): candidates, then the re-ranker. Everything here is a fake."""

import asyncio
import uuid
from collections.abc import Sequence
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.core.config import Settings, get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services import retrieval as module
from ai_service.services.hybrid_search import HybridHit
from ai_service.services.rerank import Ranked, Reranker
from ai_service.services.vector_store import VectorStore

TENANT = uuid.uuid4()


def result(number: int) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.UUID(int=number),
        document_id=uuid.UUID(int=9),
        chunk_index=number,
        heading="",
        text=f"text {number}",
        score=0.5,
    )


class Fakes:
    """The session, the two searches and the re-ranker. `events` keeps the order of work."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self.vector: dict[str, Any] = {}
        self.hybrid: dict[str, Any] = {}
        self.sent: tuple[str, list[str], int] | None = None
        self.fail = False
        self.wait = 0.0

    async def commit(self) -> None:
        self.events.append("commit")

    async def search(self, **arguments: Any) -> list[SearchResultItem]:
        self.events.append("vector search")
        self.vector = arguments
        return [result(n) for n in range(1, arguments["limit"] + 1)]

    async def hybrid_search(self, session: Any, store: Any, **arguments: Any) -> list[HybridHit]:
        self.events.append("hybrid search")
        self.hybrid = {"session": session, "store": store, **arguments}
        return [HybridHit(result(n), n, None) for n in range(1, arguments["limit"] + 1)]

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        """The last candidate first."""
        self.events.append("rerank")
        self.sent = (question, list(texts), top_n)
        await asyncio.sleep(self.wait)
        if self.fail:
            raise RuntimeError("down")
        return [Ranked(len(texts) - 1 - n, 0.9 - n / 100) for n in range(top_n)]


def settings(**changes: Any) -> Settings:
    base = {"RERANK_CANDIDATES": 20, "HYBRID_CANDIDATES": 33, "RERANK_TIMEOUT_SECONDS": 1.0}
    return get_settings().model_copy(update=base | changes)


async def find(
    fakes: Fakes,
    *,
    reranking: bool,
    hybrid: bool = False,
    limit: int = 3,
    threshold: float | None = None,
    config: Settings | None = None,
) -> list[int]:
    found = await module.find_chunks(
        cast(AsyncSession, fakes),
        cast(VectorStore, fakes),
        cast(Reranker, fakes) if reranking else None,
        config or settings(),
        tenant_id=TENANT,
        question="the question",
        query_vector=[0.5],
        limit=limit,
        hybrid=hybrid,
        threshold=threshold,
    )
    return [item.chunk_index for item in found]


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    made = Fakes()
    monkeypatch.setattr(module, "hybrid_search", made.hybrid_search)
    return made


async def test_without_a_reranker_only_the_wanted_number_is_searched(fakes: Fakes) -> None:
    assert await find(fakes, reranking=False, threshold=0.4) == [1, 2, 3]

    assert fakes.vector == {
        "tenant_id": TENANT,
        "query_vector": [0.5],
        "limit": 3,
        "threshold": 0.4,
    }
    assert fakes.events == ["vector search", "commit"]
    assert fakes.hybrid == {}


@pytest.mark.parametrize(("limit", "count"), [(3, 20), (20, 20), (30, 30)])
async def test_with_a_reranker_it_chooses_from_more_candidates(
    fakes: Fakes, limit: int, count: int
) -> None:
    found = await find(fakes, reranking=True, limit=limit)

    assert fakes.vector["limit"] == count
    assert fakes.sent == ("the question", [f"text {n}" for n in range(1, count + 1)], limit)
    assert found == list(range(count, count - limit, -1))  # the re-ranker's order


async def test_the_database_is_committed_before_the_reranker_is_waited_for(
    fakes: Fakes,
) -> None:
    await find(fakes, reranking=True)

    assert fakes.events == ["vector search", "commit", "rerank"]


async def test_hybrid_gets_the_tenant_both_numbers_and_gives_plain_results(
    fakes: Fakes,
) -> None:
    found = await find(fakes, reranking=True, hybrid=True)

    assert found == [20, 19, 18]
    assert fakes.hybrid == {
        "session": fakes,
        "store": fakes,
        "tenant_id": TENANT,
        "question": "the question",
        "query_vector": [0.5],
        "limit": 20,  # RERANK_CANDIDATES come out of the combining
        "candidates": 33,  # HYBRID_CANDIDATES go into it, from each search
    }
    assert fakes.events == ["hybrid search", "commit", "rerank"]
    assert fakes.vector == {}


async def test_hybrid_without_a_reranker(fakes: Fakes) -> None:
    assert await find(fakes, reranking=False, hybrid=True) == [1, 2, 3]
    assert fakes.hybrid["limit"] == 3


@pytest.mark.parametrize("problem", ["error", "too slow"])
async def test_a_failing_reranker_gives_the_first_candidates(fakes: Fakes, problem: str) -> None:
    fakes.fail = problem == "error"
    fakes.wait = 30 if problem == "too slow" else 0
    config = settings(RERANK_TIMEOUT_SECONDS=0.05)

    found = await asyncio.wait_for(find(fakes, reranking=True, config=config), 5)

    assert found == [1, 2, 3]  # the order of the search, cut to the limit, not 20 of them
    assert "rerank" in fakes.events
