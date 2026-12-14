"""/agent: an agent that asks a person before it does something risky (Day 18, task 5).

    POST /agent                       start a run
    GET  /agent/{run_id}              where it is
    POST /agent/{run_id}/approve      say yes or no to the action that waits

A run that asks for a risky tool stops and answers `waiting_for_approval`, with the exact call
that waits. Nothing is done until the person who started the run says yes.
"""

import logging
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    HttpClient,
    Llm,
    RerankerDep,
    SessionFactory,
    trace_user,
)
from ai_service.api.quota import enforce_quota
from ai_service.api.v1.stream import DisconnectCheck, sse_event
from ai_service.core.config import Settings
from ai_service.core.exceptions import TooManyAgentRunsError
from ai_service.db.models import User
from ai_service.schemas.agent import (
    ActionResponse,
    AgentRunRequest,
    AgentRunResponse,
    DecisionRequest,
    PendingCallResponse,
)
from ai_service.services import agent_runs
from ai_service.services.agent import AgentLimits
from ai_service.services.agent_graph import RunOutcome, resume_agent_run, start_agent_run
from ai_service.services.agent_persistence import sync_run
from ai_service.services.agent_runs import RUNS
from ai_service.services.agent_stream import AgentEvent, stream_resume, stream_start
from ai_service.services.llm import CallContext
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.qdrant_store import QdrantStore
from ai_service.services.tools.agent_tools import AGENT_TOOLS
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.vector_store import PgVectorStore, VectorStore

router = APIRouter(
    prefix="/agent", tags=["agent"], dependencies=[Depends(trace_user), Depends(enforce_quota)]
)
logger = logging.getLogger("ai_service.agent")


def _tool_context(
    request: Request,
    user: User,
    settings: Settings,
    session_factory: SessionFactory,
    http_client: HttpClient,
    reranker: RerankerDep,
) -> ToolContext:
    def make_store(session: AsyncSession) -> VectorStore:
        if settings.VECTOR_STORE == "qdrant":
            return QdrantStore(request.app.state.qdrant, settings.QDRANT_COLLECTION)
        return PgVectorStore(session)

    return ToolContext(
        tenant_id=user.tenant_id,  # from the login, never from the model
        session_factory=session_factory,
        store_factory=make_store,
        reranker=reranker,
        settings=settings,
        http_client=http_client,
    )


def _call_context(request: Request, user: User) -> CallContext:
    prompt = get_prompt("agent_system", "v1")
    return CallContext(
        request_id=getattr(request.state, "request_id", None),
        tenant_id=str(user.tenant_id),
        user_id=str(user.id),
        feature="agent",
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )


def _response(run_id: uuid.UUID, outcome: RunOutcome) -> AgentRunResponse:
    if outcome.status == "waiting_for_approval":
        return AgentRunResponse(
            run_id=run_id,
            status="waiting_for_approval",
            pending=[
                PendingCallResponse(id=p.id, tool=p.tool, arguments=p.arguments)
                for p in outcome.pending
            ],
        )
    result = outcome.result
    assert result is not None
    return AgentRunResponse(
        run_id=run_id,
        status="done",
        answer=result.answer,
        stop_reason=result.stop_reason,
        steps=result.steps,
        model_calls=result.model_calls,
        cost_usd=str(result.cost_usd) if result.cost_usd is not None else None,
        actions=[ActionResponse(step=a.step, tool=a.tool, ok=a.ok) for a in result.actions],
    )


@router.post("", response_model=AgentRunResponse)
async def start(
    body: AgentRunRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
    llm: Llm,
    session_factory: SessionFactory,
    http_client: HttpClient,
    reranker: RerankerDep,
) -> AgentRunResponse:
    """Start a run. It answers when the agent is done, or when it waits for your approval."""
    RUNS.purge()
    if RUNS.waiting_count(user.id) >= agent_runs.MAX_WAITING_PER_USER:
        raise TooManyAgentRunsError()

    run_id = uuid.uuid4()
    outcome = await start_agent_run(
        str(run_id),
        llm.get("hosted"),
        body.question,
        AGENT_TOOLS,
        _tool_context(request, user, settings, session_factory, http_client, reranker),
        system=get_prompt("agent_system", "v1").render(),
        prices=settings.LLM_PRICES,
        limits=AgentLimits(),
        context=_call_context(request, user),
    )
    RUNS.add(run_id, user.tenant_id, user.id, outcome)
    await sync_run(session_factory, run_id)
    return _response(run_id, outcome)


@router.get("/{run_id}", response_model=AgentRunResponse)
async def status(run_id: uuid.UUID, user: CurrentUser) -> AgentRunResponse:
    RUNS.purge()
    return _response(run_id, RUNS.get(run_id, user.id).outcome)


