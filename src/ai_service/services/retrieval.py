"""Finding the chunks for a question, for POST /search and POST /ask (Day 13).

1. candidates: by meaning, or by meaning and words (hybrid), once for each wording
2. with more than one wording, their lists are merged with RRF
3. the re-ranker, if one is chosen, puts them in a better order
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.core.config import Settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.fusion import reciprocal_rank_fusion
from ai_service.services.hybrid_search import hybrid_search
from ai_service.services.rerank import Reranker, rerank
from ai_service.services.vector_store import VectorStore


@dataclass(frozen=True)
class Wording:
    """One more way to ask the question: its text and the vector of that text."""

    text: str
    vector: list[float]


def merge_wordings(
    lists: Sequence[Sequence[SearchResultItem]], limit: int
) -> list[SearchResultItem]:
    """The result lists of several wordings as one: each chunk once, ordered by RRF. The
    score of a result is then its RRF score, which only gives the order."""
    chunks = {item.id: item for found in lists for item in found}
    fused = reciprocal_rank_fusion(
        {f"wording {number}": [item.id for item in found] for number, found in enumerate(lists)}
    )
    return [chunks[hit.chunk_id].model_copy(update={"score": hit.score}) for hit in fused[:limit]]


async def find_chunks(
    session: AsyncSession,
    store: VectorStore,
    reranker: Reranker | None,
    settings: Settings,
    *,
    tenant_id: uuid.UUID,
    question: str,
    query_vector: list[float],
    limit: int,
    hybrid: bool,
    threshold: float | None = None,
    other_wordings: Sequence[Wording] = (),
    rerank_question: str | None = None,
) -> list[SearchResultItem]:
    """This tenant's best `limit` chunks for the question.

    `question` and `query_vector` are searched, and so is each of `other_wordings`; every
    search is for the same tenant. The re-ranker is asked about `rerank_question` (left
    out: `question`), because a rewritten question is only for searching.

    With a re-ranker, RERANK_CANDIDATES chunks are found (or `limit` if that is more) and
    the re-ranker chooses from them. `threshold` is for the vector search only.

    It commits the session after the searches, so that no database connection is held
    while the re-ranker is waited for.
    """
    count = limit if reranker is None else max(settings.RERANK_CANDIDATES, limit)
    lists: list[list[SearchResultItem]] = []
    # one after the other: one database session cannot run two queries at the same time
    for wording in (Wording(question, query_vector), *other_wordings):
        if hybrid:
            hits = await hybrid_search(
                session,
                store,
                tenant_id=tenant_id,
                question=wording.text,
                query_vector=wording.vector,
                limit=count,
                candidates=settings.HYBRID_CANDIDATES,
            )
            lists.append([hit.item for hit in hits])
        else:
            lists.append(
                await store.search(
                    tenant_id=tenant_id,
                    query_vector=wording.vector,
                    limit=count,
                    threshold=threshold,
                )
            )
    # one wording: the results and their scores stay exactly as the search gave them
    found = lists[0] if len(lists) == 1 else merge_wordings(lists, count)
    await session.commit()
    outcome = await rerank(
        reranker,
        rerank_question or question,
        found,
        limit=limit,
        timeout=settings.RERANK_TIMEOUT_SECONDS,
    )
    return outcome.results
