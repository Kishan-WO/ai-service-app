"""Search endpoint (Day 10, Task 3; hybrid search since Day 13)."""

from fastapi import APIRouter, Request

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    HttpClient,
    Llm,
    RerankerDep,
    VectorStoreDep,
)
from ai_service.core.exceptions import ThresholdNotSupportedError
from ai_service.schemas.search import SearchRequest, SearchResponse
from ai_service.services.llm import CallContext
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_plan import plan_search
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
    reranker: RerankerDep,
    llm: Llm,
    request: Request,
) -> SearchResponse:
    """Search the chunks of your documents: by meaning (mode "vector"), or by meaning and
    by words (mode "hybrid"). Without a mode, the server's SEARCH_MODE decides.

    Tenant isolation is enforced inside each search's own query:
    only chunks where tenant_id == user.tenant_id can ever be returned.
    """
    hybrid = (body.mode or settings.SEARCH_MODE) == "hybrid"
    if hybrid and body.threshold is not None:
        raise ThresholdNotSupportedError()  # before the question is sent anywhere
    await session.commit()  # no database connection is held while we wait for other services
    plan = await plan_search(
        body.query,
        embed=lambda text: embed_query(text, http_client, settings),
        model=lambda: llm.get("hosted"),  # asked for only when a flag needs it
        context=CallContext(
            request_id=getattr(request.state, "request_id", None),
            tenant_id=str(user.tenant_id),
            user_id=str(user.id),
            feature="search",
        ),
        settings=settings,
    )
    results = await find_chunks(
        session,
        store,
        reranker,
        settings,
        tenant_id=user.tenant_id,
        question=plan.question,
        query_vector=plan.vector,
        limit=body.limit,
        hybrid=hybrid,
        threshold=body.threshold,
        other_wordings=plan.other_wordings,
        rerank_question=body.query,  # a rewritten question is only for searching
        log_context={
            "request_id": getattr(request.state, "request_id", None),
            "tenant_id": str(user.tenant_id),
            "user_id": str(user.id),
            "feature": "search",
        },
    )
    return SearchResponse(query=body.query, results=results, total=len(results))