@router.post("/{run_id}/approve", response_model=AgentRunResponse)
async def approve(
    run_id: uuid.UUID,
    body: DecisionRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
    llm: Llm,
    session_factory: SessionFactory,
    http_client: HttpClient,
    reranker: RerankerDep,
) -> AgentRunResponse:
    """Answer the action that waits: `approve: true` runs it once, `false` refuses it.

    Only the user who started the run can answer, and only once for each question.
    """
    RUNS.purge()
    record = RUNS.claim(run_id, user.id)
    await sync_run(session_factory, run_id)  # forgotten before the action runs
    try:
        outcome = await resume_agent_run(
            str(run_id),
            body.approve,
            llm.get("hosted"),
            AGENT_TOOLS,
            _tool_context(request, user, settings, session_factory, http_client, reranker),
            prices=settings.LLM_PRICES,
            seconds_left=record.outcome.seconds_left,
            limits=AgentLimits(),
            context=_call_context(request, user),
        )
    except BaseException:
        RUNS.discard(run_id)  # an unexpected failure ends the run: it cannot be told what happened
        raise
    RUNS.settle(record, outcome)
    await sync_run(session_factory, run_id)  # it may be waiting again
    return _response(run_id, outcome)


# ---------- the same two actions, streamed as Server-Sent Events (task 6)

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
STREAM_FAILED: dict[str, object] = {
    "code": "INTERNAL_ERROR",
    "message": "The run could not be finished.",
}


async def agent_sse(
    request: DisconnectCheck,
    events: AsyncGenerator[AgentEvent],
    run_id: uuid.UUID,
    keep: Callable[[RunOutcome], None],
    save: Callable[[], Awaitable[None]] | None = None,  # to the database, after `keep`
) -> AsyncGenerator[str]:
    """Send the events of a run, and keep the run in the store once it ends.

    It ends in one of three ways:
      the run finished, or waits for a person   it is kept
      the client went away                      the run is stopped and dropped
      something broke                           an `error` event is sent, and the run is dropped
    """
    kept = False
    try:
        async for event in events:
            if event.outcome is not None:
                keep(event.outcome)  # before it is sent: the client may approve at once
                kept = True
                if save is not None:
                    await save()
            if await request.is_disconnected():
                logger.info("agent stream: the client left", extra={"run_id": str(run_id)})
                return
            data = event.data
            if event.name == "waiting_for_approval":
                data = {**data, "expires_in_seconds": agent_runs.WAITING_TTL_SECONDS}
            yield sse_event(event.name, data)
    except Exception:
        # the real error goes to our log only
        logger.exception("agent stream failed")
        yield sse_event("error", STREAM_FAILED)
    finally:
        await events.aclose()  # no more model calls for a run nobody is reading
        if not kept:
            RUNS.discard(run_id)


@router.post("/stream", response_class=StreamingResponse)
async def start_stream(
    body: AgentRunRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
    llm: Llm,
    session_factory: SessionFactory,
    http_client: HttpClient,
    reranker: RerankerDep,
) -> StreamingResponse:
    """Start a run and watch it.

    Events: `start` (the run id), `model` (the tools it asks for), `tool_result`, and at the end
    either `done` (the answer) or `waiting_for_approval` (what will run if you say yes).
    """
    RUNS.purge()
    if RUNS.waiting_count(user.id) >= agent_runs.MAX_WAITING_PER_USER:
        raise TooManyAgentRunsError()

    run_id = uuid.uuid4()
    tenant_id, user_id = user.tenant_id, user.id
    events = stream_start(
        str(run_id),
        llm.get("hosted"),
        body.question,
        AGENT_TOOLS,
        _tool_context(request, user, settings, session_factory, http_client, reranker),
        system=get_prompt("agent_system", "v1").render(),
        prices=settings.LLM_PRICES,
        limits=AgentLimits(),
        context=_call_context(request, user),
    )

    def keep(outcome: RunOutcome) -> None:
        RUNS.add(run_id, tenant_id, user_id, outcome)

    async def save() -> None:
        await sync_run(session_factory, run_id)

    return StreamingResponse(
        agent_sse(request, events, run_id, keep, save),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post("/{run_id}/approve/stream", response_class=StreamingResponse)
async def approve_stream(
    run_id: uuid.UUID,
    body: DecisionRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
    llm: Llm,
    session_factory: SessionFactory,
    http_client: HttpClient,
    reranker: RerankerDep,
) -> StreamingResponse:
    """Like `approve`, and watch the rest of the run: `decision`, `tool_result`, `done`."""
    RUNS.purge()
    record = RUNS.claim(run_id, user.id)  # a 404 or a 409 comes before the stream begins
    await sync_run(session_factory, run_id)  # forgotten before the action runs
    events = stream_resume(
        str(run_id),
        body.approve,
        llm.get("hosted"),
        AGENT_TOOLS,
        _tool_context(request, user, settings, session_factory, http_client, reranker),
        prices=settings.LLM_PRICES,
        seconds_left=record.outcome.seconds_left,
        limits=AgentLimits(),
        context=_call_context(request, user),
    )

    def keep(outcome: RunOutcome) -> None:
        RUNS.settle(record, outcome)

    async def save() -> None:
        await sync_run(session_factory, run_id)

    return StreamingResponse(
        agent_sse(request, events, run_id, keep, save),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
