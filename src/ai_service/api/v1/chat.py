"""/chat endpoints: a streaming chat with stored, tenant-scoped conversations."""

import logging
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    DbSession,
    Llm,
    McpTransport,
    SessionFactory,
    get_http_client,
    get_reranker,
    trace_user,
)
from ai_service.api.quota import enforce_quota
from ai_service.core.exceptions import LLMUnavailableError
from ai_service.mcp_server.auth import MCP_URL, create_mcp_token
from ai_service.schemas.chat import (
    ChatRequest,
    ConversationDetail,
    ConversationList,
    ConversationResponse,
    MessageResponse,
)
from ai_service.services import chat_service
from ai_service.services.context_assembly import fit_chat, fit_tool_results
from ai_service.services.llm import (
    CallContext,
    ChatMessage,
    LLMError,
    LLMRequest,
    StreamStart,
)
from ai_service.services.memory_recall import with_memories
from ai_service.services.memory_turn import memory_task
from ai_service.services.qdrant_store import QdrantStore
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.tools.builtin import registry as tool_registry
from ai_service.services.tools.loop import replay, run_tool_loop
from ai_service.services.tools.mcp_tools import McpConnection, McpTools
from ai_service.services.tools.registry import ToolSet
from ai_service.services.vector_store import PgVectorStore, VectorStore

logger = logging.getLogger("ai_service.chat")

# one answer takes seconds, so the token /chat makes for the MCP server lives only minutes
MCP_CHAT_TOKEN_LIFETIME = timedelta(minutes=5)

router = APIRouter(
    prefix="/chat", tags=["chat"], dependencies=[Depends(trace_user), Depends(enforce_quota)]
)


@router.post(
    "",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-Sent Events"}},
)
async def chat(
    body: ChatRequest,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    session_factory: SessionFactory,
    settings: AppSettings,
    llm: Llm,
    mcp_transport: McpTransport,
) -> Response:
    """Send a message and stream the answer.

    Events: `start` (ids), many `token` (`text`), then `done` (message id, stop reason, token
    counts) or `error`. Omit `conversation_id` to start a new conversation; the first event
    carries its id.

    With `use_tools` the model may search your documents, ask for the time or an exchange rate.
    The answer then comes as a single `token`, and `done` lists the tools that were used.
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
    # Give the database connection back before the (slow) wait for the model; see /extract.
    # The session opens a new transaction by itself when start_turn needs it below.
    await session.commit()

    # Stable part first (system prompt, then the old messages), the new message last: that order
    # is what lets the provider reuse its cache of the prefix.
    prompt = chat_service.chat_prompt(settings)
    # what is remembered about this user goes after the prompt, which never changes
    system_prompt = await with_memories(
        prompt.render(),
        settings=settings,
        session_factory=session_factory,
        get_http=lambda: get_http_client(request),
        tenant_id=user.tenant_id,
        user_id=user.id,
        message=body.message,
    )
    # what fits under the context ceiling (off when CONTEXT_MAX_TOKENS is 0)
    system_prompt, history = fit_chat(
        settings,
        base=prompt.render(),
        system=system_prompt,
        history=history,
        question=body.message,
        tools=tool_registry.schemas() if body.use_tools else (),
    )
    messages = [
        ChatMessage("system", system_prompt),
        *history,
        ChatMessage("user", body.message),
    ]
    call_context = CallContext(
        request_id=getattr(request.state, "request_id", None),
        tenant_id=str(user.tenant_id),
        user_id=str(user.id),
        feature="chat",
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )

    # Wait for the first text before answering. Until then nothing has been sent or stored, so a
    # provider that is down can still be reported as a normal 502, and nothing is left behind.
    # (Retries and the fallback backend also happen in this wait, below this route.)
    llm_request = LLMRequest(messages, cache_system=True, context=call_context)
    served_model = client.model
    done_data = None
    if body.use_tools:

        def make_store(tool_session: AsyncSession) -> VectorStore:
            if settings.VECTOR_STORE == "qdrant":
                return QdrantStore(request.app.state.qdrant, settings.QDRANT_COLLECTION)
            return PgVectorStore(tool_session)

        http_client = get_http_client(request)
        tool_context = ToolContext(
            tenant_id=user.tenant_id,  # from the login, never from the model
            session_factory=session_factory,
            store_factory=make_store,
            reranker=get_reranker(settings, http_client),
            settings=settings,
            http_client=http_client,
        )
        tools: ToolSet = tool_registry
        if settings.CHAT_TOOLS_SOURCE == "mcp":
            # a short token for this user: the server takes the tenant from it
            token = create_mcp_token(user.id, user.tenant_id, MCP_CHAT_TOKEN_LIFETIME)
            connection = McpConnection(MCP_URL, token, mcp_transport)
            tools = await McpTools.connect(connection, local=tool_registry)
        try:
            outcome = await run_tool_loop(
                client,
                llm_request,
                tools,
                tool_context,
                max_rounds=settings.CHAT_TOOL_MAX_ROUNDS,
                # tool results count against the context ceiling too
                fit=fit_tool_results(settings, tools.schemas()),
            )
        except LLMError as exc:
            raise LLMUnavailableError() from exc

        def done_data(_answer: str) -> dict[str, object]:
            return {"tools": list(outcome.tools_used), "tool_rounds": outcome.rounds}

        events = replay(outcome)
    else:
        events = client.stream(llm_request)
    try:
        first = await anext(events)
        if isinstance(first, StreamStart):  # which model really answers (maybe the fallback)
            served_model = first.model
            first = await anext(events)
    except (LLMError, StopAsyncIteration) as exc:
        await events.aclose()
        raise LLMUnavailableError() from exc
    except BaseException:  # the client left while we waited: close the upstream call
        await events.aclose()
        raise

    context: dict[str, object] = {
        "request_id": call_context.request_id,
        "tenant_id": call_context.tenant_id,
        "user_id": call_context.user_id,
    }
    if await request.is_disconnected():
        # The model can be slow, and the server is not told about a client that leaves before
        # the response starts. Do not store a question nobody is waiting for; stop the call.
        await events.aclose()
        logger.info("chat client left before the first token; nothing stored", extra=context)
        return Response(status_code=499)

    conversation, user_message = await chat_service.start_turn(
        session,
        tenant_id=user.tenant_id,
        user_id=user.id,
        conversation=conversation,
        user_text=body.message,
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
            log_context=context,
            done_data=done_data,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-ID": str(conversation.id),
        },
        # runs after the answer has been sent
        background=memory_task(
            settings=settings,
            client=client,
            session_factory=session_factory,
            http=get_http_client(request),
            tenant_id=user.tenant_id,
            user_id=user.id,
            message=body.message,
            message_id=user_message.id,
            context=call_context,
        ),
    )


@router.get("/conversations", response_model=ConversationList)
async def list_conversations(
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConversationList:
    conversations, total = await chat_service.list_conversations(
        session, tenant_id=user.tenant_id, user_id=user.id, limit=limit, offset=offset
    )
    return ConversationList(
        items=[ConversationResponse.model_validate(c) for c in conversations],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> ConversationDetail:
    conversation, messages = await chat_service.get_conversation_with_messages(
        session, tenant_id=user.tenant_id, user_id=user.id, conversation_id=conversation_id
    )
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageResponse.model_validate(m) for m in messages],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> Response:
    await chat_service.delete_conversation(
        session, tenant_id=user.tenant_id, user_id=user.id, conversation_id=conversation_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
