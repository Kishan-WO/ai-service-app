"""Finding the chunks for a question, for POST /search and POST /ask (Day 13).

1. candidates: by meaning, or by meaning and words (hybrid)
2. the re-ranker, if one is chosen, puts them in a better order
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.core.config import Settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.hybrid_search import hybrid_search
from ai_service.services.rerank import Reranker, rerank
from ai_service.services.vector_store import VectorStore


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
) -> list[SearchResultItem]:
    """This tenant's best `limit` chunks for the question.

    With a re-ranker, RERANK_CANDIDATES chunks are found (or `limit` if that is more) and
    the re-ranker chooses from them. `threshold` is for the vector search only.

    It commits the session after the searches, so that no database connection is held
    while the re-ranker is waited for.
    """
    count = limit if reranker is None else max(settings.RERANK_CANDIDATES, limit)
    if hybrid:
        hits = await hybrid_search(
            session,
            store,
            tenant_id=tenant_id,
            question=question,
            query_vector=query_vector,
            limit=count,
            candidates=settings.HYBRID_CANDIDATES,
        )
        found = [hit.item for hit in hits]
    else:
        found = await store.search(
            tenant_id=tenant_id, query_vector=query_vector, limit=count, threshold=threshold
        )
    await session.commit()
    outcome = await rerank(
        reranker, question, found, limit=limit, timeout=settings.RERANK_TIMEOUT_SECONDS
    )
    return outcome.results
