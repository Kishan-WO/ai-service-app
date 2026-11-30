"""Hybrid search: the vector results and the keyword results as one list (Day 13, task 1)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.schemas.search import SearchResultItem
from ai_service.services.fusion import reciprocal_rank_fusion
from ai_service.services.keyword_search import keyword_search
from ai_service.services.vector_store import VectorStore

VECTOR = "vector"
KEYWORD = "keyword"


@dataclass(frozen=True)
class HybridHit:
    item: SearchResultItem  # its score is the RRF score
    vector_rank: int | None  # position in the vector list, from 1; None: not in that list
    keyword_rank: int | None  # the same for the keyword list

    @property
    def found_by(self) -> str:
        """ "vector", "keyword" or "both" (task 6 logs this)."""
        if self.vector_rank is None:
            return KEYWORD
        return VECTOR if self.keyword_rank is None else "both"


def combine(
    vector_results: Sequence[SearchResultItem],
    keyword_results: Sequence[SearchResultItem],
    *,
    limit: int,
) -> list[HybridHit]:
    """The best `limit` chunks of the two lists, merged by their positions with RRF.

    The two lists have scores on different scales, so they are not used. In a result, `score`
    is the RRF score: it only gives the order and says nothing about how relevant a chunk is.
    """
    chunks = {result.id: result for result in (*keyword_results, *vector_results)}
    fused = reciprocal_rank_fusion(
        {
            VECTOR: [result.id for result in vector_results],
            KEYWORD: [result.id for result in keyword_results],
        }
    )
    return [
        HybridHit(
            item=chunks[hit.chunk_id].model_copy(update={"score": hit.score}),
            vector_rank=hit.ranks.get(VECTOR),
            keyword_rank=hit.ranks.get(KEYWORD),
        )
        for hit in fused[:limit]
    ]


async def hybrid_search(
    session: AsyncSession,
    store: VectorStore,
    *,
    tenant_id: uuid.UUID,
    question: str,
    query_vector: list[float],
    limit: int,
    candidates: int,
) -> list[HybridHit]:
    """Search by meaning (the vector store) and by words (PostgreSQL), then combine.

    Each search gives `candidates` results, or `limit` if that is more. They run one after
    the other, because one database session cannot run two queries at the same time.
    """
    wanted = max(candidates, limit)
    vector_results = await store.search(
        tenant_id=tenant_id, query_vector=query_vector, limit=wanted
    )
    keyword_results = await keyword_search(
        session, tenant_id=tenant_id, question=question, limit=wanted
    )
    return combine(vector_results, keyword_results, limit=limit)
