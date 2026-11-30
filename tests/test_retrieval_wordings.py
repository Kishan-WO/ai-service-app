"""find_chunks with several wordings (Day 13, task 3). Everything here is a fake."""

import uuid
from collections.abc import Sequence
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.schemas.search import SearchResultItem
from ai_service.services import retrieval as module
from ai_service.services.hybrid_search import HybridHit
from ai_service.services.rerank import Ranked, Reranker
from ai_service.services.retrieval import Wording, merge_wordings
from ai_service.services.vector_store import VectorStore

from .test_retrieval import settings

TENANT = uuid.uuid4()
# what each wording finds, by the first number of its vector (or its text, in hybrid)
FOUND = {1.0: "ABC", 2.0: "CAD", 3.0: "ECF"}


def result(name: str, score: float = 0.5) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.UUID(int=ord(name)),
        document_id=uuid.UUID(int=9),
        chunk_index=0,
        heading="",
        text=name,
        score=score,
    )


def listed(names: str) -> list[SearchResultItem]:
    return [result(name, 0.9 - place / 10) for place, name in enumerate(names)]


def names(results: Sequence[SearchResultItem]) -> str:
    return "".join(item.text for item in results)


class Fakes:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.vector: list[dict[str, Any]] = []
        self.hybrid: list[dict[str, Any]] = []
        self.asked: tuple[str, str, int] | None = None

    async def commit(self) -> None:
        self.events.append("commit")

    async def search(self, **arguments: Any) -> list[SearchResultItem]:
        self.events.append("search")
        self.vector.append(arguments)
        return listed(FOUND[arguments["query_vector"][0]][: arguments["limit"]])

    async def hybrid_search(self, session: Any, store: Any, **arguments: Any) -> list[HybridHit]:
        self.events.append("search")
        self.hybrid.append(arguments)
        found = listed(FOUND[arguments["query_vector"][0]][: arguments["limit"]])
        return [HybridHit(item, place, None) for place, item in enumerate(found, 1)]

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        self.events.append("rerank")
        self.asked = (question, "".join(texts), top_n)
        return [Ranked(n, 1.0) for n in range(top_n)]


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    made = Fakes()
    monkeypatch.setattr(module, "hybrid_search", made.hybrid_search)
    return made


async def find(
    fakes: Fakes,
    *,
    wordings: int = 3,
    limit: int = 3,
    hybrid: bool = False,
    reranking: bool = False,
    **more: Any,
) -> list[SearchResultItem]:
    return await module.find_chunks(
        cast(AsyncSession, fakes),
        cast(VectorStore, fakes),
        cast(Reranker, fakes) if reranking else None,
        settings(RERANK_CANDIDATES=3),
        tenant_id=TENANT,
        question="first wording",
        query_vector=[1.0],
        limit=limit,
        hybrid=hybrid,
        other_wordings=[Wording(f"wording {n}", [float(n)]) for n in range(2, wordings + 1)],
        **more,
    )


def test_merging_orders_by_rrf_and_keeps_each_chunk_once() -> None:
    merged = merge_wordings([listed("ABC"), listed("CAD"), listed("ECF")], 10)

    # C is in all three, A in two; E is first in one list, B second in one;
    # D and F are both third in one list
    assert names(merged) == "CAEBDF"
    assert merged[0].score == pytest.approx(1 / 63 + 1 / 61 + 1 / 62)
    assert names(merge_wordings([listed("ABC"), listed("CAD")], 2)) == "AC"
    assert merge_wordings([[], []], 5) == []


async def test_one_wording_keeps_the_scores_of_the_search(fakes: Fakes) -> None:
    found = await find(fakes, wordings=1)

    assert (names(found), [r.score for r in found]) == ("ABC", [0.9, 0.8, 0.7])
    assert len(fakes.vector) == 1


async def test_each_wording_is_searched_for_the_same_tenant_with_the_same_settings(
    fakes: Fakes,
) -> None:
    found = await find(fakes, threshold=0.4)

    assert names(found) == "CAE"
    assert [call["query_vector"] for call in fakes.vector] == [[1.0], [2.0], [3.0]]
    assert {(c["tenant_id"], c["limit"], c["threshold"]) for c in fakes.vector} == {
        (TENANT, 3, 0.4)
    }
    assert fakes.events == ["search", "search", "search", "commit"]


async def test_in_hybrid_each_wording_gives_its_own_text_to_the_keyword_search(
    fakes: Fakes,
) -> None:
    found = await find(fakes, hybrid=True)

    assert names(found) == "CAE"
    assert [(c["question"], c["query_vector"]) for c in fakes.hybrid] == [
        ("first wording", [1.0]),
        ("wording 2", [2.0]),
        ("wording 3", [3.0]),
    ]
    assert {c["tenant_id"] for c in fakes.hybrid} == {TENANT}


@pytest.mark.parametrize(
    ("given", "asked"), [("the user's words", "the user's words"), (None, "first wording")]
)
async def test_the_reranker_gets_the_merged_candidates_and_the_question_for_it(
    fakes: Fakes, given: str | None, asked: str
) -> None:
    await find(fakes, reranking=True, limit=2, rerank_question=given)

    assert fakes.asked == (asked, "CAE", 2)  # 3 candidates out of the merge, 2 wanted
    assert fakes.events == ["search", "search", "search", "commit", "rerank"]


async def test_wordings_that_find_nothing_change_nothing_but_the_scores(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(FOUND, 2.0, "")  # the second wording finds nothing

    alone = await find(fakes, wordings=1)
    with_empty = await find(fakes, wordings=2)

    assert names(with_empty) == names(alone) == "ABC"
    assert [r.score for r in alone] == [0.9, 0.8, 0.7]  # the search's own scores
    assert [r.score for r in with_empty] == [pytest.approx(1 / (60 + n)) for n in (1, 2, 3)]
