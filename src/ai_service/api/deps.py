"""Shared FastAPI dependencies. The tenant always comes from the authenticated user."""

import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

import httpx
import httpx2
import jwt
from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.core.config import Settings, get_settings
from ai_service.core.exceptions import NotAuthenticatedError, RerankerNotConfiguredError
from ai_service.core.security import decode_access_token
from ai_service.core.tracing import get_tracer
from ai_service.db.models import User
from ai_service.db.session import async_session_factory, get_db_session
from ai_service.services import bge_rerank
from ai_service.services.cohere_rerank import CohereReranker
from ai_service.services.job_queue import JobQueue
from ai_service.services.llm import LLMRegistry
from ai_service.services.qdrant_store import QdrantStore
from ai_service.services.rerank import Reranker
from ai_service.services.vector_store import PgVectorStore, VectorStore

DbSession = Annotated[AsyncSession, Depends(get_db_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]

# auto_error=False so a missing token produces our own error envelope.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{get_settings().API_V1_PREFIX}/auth/token", auto_error=False
)


async def get_current_user(
    request: Request,
    token: Annotated[str | None, Depends(oauth2_scheme)],
    session: DbSession,
) -> User:
    if token is None:
        raise NotAuthenticatedError()
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
        token_tenant_id = uuid.UUID(payload["tenant_id"])
    except jwt.PyJWTError, KeyError, ValueError, TypeError:
        raise NotAuthenticatedError("Invalid or expired token.") from None

    user = await session.get(User, user_id)
    # The tenant in the token must match the user's real tenant.
    if user is None or user.tenant_id != token_tenant_id:
        raise NotAuthenticatedError("Invalid or expired token.")

    # picked up by the request-logging middleware
    request.state.tenant_id = str(user.tenant_id)
    request.state.user_id = str(user.id)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def trace_user(request: Request, user: CurrentUser) -> AsyncGenerator[None]:
    """Day 15: puts the user (and the conversation, if the body names one) on every span of
    the request. A dependency with `yield` is left only when the response is finished, so a
    streamed answer is inside it."""
    conversation = None
    try:
        body = await request.json()  # the body is read already: this does not read it again
        conversation = body.get("conversation_id") if isinstance(body, dict) else None
    except Exception:
        pass  # no JSON body: no conversation to name
    with get_tracer().attributes(
        user_id=str(user.id),
        session_id=str(conversation) if conversation else None,
        tags=[request.url.path.rstrip("/").rsplit("/", 1)[-1]],
        metadata={"tenant_id": str(user.tenant_id)},
    ):
        yield


def get_http_client(request: Request) -> httpx.AsyncClient:
    """The shared client created once in the app lifespan."""
    client: httpx.AsyncClient | None = getattr(request.app.state, "http_client", None)
    if client is None:
        client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0))
    return client


HttpClient = Annotated[httpx.AsyncClient, Depends(get_http_client)]


def get_mcp_transport() -> httpx2.AsyncBaseTransport | None:
    """None means a real network connection to the MCP server. Tests put their own here."""
    return None


McpTransport = Annotated[httpx2.AsyncBaseTransport | None, Depends(get_mcp_transport)]


def get_vector_store(request: Request, session: DbSession, settings: AppSettings) -> VectorStore:
    """The store chosen by VECTOR_STORE: search reads it, document deletion cleans it."""
    if settings.VECTOR_STORE == "qdrant":
        return QdrantStore(request.app.state.qdrant, settings.QDRANT_COLLECTION)
    return PgVectorStore(session)


VectorStoreDep = Annotated[VectorStore, Depends(get_vector_store)]


def get_reranker(settings: AppSettings, http_client: HttpClient) -> Reranker | None:
    """The re-ranker chosen by RERANKER; None keeps the order of the search. A choice that
    cannot work is an error, not silently ignored."""
    if settings.RERANKER == "none":
        return None
    if settings.RERANKER == "cohere" and settings.COHERE_API_KEY is not None:
        return CohereReranker(
            http_client,
            api_key=settings.COHERE_API_KEY,
            model=settings.COHERE_RERANK_MODEL,
            url=settings.COHERE_RERANK_URL,
        )
    if settings.RERANKER == "bge" and bge_rerank.can_run(
        settings.BGE_RERANK_MODEL, settings.BGE_RERANK_REVISION
    ):
        return bge_rerank.bge_reranker(
            settings.BGE_RERANK_MODEL,
            settings.BGE_RERANK_REVISION,
            settings.BGE_MAX_LENGTH,
            settings.BGE_BATCH_SIZE,
        )
    # "cohere" without a key, or "bge" without its packages or model files
    raise RerankerNotConfiguredError()


RerankerDep = Annotated[Reranker | None, Depends(get_reranker)]


def get_llm_registry(request: Request) -> LLMRegistry:
    """The model providers created once in the app lifespan. Tests override this with a fake."""
    registry: LLMRegistry = request.app.state.llm
    return registry


Llm = Annotated[LLMRegistry, Depends(get_llm_registry)]


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Sessions that outlive the request (the chat stream saves its reply after the handler)."""
    return async_session_factory


SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]


def get_job_queue(request: Request) -> JobQueue:
    """The queue of the background worker. Tests override this with a fake."""
    queue: JobQueue = request.app.state.job_queue
    return queue


JobQueueDep = Annotated[JobQueue, Depends(get_job_queue)]
