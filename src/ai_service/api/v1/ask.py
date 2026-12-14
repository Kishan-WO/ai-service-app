"""POST /ask (Day 12, task 1): a streamed answer from the tenant's own documents, with sources."""

import logging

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
from ai_service.core.exceptions import LLMUnavailableError
from ai_service.schemas.ask import AskRequest
from ai_service.services import answer_cache, chat_service
from ai_service.services.ask_context import build_context
from ai_service.services.ask_rewrite import standalone_question
from ai_service.services.ask_service import (
    ask_messages,
    ask_prompt,
    citation_data,
    no_answer_events,
)
from ai_service.services.context_assembly import fit_ask
from ai_service.services.llm import CallContext, ChatMessage, LLMError, LLMRequest, StreamStart
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_plan import plan_search
from ai_service.services.search_service import embed_query

logger = logging.getLogger("ai_service.ask")

router = APIRouter(
    prefix="/ask", tags=["ask"], dependencies=[Depends(trace_user), Depends(enforce_quota)]
)


@router.post(
    "",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-Sent Events"}},
)
async def ask(
    body: AskRequest,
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
    """Ask a question about your documents and stream the answer.

    Events: `start` (ids and `search_query`), many `token` (`text`), then `done` or `error`.
    `done` has the message id, the token counts, `citations` (the sources the answer cites;
    `[1]` is the one with number 1) and `invalid_citations` (cited numbers that no source has;
    they stay in the answer text, which has already been sent).
    """
    client = llm.get(body.backend)

    conversation = None
    history: list[ChatMessage] = []
    if body.conversation_id is not None:
        conversation = await chat_service.get_conversation(
            session,
            tenant_id=user.tenant_id,
            user_id=user.id,
            conversation_id=body.conversation_id,
        )
        history = await chat_service.load_history(
            session, conversation_id=conversation.id, limit=settings.CHAT_HISTORY_LIMIT
        )
    await session.commit()  # no database connection is held while we wait for other services

    prompt = ask_prompt()
    call_context = CallContext(
        request_id=getattr(request.state, "request_id", None),
        tenant_id=str(user.tenant_id),
        user_id=str(user.id),
        feature="ask",
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )

    # 1. a question that can be understood alone  2. its vector  3. this tenant's closest chunks
    search_query = await standalone_question(
        body.question, history, client=client, context=call_context
    )
    plan = await plan_search(
        search_query,
        embed=lambda text: embed_query(text, http_client, settings),
        model=lambda: client,
        context=call_context,
        settings=settings,
        may_rewrite=not history,  # a follow-up was just rewritten
    )
    # a question this tenant asked before, about the same documents, is not answered
    # again. A follow-up is never cached: its meaning depends on the conversation.
    cache_key = None
    cached = None
    if settings.ASK_CACHE_ENABLED and not history:
        cache_key = await answer_cache.make_key(
            session,
            tenant_id=user.tenant_id,
            made_with=f"{body.backend}:{client.model}|{prompt.version}|{body.limit}|"
            f"{body.mode or settings.SEARCH_MODE}|{settings.RERANKER}|"
            f"{settings.CONTEXT_MAX_TOKENS}",
            question=body.question,
            vector=plan.vector,
        )
        cached = await answer_cache.lookup(
            session, cache_key, threshold=settings.ASK_CACHE_THRESHOLD
        )
    results = (
        []
        if cached
        else await find_chunks(
            session,
            store,
            reranker,
            settings,
            tenant_id=user.tenant_id,
            question=plan.question,
            query_vector=plan.vector,
            limit=body.limit,
            hybrid=(body.mode or settings.SEARCH_MODE) == "hybrid",
            other_wordings=plan.other_wordings,
            rerank_question=search_query,
            log_context={
                "request_id": call_context.request_id,
                "tenant_id": call_context.tenant_id,
                "user_id": call_context.user_id,
                "feature": "ask",
            },
        )
    )
    # what fits under the context ceiling; the citations number the chunks that stay
    results, sent_history = fit_ask(
        settings,
        system=prompt.render(),
        history=history,
        results=results,
        question=body.question,
    )
    ask_context = cached.context if cached else build_context(results)

    # 4. the answer. With nothing found there is nothing to answer from: no model call.
    if cached:
        events = answer_cache.replay(cached.answer)
        served_model = "cache"
    elif results:
        messages = ask_messages(body.question, sent_history, ask_context)
        events = client.stream(LLMRequest(messages, cache_system=True, context=call_context))
        served_model = client.model
    else:
        events = no_answer_events()
        served_model = "none"

    # Wait for the first text before answering (as /chat does): until then a provider that is
    # down is a normal 502, and nothing has been stored.
    try:
        first = await anext(events)
        if isinstance(first, StreamStart):
            served_model = first.model
            first = await anext(events)
    except (LLMError, StopAsyncIteration) as exc:
        await events.aclose()
        raise LLMUnavailableError() from exc
    except BaseException:  # the client left while we waited: close the upstream call
        await events.aclose()
        raise

    log_context: dict[str, object] = {
        "request_id": call_context.request_id,
        "tenant_id": call_context.tenant_id,
        "user_id": call_context.user_id,
    }
    if await request.is_disconnected():
        await events.aclose()
        logger.info("ask client left before the first token; nothing stored", extra=log_context)
        return Response(status_code=499)

    conversation, user_message = await chat_service.start_turn(
        session,
        tenant_id=user.tenant_id,
        user_id=user.id,
        conversation=conversation,
        user_text=body.question,
    )
    answered: dict[str, str] = {}  # filled when the answer arrived completely

    def done_data(answer: str) -> dict[str, object]:
        answered["text"] = answer
        return citation_data(answer, ask_context)

    return StreamingResponse(
        chat_service.chat_stream(
            request=request,
            events=events,
            first=first,
            conversation_id=conversation.id,
            user_message_id=user_message.id,
            tenant_id=user.tenant_id,
            model=served_model,
            session_factory=session_factory,
            log_context=log_context,
            start_data={
                "search_query": plan.question,
                **({"cached": True} if cached else {}),
            },
            done_data=done_data,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-ID": str(conversation.id),
        },
        # only a new answer is saved, after it has been sent
        background=answer_cache.save_task(
            session_factory,
            cache_key if results else None,
            answered,
            ask_context,
        ),
    )
