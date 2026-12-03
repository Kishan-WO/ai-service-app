"""Reciprocal Rank Fusion (Day 13, task 1): merge ranked lists by position, not by score."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

RRF_K = 60


@dataclass(frozen=True)
class FusedHit:
    chunk_id: uuid.UUID
    score: float  # the sum of 1 / (k + rank); only useful for ordering
    ranks: dict[str, int]  # list name -> position in that list, starting at 1


def reciprocal_rank_fusion(
    lists: Mapping[str, Sequence[uuid.UUID]], *, k: int = RRF_K
) -> list[FusedHit]:
    """Best first. A chunk gets 1 / (k + rank) from every list that has it.

    Equal scores: the better single rank comes first, then the smaller id, so the order
    is always the same.
    """
    ranks: dict[uuid.UUID, dict[str, int]] = {}
    for name, chunk_ids in lists.items():
        for rank, chunk_id in enumerate(chunk_ids, start=1):
            ranks.setdefault(chunk_id, {}).setdefault(name, rank)

    hits = [
        FusedHit(chunk_id, sum(1 / (k + rank) for rank in found.values()), found)
        for chunk_id, found in ranks.items()
    ]
    hits.sort(key=lambda hit: (-hit.score, min(hit.ranks.values()), str(hit.chunk_id)))
    return hits
