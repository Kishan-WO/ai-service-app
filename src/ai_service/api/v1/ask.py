"""POST /ask (Day 12, task 1): a streamed answer from the tenant's own documents, with sources."""

import logging

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    HttpClient,
    Llm,
    SessionFactory,
    VectorStoreDep,
)
from ai_service.core.exceptions import LLMUnavailableError
from ai_service.schemas.ask import AskRequest
from ai_service.services import chat_service
from ai_service.services.ask_context import build_context
from ai_service.services.ask_rewrite import standalone_question
from ai_service.services.ask_service import (
    ask_messages,
    ask_prompt,
    citation_data,
    no_answer_events,
)
from ai_service.services.hybrid_search import hybrid_search
from ai_service.services.llm import CallContext, ChatMessage, LLMError, LLMRequest, StreamStart
from ai_service.services.search_service import embed_query

logger = logging.getLogger("ai_service.ask")

router = APIRouter(prefix="/ask", tags=["ask"])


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
    query_vector = await embed_query(search_query, http_client, settings)
    if (body.mode or settings.SEARCH_MODE) == "hybrid":
        hits = await hybrid_search(
            session,
            store,
            tenant_id=user.tenant_id,
            question=search_query,
            query_vector=query_vector,
            limit=body.limit,
            candidates=settings.HYBRID_CANDIDATES,
        )
        results = [hit.item for hit in hits]
    else:
        results = await store.search(
            tenant_id=user.tenant_id, query_vector=query_vector, limit=body.limit
        )
    await session.commit()
    ask_context = build_context(results)

    # 4. the answer. With nothing found there is nothing to answer from: no model call.
    if results:
        messages = ask_messages(body.question, history, ask_context)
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
            start_data={"search_query": search_query},
            done_data=lambda answer: citation_data(answer, ask_context),
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-ID": str(conversation.id),
        },
    )
