"""Search endpoint (Day 10, Task 3; hybrid search since Day 13)."""

from fastapi import APIRouter

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    HttpClient,
    VectorStoreDep,
)
from ai_service.core.exceptions import ThresholdNotSupportedError
from ai_service.schemas.search import SearchRequest, SearchResponse
from ai_service.services.hybrid_search import hybrid_search
from ai_service.services.search_service import embed_query

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", response_model=SearchResponse)
async def search_documents(
    body: SearchRequest,
    user: CurrentUser,
    session: DbSession,
    store: VectorStoreDep,
    http_client: HttpClient,
    settings: AppSettings,
) -> SearchResponse:
    """Search the chunks of your documents: by meaning (mode "vector"), or by meaning and
    by words (mode "hybrid"). Without a mode, the server's SEARCH_MODE decides.

    Tenant isolation is enforced inside each search's own query:
    only chunks where tenant_id == user.tenant_id can ever be returned.
    """
    hybrid = (body.mode or settings.SEARCH_MODE) == "hybrid"
    if hybrid and body.threshold is not None:
        raise ThresholdNotSupportedError()  # before the question is sent anywhere
    query_vector = await embed_query(body.query, http_client, settings)
    if hybrid:
        hits = await hybrid_search(
            session,
            store,
            tenant_id=user.tenant_id,
            question=body.query,
            query_vector=query_vector,
            limit=body.limit,
            candidates=settings.HYBRID_CANDIDATES,
        )
        results = [hit.item for hit in hits]
    else:
        results = await store.search(
            tenant_id=user.tenant_id,
            query_vector=query_vector,
            limit=body.limit,
            threshold=body.threshold,
        )
    return SearchResponse(query=body.query, results=results, total=len(results))
