"""Finding the chunks for a question, for POST /search and POST /ask (Day 13).

1. candidates: by meaning, or by meaning and words (hybrid), once for each wording
2. with more than one wording, their lists are merged with RRF
3. the re-ranker, if one is chosen, puts them in a better order
"""

import logging
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.core.config import Settings
from ai_service.core.tracing import get_tracer, traced
from ai_service.schemas.search import SearchResultItem
from ai_service.services.fusion import reciprocal_rank_fusion
from ai_service.services.hybrid_search import hybrid_search
from ai_service.services.rerank import Reranker, RerankOutcome, rerank
from ai_service.services.vector_store import VectorStore

logger = logging.getLogger("ai_service.retrieval")


@dataclass(frozen=True)
class Wording:
    """One more way to ask the question: its text and the vector of that text."""

    text: str
    vector: list[float]


@dataclass
class FoundBy:
    """Where the searches found one chunk, over all wordings. A rank is the best position
    the chunk had in that search's list; None: it was not in any of them."""

    vector_rank: int | None = None
    keyword_rank: int | None = None
    wordings: set[int] = field(default_factory=set)

    def note(self, wording: int, vector_rank: int | None, keyword_rank: int | None) -> None:
        self.wordings.add(wording)
        if vector_rank is not None:
            self.vector_rank = min(vector_rank, self.vector_rank or vector_rank)
        if keyword_rank is not None:
            self.keyword_rank = min(keyword_rank, self.keyword_rank or keyword_rank)

    @property
    def stage(self) -> str:
        if self.vector_rank is None:
            return "keyword"
        return "vector" if self.keyword_rank is None else "both"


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


def log_top_result(
    outcome: RerankOutcome,
    candidates: Sequence[SearchResultItem],
    seen: Mapping[uuid.UUID, FoundBy],
    *,
    hybrid: bool,
    wordings: int,
    context: Mapping[str, object],
) -> None:
    """One line for each search (Day 13, task 6): which search found the final top chunk.
    Ids and positions only: never the question or the text of a chunk."""
    fields: dict[str, object] = {
        **context,
        "search_mode": "hybrid" if hybrid else "vector",
        "wordings_searched": wordings,
        "reranked": outcome.reranked,
        "found_by": "none",
    }
    if outcome.results:
        top = outcome.results[0]
        found = seen[top.id]
        fields |= {
            "chunk_id": str(top.id),
            "found_by": found.stage,
            "vector_rank": found.vector_rank,
            "keyword_rank": found.keyword_rank,
            "wordings_with_chunk": len(found.wordings),
            "rank_before_rerank": next(
                place for place, item in enumerate(candidates, 1) if item.id == top.id
            ),
        }
    logger.info("retrieval top result", extra=fields)
    # the same facts on the retrieval span, so a trace shows which search found the top chunk
    get_tracer().update_current(metadata={k: v for k, v in fields.items() if v is not None})

def _retrieval_start(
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
    log_context: Mapping[str, object] | None = None,
) -> dict[str, Any]:
    return {
        "input": {
            "query": question,
            "rerank_query": rerank_question,
            "other_wordings": [wording.text for wording in other_wordings],
        },
        "metadata": {
            "mode": "hybrid" if hybrid else "vector",
            "limit": limit,
            "reranker": type(reranker).__name__ if reranker else "none",
        },
    }


@traced(
    "retrieval",
    as_type="retriever",
    start=_retrieval_start,
    finish=lambda found: {
        "output": [
            {
                "chunk_id": str(item.id),
                "document_id": str(item.document_id),
                "chunk_index": item.chunk_index,
                "score": round(item.score, 4),
            }
            for item in found
        ]
    },
)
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
    log_context: Mapping[str, object] | None = None,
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
    seen: dict[uuid.UUID, FoundBy] = {}
    # one after the other: one database session cannot run two queries at the same time
    for number, wording in enumerate((Wording(question, query_vector), *other_wordings)):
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
            for hit in hits:
                found_by = seen.setdefault(hit.item.id, FoundBy())
                found_by.note(number, hit.vector_rank, hit.keyword_rank)
            lists.append([hit.item for hit in hits])
        else:
            results = await store.search(
                tenant_id=tenant_id,
                query_vector=wording.vector,
                limit=count,
                threshold=threshold,
            )
            for place, item in enumerate(results, 1):
                seen.setdefault(item.id, FoundBy()).note(number, place, None)
            lists.append(results)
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
    log_top_result(
        outcome,
        found,
        seen,
        hybrid=hybrid,
        wordings=len(lists),
        context=log_context or {},
    )
    return outcome.results
