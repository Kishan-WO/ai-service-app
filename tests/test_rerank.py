"""The re-ranker stage (Day 13, task 2). Every re-ranker here is a fake."""

import asyncio
import logging
import uuid
from collections.abc import Sequence

import pytest

from ai_service.schemas.search import SearchResultItem
from ai_service.services.rerank import Ranked, Reranker, RerankOutcome, rerank


def result(number: int) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.UUID(int=number),
        document_id=uuid.UUID(int=100 + number),
        chunk_index=number,
        heading=f"heading {number}",
        text="ABCD"[number - 1],
        score=0.5,
        metadata={"title": f"title {number}"},
    )


CANDIDATES = [result(number) for number in range(1, 5)]  # A B C D


class Fake:
    def __init__(
        self,
        answer: list[Ranked] | None = None,
        *,
        wait: float = 0.0,
        error: BaseException | None = None,
    ) -> None:
        self.answer = answer or []
        self.wait = wait
        self.error = error
        self.calls: list[tuple[str, list[str], int]] = []
        self.cancelled = False

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        self.calls.append((question, list(texts), top_n))
        try:
            await asyncio.sleep(self.wait)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        if self.error:
            raise self.error
        return self.answer


async def run(
    reranker: Reranker | None,
    candidates: Sequence[SearchResultItem] = CANDIDATES,
    *,
    limit: int = 2,
    timeout: float = 1.0,
) -> RerankOutcome:
    return await rerank(reranker, "the question", candidates, limit=limit, timeout=timeout)


def texts(outcome: RerankOutcome) -> str:
    return "".join(item.text for item in outcome.results)


async def test_without_a_reranker_the_search_order_is_kept() -> None:
    outcome = await run(None)

    assert (texts(outcome), outcome.reranked) == ("AB", False)
    assert [item.score for item in outcome.results] == [0.5, 0.5]


async def test_the_answer_gives_the_order_and_the_scores() -> None:
    fake = Fake([Ranked(3, 0.9), Ranked(1, 0.4)])

    outcome = await run(fake)

    assert (texts(outcome), outcome.reranked) == ("DB", True)
    assert [item.score for item in outcome.results] == [0.9, 0.4]
    # every candidate is sent, in the search's order, and only the best two are asked for
    assert fake.calls == [("the question", ["A", "B", "C", "D"], 2)]
    # the rest of each chunk is untouched, and so are the candidates
    first = outcome.results[0]
    assert first.model_dump(exclude={"score"}) == CANDIDATES[3].model_dump(exclude={"score"})
    assert [item.score for item in CANDIDATES] == [0.5] * 4


async def test_with_fewer_candidates_than_the_limit_all_are_ranked() -> None:
    fake = Fake([Ranked(1, 0.8), Ranked(0, 0.2)])

    outcome = await run(fake, CANDIDATES[:2], limit=5)

    assert (texts(outcome), outcome.reranked) == ("BA", True)
    assert fake.calls[0][2] == 2


async def test_without_candidates_nothing_is_sent() -> None:
    fake = Fake()

    outcome = await run(fake, [])

    assert (outcome.results, outcome.reranked, fake.calls) == ([], False, [])


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param([], id="nothing"),
        pytest.param([Ranked(3, 0.9)], id="too few"),
        pytest.param([Ranked(3, 0.9), Ranked(1, 0.8), Ranked(0, 0.7)], id="too many"),
        pytest.param([Ranked(3, 0.9), Ranked(3, 0.8)], id="one position twice"),
        pytest.param([Ranked(9, 0.9), Ranked(0, 0.8)], id="a position that is too high"),
        pytest.param([Ranked(-1, 0.9), Ranked(0, 0.8)], id="a negative position"),
    ],
)
async def test_an_answer_that_does_not_fit_keeps_the_search_order(answer: list[Ranked]) -> None:
    outcome = await run(Fake(answer))

    assert (texts(outcome), outcome.reranked) == ("AB", False)


async def test_a_failure_keeps_the_order_and_logs_only_its_kind(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake = Fake(error=RuntimeError("SECRET-KEY and the document text"))

    with caplog.at_level(logging.WARNING, logger="ai_service.rerank"):
        outcome = await run(fake)

    assert (texts(outcome), outcome.reranked) == ("AB", False)
    [record] = [r for r in caplog.records if r.name == "ai_service.rerank"]
    assert record.getMessage() == "re-ranking failed (RuntimeError); keeping the search order"
    assert record.exc_info is None
    assert "SECRET" not in caplog.text and "the question" not in caplog.text


async def test_a_slow_reranker_is_stopped_and_the_order_kept() -> None:
    fake = Fake([Ranked(3, 0.9), Ranked(1, 0.4)], wait=30)

    outcome = await asyncio.wait_for(run(fake, timeout=0.05), 5)  # 5 s: the test must not hang

    assert (texts(outcome), outcome.reranked) == ("AB", False)
    assert fake.cancelled  # the call was stopped, not left running


async def test_a_cancelled_request_still_cancels() -> None:
    """When the client leaves, the work must stop. It must not turn into search results."""
    fake = Fake(wait=30)
    task = asyncio.create_task(run(fake, timeout=60))
    await asyncio.sleep(0.01)

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert fake.cancelled
