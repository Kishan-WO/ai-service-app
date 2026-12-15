"""Study-agent routes backed by Day 22 MCP tools and the existing approval graph."""

import uuid

from fastapi import APIRouter, Depends, Request

from ai_service.api.deps import (
    AppSettings,
    CurrentUser,
    HttpClient,
    Llm,
    McpTransport,
    RerankerDep,
    SessionFactory,
    trace_user,
)
from ai_service.api.quota import enforce_quota
from ai_service.api.v1.agent import _response, _tool_context
from ai_service.core.exceptions import TooManyAgentRunsError
from ai_service.db.models import User
from ai_service.mcp_server.study_auth import create_study_mcp_token
from ai_service.schemas.agent import AgentRunRequest, AgentRunResponse, DecisionRequest
from ai_service.services import agent_runs
from ai_service.services.agent import AgentLimits
from ai_service.services.agent_graph import resume_agent_run, start_agent_run
from ai_service.services.agent_persistence import sync_run
from ai_service.services.agent_runs import RUNS
from ai_service.services.llm import CallContext
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.tools.study_mcp_tools import StudyMcpTools

router = APIRouter(
    prefix="/study/agent",
    tags=["study assistant"],
    dependencies=[Depends(trace_user), Depends(enforce_quota)],
)


def _study_context(request: Request, user: User) -> CallContext:
    prompt = get_prompt("study_agent", "v1")
    return CallContext(
        request_id=getattr(request.state, "request_id", None),
        tenant_id=str(user.tenant_id),
        user_id=str(user.id),
        feature="study_agent",
        prompt_name=prompt.name,
        prompt_version=prompt.version,
    )


async def _tools(user: User, transport: McpTransport) -> StudyMcpTools:
    return await StudyMcpTools.connect(
        token=create_study_mcp_token(user.id, user.tenant_id),
        user_id=user.id,
        tenant_id=user.tenant_id,
        transport=transport,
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
    transport: McpTransport,
) -> AgentRunResponse:
    """Answer from study material or pause before a teacher ticket is created."""
    RUNS.purge()
    if RUNS.waiting_count(user.id) >= agent_runs.MAX_WAITING_PER_USER:
        raise TooManyAgentRunsError()
    tools = await _tools(user, transport)
    run_id = uuid.uuid4()
    context = _study_context(request, user)
    outcome = await start_agent_run(
        str(run_id),
        llm.get("hosted"),
        body.question,
        tools,
        _tool_context(request, user, settings, session_factory, http_client, reranker),
        system=get_prompt("study_agent", "v1").render(),
        prices=settings.LLM_PRICES,
        limits=AgentLimits(),
        context=context,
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
    transport: McpTransport,
) -> AgentRunResponse:
    """Approve or reject the exact proposed ticket; only the initiating student may decide."""
    RUNS.purge()
    record = RUNS.get(run_id, user.id)
    # Connect before claiming the approval so an unavailable MCP process does not consume it.
    tools = await _tools(user, transport)
    record = RUNS.claim(run_id, user.id)
    await sync_run(session_factory, run_id)
    if body.approve:
        for call in record.outcome.pending:
            args = call.arguments or {}
            if call.tool == "create_doubt_ticket":
                title, description = args.get("title"), args.get("description")
                if isinstance(title, str) and isinstance(description, str):
                    tools.authorize_ticket(title, description)
    context = _study_context(request, user)
    try:
        outcome = await resume_agent_run(
            str(run_id),
            body.approve,
            llm.get("hosted"),
            tools,
            _tool_context(request, user, settings, session_factory, http_client, reranker),
            prices=settings.LLM_PRICES,
            seconds_left=record.outcome.seconds_left,
            limits=AgentLimits(),
            context=context,
        )
    except BaseException:
        RUNS.discard(run_id)
        raise
    RUNS.settle(record, outcome)
    await sync_run(session_factory, run_id)
    return _response(run_id, outcome)
