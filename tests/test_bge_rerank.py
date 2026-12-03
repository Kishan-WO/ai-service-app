"""The local BGE re-ranker (Day 13, task 2) with a fake model: no torch, no model files."""

import asyncio
import importlib.util
import threading
import time
import uuid
from collections.abc import Sequence
from typing import Any

import huggingface_hub
import pytest

from ai_service.schemas.search import SearchResultItem
from ai_service.services import bge_rerank
from ai_service.services.bge_rerank import BgeBusyError, BgeReranker, Scorer
from ai_service.services.rerank import Ranked, rerank


class FakeModel:
    """Scores a text with the number it is. Can be made to wait inside a batch."""

    def __init__(self) -> None:
        self.loads = 0
        self.batches: list[list[str]] = []
        self.questions: list[str] = []
        self.go = threading.Event()
        self.go.set()
        self.inside = threading.Event()

    def load(self) -> Scorer:
        self.loads += 1
        return self.score

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        self.questions.append(question)
        self.batches.append(list(texts))
        self.inside.set()
        assert self.go.wait(5), "the test did not let the model continue"
        return [float(text) for text in texts]


def wait_until_free(reranker: BgeReranker) -> None:
    """Until the scoring thread has finished. It is not awaited after a time-out."""
    for _ in range(500):
        if not reranker._one_at_a_time.locked():
            return
        time.sleep(0.01)
    raise AssertionError("the model stayed busy")


def candidate(text: str) -> SearchResultItem:
    number = uuid.uuid4()
    return SearchResultItem(
        id=number, document_id=number, chunk_index=0, heading="", text=text, score=1.0
    )


async def test_the_best_come_first_over_all_batches() -> None:
    model = FakeModel()
    reranker = BgeReranker(model.load, batch_size=2)

    ranked = await reranker.rank("q", ["1", "5", "2", "9", "3"], top_n=3)

    assert ranked == [Ranked(3, 9.0), Ranked(1, 5.0), Ranked(4, 3.0)]
    assert model.batches == [["1", "5"], ["2", "9"], ["3"]]
    assert model.questions == ["q", "q", "q"]


async def test_equal_scores_keep_the_order_of_the_search() -> None:
    reranker = BgeReranker(FakeModel().load, batch_size=8)

    ranked = await reranker.rank("q", ["2", "7", "7", "2"], top_n=4)

    assert [item.index for item in ranked] == [1, 2, 0, 3]


async def test_the_model_is_loaded_once_and_only_when_first_needed() -> None:
    model = FakeModel()
    reranker = BgeReranker(model.load, batch_size=8)
    assert model.loads == 0

    await reranker.rank("q", ["1"], top_n=1)
    await reranker.rank("q", ["2"], top_n=1)

    assert model.loads == 1


async def test_after_a_time_out_no_further_batch_is_scored() -> None:
    model = FakeModel()
    model.go.clear()  # the first batch does not finish yet
    reranker = BgeReranker(model.load, batch_size=1)
    candidates = [candidate("1"), candidate("2"), candidate("3")]

    outcome = await rerank(reranker, "q", candidates, limit=3, timeout=0.2)

    assert not outcome.reranked
    assert [item.text for item in outcome.results] == ["1", "2", "3"]
    model.go.set()
    wait_until_free(reranker)
    assert model.batches == [["1"]]


async def test_while_one_question_is_scored_another_fails_at_once() -> None:
    model = FakeModel()
    model.go.clear()
    reranker = BgeReranker(model.load, batch_size=8)
    first = asyncio.create_task(reranker.rank("first", ["1"], top_n=1))
    assert await asyncio.to_thread(model.inside.wait, 5)

    with pytest.raises(BgeBusyError):
        await asyncio.wait_for(reranker.rank("second", ["2"], top_n=1), 2)

    model.go.set()
    assert await first == [Ranked(0, 1.0)]
    assert await reranker.rank("third", ["3"], top_n=1) == [Ranked(0, 3.0)]
    assert model.questions == ["first", "third"]


async def test_a_slow_first_load_is_kept_for_the_next_question() -> None:
    model = FakeModel()
    release = threading.Event()

    def slow_load() -> Scorer:
        assert release.wait(5)
        return model.load()

    reranker = BgeReranker(slow_load, batch_size=8)

    outcome = await rerank(reranker, "q", [candidate("1")], limit=1, timeout=0.2)
    release.set()
    wait_until_free(reranker)

    assert not outcome.reranked
    assert model.batches == []  # nobody was waiting any more
    assert await reranker.rank("q", ["4"], top_n=1) == [Ranked(0, 4.0)]
    assert model.loads == 1


async def test_a_failed_load_does_not_leave_it_busy() -> None:
    model = FakeModel()
    attempts: list[int] = []

    def load() -> Scorer:
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("no such file")
        return model.load()

    reranker = BgeReranker(load, batch_size=8)

    with pytest.raises(OSError):
        await reranker.rank("q", ["1"], top_n=1)

    assert await reranker.rank("q", ["2"], top_n=1) == [Ranked(0, 2.0)]


@pytest.mark.parametrize(
    ("installed", "cached", "expected"),
    [
        ({"torch", "transformers"}, "C:/cache/model.safetensors", True),
        ({"torch"}, "C:/cache/model.safetensors", False),
        ({"transformers"}, "C:/cache/model.safetensors", False),
        ({"torch", "transformers"}, None, False),
        ({"torch", "transformers"}, object(), False),  # "known to be missing"
    ],
)
def test_can_run_needs_both_packages_and_the_weights(
    monkeypatch: pytest.MonkeyPatch, installed: set[str], cached: object, expected: bool
) -> None:
    asked: list[Any] = []

    def look(model: str, filename: str, *, revision: str) -> object:
        asked.append((model, filename, revision))
        return cached

    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name: object() if name in installed else None,
    )
    monkeypatch.setattr(huggingface_hub, "try_to_load_from_cache", look)

    assert bge_rerank.can_run("some/model", "abc") is expected
    if len(installed) == 2:
        assert asked == [("some/model", "model.safetensors", "abc")]


def test_one_reranker_for_the_same_settings() -> None:
    first = bge_rerank.bge_reranker("some/model", "abc", 512, 8)

    assert bge_rerank.bge_reranker("some/model", "abc", 512, 8) is first
    assert bge_rerank.bge_reranker("some/model", "abc", 256, 8) is not first
