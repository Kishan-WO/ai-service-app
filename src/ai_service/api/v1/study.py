"""Day 22 Study Material Assistant API."""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    HttpClient,
    Llm,
    RerankerDep,
    SessionFactory,
    VectorStoreDep,
    trace_user,
)
from ai_service.api.quota import enforce_quota
from ai_service.schemas.study import StudyQuestionRequest
from ai_service.services.study_assistant import answer_study_question

router = APIRouter(
    prefix="/study",
    tags=["study assistant"],
    dependencies=[Depends(trace_user), Depends(enforce_quota)],
)


@router.post(
    "/ask",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-Sent Events"}},
)
async def ask_study_material(
    body: StudyQuestionRequest,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    session_factory: SessionFactory,
    settings: AppSettings,
    llm: Llm,
    store: VectorStoreDep,
    http_client: HttpClient,
    reranker: RerankerDep,
) -> Response:
    """Answer from the authenticated tenant's material in English, Hindi, or Hinglish."""
    return await answer_study_question(
        body=body,
        request=request,
        user=user,
        session=session,
        session_factory=session_factory,
        settings=settings,
        llm=llm,
        store=store,
        http_client=http_client,
        reranker=reranker,
    )
