"""Day 22 Study Material Assistant orchestration.

This service owns the study-specific prompt and request behavior while reusing the project's
tenant-scoped retrieval, context budgeting, conversations, streaming, and citation helpers.
"""

import re
from collections.abc import AsyncGenerator

import httpx
from fastapi import Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import Settings
from ai_service.core.exceptions import LLMUnavailableError
from ai_service.db.models import User
from ai_service.schemas.study import StudyQuestionRequest
from ai_service.services import chat_service
from ai_service.services.ask_context import AskContext, build_context
from ai_service.services.ask_rewrite import standalone_question
from ai_service.services.ask_service import citation_data
from ai_service.services.context_assembly import fit_ask
from ai_service.services.llm import (
    CallContext,
    ChatMessage,
    Finish,
    LLMClient,
    LLMError,
    LLMRegistry,
    LLMRequest,
    StreamEvent,
    StreamStart,
    TextDelta,
)
from ai_service.services.llm_types import STOP
from ai_service.services.memory_recall import with_memories
from ai_service.services.memory_turn import memory_task
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.rerank import Reranker
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_plan import plan_search
from ai_service.services.search_service import embed_query
from ai_service.services.vector_store import VectorStore

PROMPT_NAME = "study_assistant"
PROMPT_VERSION = "v1"


def _system_message(language: str | None) -> str:
    prompt = get_prompt(PROMPT_NAME, PROMPT_VERSION)
    return prompt.render(response_language=language or "")


def _user_message(question: str, course: str | None, context: AskContext) -> str:
    sources = context.text or "No sources were found."
    course_line = f"Course context: {course}\n" if course else ""
    return f"{sources}\n\n{course_line}Question: {question}"


def _messages(
    question: str,
    course: str | None,
    history: list[ChatMessage],
    context: AskContext,
    system: str,
) -> list[ChatMessage]:
    # Citation numbers belong to one answer only, so omit old markers in prior turns.
    old_markers = re.compile(r" ?(?<![\w`])(?:\[\d{1,2}\])+")
    clean_history = [
        ChatMessage(message.role, old_markers.sub("", message.content))
        if message.role == "assistant"
        else message
        for message in history
    ]
    return [
        ChatMessage("system", system),
        *clean_history,
        ChatMessage("user", _user_message(question, course, context)),
    ]


async def _no_sources(language: str | None) -> AsyncGenerator[StreamEvent]:
    refusals = {
        "hindi": "दिए गए अध्ययन सामग्री के आधार पर मुझे इसका उत्तर नहीं पता।",
        "hinglish": "Diye gaye study material ke basis par mujhe iska jawab nahi pata.",
    }
    refusal = refusals.get(language or "", "I don't know based on the provided study material.")
    yield TextDelta(refusal)
    yield Finish(STOP, None)


def _refusal_prefix_state(text: str) -> tuple[bool, bool]:
    """Return (is_refusal, could_still_be_refusal) for the start of an answer."""
    prefix = text.lstrip().casefold()
    markers = (
        "i don't know",
        "i do not know",
        "i cannot answer",
        "i can't answer",
        "diye gaye study material",
        "di gayi study material",
        "दिए गए अध्ययन सामग्री",
        "मुझे इसका उत्तर नहीं पता",
    )
    matched = any(prefix.startswith(marker) for marker in markers)
    possible = any(marker.startswith(prefix) for marker in markers)
    return matched, possible


def canonical_refusal_answer(text: str, language: str | None) -> str | None:
    """Return the short localized refusal when the answer explicitly opens with one."""
    is_refusal, _ = _refusal_prefix_state(text)
    if not is_refusal:
        return None
    refusals = {
        "hindi": "दिए गए अध्ययन सामग्री के आधार पर मुझे इसका उत्तर नहीं पता।",
        "hinglish": "Diye gaye study material ke basis par mujhe iska jawab nahi pata.",
    }
    return refusals.get(language or "", "I don't know based on the provided study material.")


