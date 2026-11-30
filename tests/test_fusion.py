"""Reciprocal Rank Fusion (Day 13, task 1). The expected numbers were worked out by hand."""

import uuid

import pytest

from ai_service.services.fusion import RRF_K, FusedHit, reciprocal_rank_fusion

# fixed ids in letter order, so that the "smaller id" tie rule can be checked
A, B, C, D, E, F = (uuid.UUID(int=number) for number in range(1, 7))


def ids(hits: list[FusedHit]) -> list[uuid.UUID]:
    return [hit.chunk_id for hit in hits]


def test_worked_example() -> None:
    hits = reciprocal_rank_fusion({"vector": [A, B, C, D], "keyword": [C, A, E, F]})

    assert RRF_K == 60
    assert ids(hits) == [A, C, B, E, D, F]
    assert [round(hit.score, 6) for hit in hits] == [
        0.032522,
        0.032266,
        0.016129,
        0.015873,
        0.015625,
        0.015625,
    ]


def test_each_hit_says_which_lists_found_it() -> None:
    hits = reciprocal_rank_fusion({"vector": [A, B], "keyword": [C, A]})
    ranks = {hit.chunk_id: hit.ranks for hit in hits}

    assert ranks == {A: {"vector": 1, "keyword": 2}, B: {"vector": 2}, C: {"keyword": 1}}


@pytest.mark.parametrize("empty", ["vector", "keyword"])
def test_one_empty_list_keeps_the_order_of_the_other(empty: str) -> None:
    lists = {"vector": [C, A, B], "keyword": [C, A, B]}
    lists[empty] = []

    assert ids(reciprocal_rank_fusion(lists)) == [C, A, B]


def test_two_identical_lists_keep_their_order() -> None:
    assert ids(reciprocal_rank_fusion({"vector": [C, A, B], "keyword": [C, A, B]})) == [C, A, B]


@pytest.mark.parametrize("lists", [{}, {"vector": [], "keyword": []}])
def test_nothing_in_nothing_out(lists: dict[str, list[uuid.UUID]]) -> None:
    assert reciprocal_rank_fusion(lists) == []


def test_equal_scores_and_ranks_are_ordered_by_id() -> None:
    # B and A are each first in one list: the same score and the same best rank
    for lists in ({"vector": [B], "keyword": [A]}, {"keyword": [A], "vector": [B]}):
        assert ids(reciprocal_rank_fusion(lists)) == [A, B]


def test_equal_scores_are_ordered_by_the_better_single_rank() -> None:
    # k=1: B is 2nd in two lists, 1/3 + 1/3. F is 1st in one list and 5th in another,
    # 1/2 + 1/6. Both are 2/3 (the two sums are the same float). F has the better rank and
    # the LARGER id, so only the rank rule can put it first.
    lists = {"x": [A, B], "y": [C, B], "z": [F], "w": [D, E, A, C, F]}
    hits = reciprocal_rank_fusion(lists, k=1)
    by_id = {hit.chunk_id: hit for hit in hits}

    assert by_id[B].score == by_id[F].score
    assert ids(hits).index(F) < ids(hits).index(B)


def test_a_repeated_id_in_one_list_counts_once_at_its_first_place() -> None:
    hits = reciprocal_rank_fusion({"vector": [A, A, B]})

    assert ids(hits) == [A, B]
    assert hits[0].ranks == {"vector": 1}
    assert hits[0].score == pytest.approx(1 / 61)
    assert hits[1].ranks == {"vector": 3}  # B keeps the position it really had


def test_k_changes_how_much_the_rank_counts() -> None:
    lists = {"vector": [A, B, C], "keyword": [D, E, C]}

    assert ids(reciprocal_rank_fusion(lists, k=60))[0] == C  # in both lists wins
    assert ids(reciprocal_rank_fusion(lists, k=0))[0] == A  # first place wins
