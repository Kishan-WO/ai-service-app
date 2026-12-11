"""/memories: what the assistant remembers about you, and forgetting it (Day 19).

    GET    /memories        your current facts, newest first
    DELETE /memories/{id}   forget one, with its older versions

Every query filters on the tenant AND the user, both taken from the login.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from ai_service.api.deps import CurrentUser, DbSession
from ai_service.core.exceptions import MemoryNotFoundError
from ai_service.db.models import Memory

router = APIRouter(prefix="/memories", tags=["memories"])


class MemoryResponse(BaseModel):
    """The vector is left out: it means nothing to a person."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fact: str
    category: str
    source_message_id: int | None
    created_at: datetime


class MemoryList(BaseModel):
    items: list[MemoryResponse]
    total: int
    limit: int
    offset: int


@router.get("", response_model=MemoryList)
async def list_memories(
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MemoryList:
    """What is remembered about you now. Replaced facts are not listed."""
    mine = (
        Memory.tenant_id == user.tenant_id,
        Memory.user_id == user.id,
        Memory.superseded_by.is_(None),
    )
    total = await session.scalar(select(func.count()).select_from(Memory).where(*mine))
    rows = await session.scalars(
        select(Memory)
        .where(*mine)
        .order_by(Memory.created_at.desc(), Memory.id)
        .limit(limit)
        .offset(offset)
    )
    return MemoryList(
        items=[MemoryResponse.model_validate(m) for m in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: uuid.UUID, user: CurrentUser, session: DbSession) -> Response:
    """Forget a fact. The database also removes the older facts it replaced."""
    memory = await session.scalar(
        select(Memory).where(
            Memory.id == memory_id,
            Memory.tenant_id == user.tenant_id,
            Memory.user_id == user.id,
        )
    )
    if memory is None:
        raise MemoryNotFoundError()
    await session.delete(memory)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