async def _canonicalize_refusal(
    first: StreamEvent, events: AsyncGenerator[StreamEvent], language: str | None
) -> AsyncGenerator[StreamEvent]:
    """Replace a response that starts with an explicit refusal with the localized short form.

    Buffer only the short opening prefix needed to identify a refusal. Ordinary answers keep
    streaming as soon as their first words no longer match one of the refusal openings.
    """
    canonical = canonical_refusal_answer("I don't know", language)
    assert canonical is not None
    pending: list[TextDelta] = []
    prefix = ""
    mode = "undecided"

    async def combined() -> AsyncGenerator[StreamEvent]:
        yield first
        async for event in events:
            yield event

    async for event in combined():
        if mode == "refusal":
            if isinstance(event, Finish):
                yield event
            continue
        if mode == "normal":
            yield event
            continue
        if not isinstance(event, TextDelta):
            if isinstance(event, Finish):
                for item in pending:
                    yield item
                pending.clear()
                mode = "normal"
            yield event
            continue

        pending.append(event)
        prefix += event.text
        is_refusal, possible = _refusal_prefix_state(prefix)
        if is_refusal:
            refusal = canonical_refusal_answer(prefix, language)
            assert refusal is not None
            yield TextDelta(refusal)
            pending.clear()
            mode = "refusal"
        elif not possible:
            for item in pending:
                yield item
            pending.clear()
            mode = "normal"


async def answer_study_question(
    *,
    body: StudyQuestionRequest,
    request: Request,
    user: User,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    llm: LLMRegistry,
    store: VectorStore,
    http_client: httpx.AsyncClient,
    reranker: Reranker | None,
) -> Response:
    client: LLMClient = llm.get(body.backend)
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
    await session.commit()

    prompt = get_prompt(PROMPT_NAME, PROMPT_VERSION)
    call_context = CallContext(
        request_id=getattr(request.state, "request_id", None),
        tenant_id=str(user.tenant_id),
        user_id=str(user.id),
        feature="study_assistant",
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )
    search_question = await standalone_question(
        body.question, history, client=client, context=call_context
    )
    plan = await plan_search(
        search_question,
        embed=lambda text: embed_query(text, http_client, settings),
        model=lambda: client,
        context=call_context,
        settings=settings,
        may_rewrite=not history,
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
        hybrid=(body.mode or settings.SEARCH_MODE) == "hybrid",
        other_wordings=plan.other_wordings,
        rerank_question=search_question,
        log_context={
            "request_id": call_context.request_id,
            "tenant_id": call_context.tenant_id,
            "user_id": call_context.user_id,
            "feature": "study_assistant",
        },
    )

    system = await with_memories(
        _system_message(body.response_language),
        settings=settings,
        session_factory=session_factory,
        get_http=lambda: http_client,
        tenant_id=user.tenant_id,
        user_id=user.id,
        message=f"{body.course or ''}\n{body.question}",
    )
    results, sent_history = fit_ask(
        settings,
        system=system,
        history=history,
        results=results,
        question=body.question,
    )
    context = build_context(results)
    if results:
        events = client.stream(
            LLMRequest(
                _messages(body.question, body.course, sent_history, context, system),
                cache_system=True,
                context=call_context,
            )
        )
        served_model = client.model
    else:
        events = _no_sources(body.response_language)
        served_model = "none"

    try:
        first = await anext(events)
        if isinstance(first, StreamStart):
            served_model = first.model
            first = await anext(events)
    except (LLMError, StopAsyncIteration) as exc:
        await events.aclose()
        raise LLMUnavailableError() from exc
    except BaseException:
        await events.aclose()
        raise

    normalized_events = _canonicalize_refusal(first, events, body.response_language)
    try:
        first = await anext(normalized_events)
    except (LLMError, StopAsyncIteration) as exc:
        await normalized_events.aclose()
        raise LLMUnavailableError() from exc
    events = normalized_events

    if await request.is_disconnected():
        await events.aclose()
        return Response(status_code=499)

    conversation, user_message = await chat_service.start_turn(
        session,
        tenant_id=user.tenant_id,
        user_id=user.id,
        conversation=conversation,
        user_text=body.question,
    )

    def done_data(answer: str) -> dict[str, object]:
        return citation_data(answer, context)

    log_context = {
        "request_id": call_context.request_id,
        "tenant_id": call_context.tenant_id,
        "user_id": call_context.user_id,
        "feature": "study_assistant",
    }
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
            start_data={"search_query": plan.question},
            done_data=done_data,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-ID": str(conversation.id),
        },
        background=memory_task(
            settings=settings,
            client=client,
            session_factory=session_factory,
            http=http_client,
            tenant_id=user.tenant_id,
            user_id=user.id,
            message=f"Course: {body.course or ''}\n{body.question}",
            message_id=user_message.id,
            context=call_context,
        ),
    )
