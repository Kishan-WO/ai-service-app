"""Combining the vector and keyword results (Day 13, task 1). No database and no network."""

import uuid

import pytest

from ai_service.schemas.search import SearchResultItem
from ai_service.services.hybrid_search import HybridHit, combine


def result(number: int, score: float = 0.5) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.UUID(int=number),
        document_id=uuid.UUID(int=100 + number),
        chunk_index=number,
        heading=f"heading {number}",
        text=f"chunk {number}",
        score=score,
        metadata={"title": f"title {number}"},
    )


A, B, C, D, E, F = (result(number) for number in range(1, 7))


def names(hits: list[HybridHit]) -> str:
    return "".join("ABCDEF"[hit.item.chunk_index - 1] for hit in hits)


def test_the_order_of_the_worked_example() -> None:
    hits = combine([A, B, C, D], [C, A, E, F], limit=10)

    assert names(hits) == "ACBEDF"
    assert hits[0].item.score == pytest.approx(1 / 61 + 1 / 62)
    assert hits[2].item.score == pytest.approx(1 / 62)


def test_each_hit_says_which_search_found_it_and_where() -> None:
    hits = combine([A, B, C, D], [C, A, E, F], limit=4)

    assert [(h.found_by, h.vector_rank, h.keyword_rank) for h in hits] == [
        ("both", 1, 2),  # A
        ("both", 3, 1),  # C
        ("vector", 2, None),  # B
        ("keyword", None, 3),  # E
    ]


@pytest.mark.parametrize("limit", [1, 3, 6])
def test_only_the_best_are_kept(limit: int) -> None:
    hits = combine([A, B, C, D], [C, A, E, F], limit=limit)

    assert names(hits) == "ACBEDF"[:limit]


def test_the_old_scores_do_not_decide_anything() -> None:
    # B has by far the highest score in both lists, but it is only second in both
    vector = [result(1, score=0.2), result(2, score=0.99)]
    keyword = [result(1, score=0.001), result(2, score=50.0)]

    assert names(combine(vector, keyword, limit=2)) == "AB"


def test_a_hit_keeps_the_chunk_and_the_inputs_are_not_changed() -> None:
    vector, keyword = [result(1, score=0.7)], [result(1, score=3.2)]

    [hit] = combine(vector, keyword, limit=5)

    assert hit.item.model_dump(exclude={"score"}) == vector[0].model_dump(exclude={"score"})
    assert (vector[0].score, keyword[0].score) == (0.7, 3.2)


def test_one_empty_list_keeps_the_other_order() -> None:
    only_vector = combine([C, A, B], [], limit=5)
    only_keyword = combine([], [C, A, B], limit=5)

    assert names(only_vector) == names(only_keyword) == "CAB"
    assert {h.found_by for h in only_vector} == {"vector"}
    assert {h.found_by for h in only_keyword} == {"keyword"}


def test_nothing_found_gives_nothing() -> None:
    assert combine([], [], limit=5) == []
