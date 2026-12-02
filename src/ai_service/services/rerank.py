"""The re-ranker stage (Day 13, task 2): put the search's candidates in a better order.

It is an improvement, not a requirement: if it fails or takes too long, the order of the
search is kept and the failure is logged.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from ai_service.core.tracing import traced
from ai_service.schemas.search import SearchResultItem

logger = logging.getLogger("ai_service.rerank")


@dataclass(frozen=True)
class Ranked:
    index: int  # the position in the texts that were sent, starting at 0
    score: float  # how relevant, on the re-ranker's own scale


class Reranker(Protocol):
    """What a re-ranker must do. Cohere will be one; tests use fakes."""

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        """The best `top_n` of the texts, best first."""
        ...


@dataclass(frozen=True)
class RerankOutcome:
    results: list[SearchResultItem]
    reranked: bool  # False: this is the order of the search


def _in_new_order(
    candidates: Sequence[SearchResultItem], ranked: list[Ranked], wanted: int
) -> list[SearchResultItem]:
    """The candidates in the re-ranker's order, with its scores. An answer that does not
    fit (too few or too many, a position twice, or one that does not exist) is refused."""
    positions = {item.index for item in ranked}
    if len(ranked) != wanted or len(positions) != wanted:
        raise ValueError("wrong number of positions")
    if not positions <= set(range(len(candidates))):
        raise ValueError("a position that was not sent")
    return [candidates[item.index].model_copy(update={"score": item.score}) for item in ranked]

def _rerank_start(
    reranker: Reranker | None,
    question: str,
    candidates: Sequence[SearchResultItem],
    *,
    limit: int,
    timeout: float,
) -> dict[str, Any]:
    return {
        "input": {"query": question, "candidates": [_trace_item(c) for c in candidates]},
        "metadata": {
            "reranker": type(reranker).__name__ if reranker else "none",
            "limit": limit,
            "timeout_seconds": timeout,
        },
    }


def _trace_item(item: SearchResultItem) -> dict[str, Any]:
    """Ids and the score only: the text of a chunk never goes into a trace."""
    return {
        "chunk_id": str(item.id),
        "document_id": str(item.document_id),
        "chunk_index": item.chunk_index,
        "score": round(item.score, 4),
    }


@traced(
    "rerank",
    start=_rerank_start,
    finish=lambda outcome: {
        "output": {
            "reranked": outcome.reranked,
            "results": [_trace_item(r) for r in outcome.results],
        }
    },
)
async def rerank(
    reranker: Reranker | None,
    question: str,
    candidates: Sequence[SearchResultItem],
    *,
    limit: int,
    timeout: float,
) -> RerankOutcome:
    """The best `limit` candidates. Without a re-ranker, or when it fails or needs more
    than `timeout` seconds, they are the first ones in the order of the search."""
    unchanged = RerankOutcome(list(candidates[:limit]), reranked=False)
    if reranker is None or not candidates:
        return unchanged
    wanted = min(limit, len(candidates))
    try:
        async with asyncio.timeout(timeout):
            ranked = await reranker.rank(
                question, [candidate.text for candidate in candidates], top_n=wanted
            )
        return RerankOutcome(_in_new_order(candidates, ranked, wanted), reranked=True)
    except Exception as exc:  # any failure of this stage; a cancelled request still cancels
        # only the kind of error: its text could hold the question or a document
        logger.warning("re-ranking failed (%s); keeping the search order", type(exc).__name__)
        return unchanged
