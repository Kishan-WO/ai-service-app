"""A daily limit for each tenant: tokens and money (Day 21, task 3).

The check runs BEFORE a route that calls a model. What was used is read from `llm_calls`,
where every model call is already recorded. 0 means no limit.

Two limits of this way of doing it:
    requests that run at the same moment can pass the limit together, so a tenant can go
    over it by what is in flight
    embeddings and re-ranking are not in `llm_calls`, so they are not counted
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.api.deps import AppSettings, CurrentUser, DbSession
from ai_service.core.exceptions import AppError
from ai_service.db.models import LLMCall

logger = logging.getLogger("ai_service.quota")


class TenantQuotaError(AppError):
    status_code = 429
    code = "TENANT_QUOTA_EXCEEDED"
    message = "Your organisation has used its limit for today. It starts again at 00:00 UTC."


@dataclass(frozen=True)
class Used:
    tokens: int
    cost_usd: Decimal


def _midnight(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


async def used_today(
    session: AsyncSession, tenant_id: uuid.UUID, *, now: datetime | None = None
) -> Used:
    """What this tenant's model calls have used since midnight UTC."""
    tokens = (
        func.coalesce(LLMCall.input_tokens, 0)
        + func.coalesce(LLMCall.output_tokens, 0)
        + func.coalesce(LLMCall.cache_read_tokens, 0)
        + func.coalesce(LLMCall.cache_write_tokens, 0)
    )
    row = (
        await session.execute(
            select(func.sum(tokens), func.sum(LLMCall.cost_usd)).where(
                LLMCall.tenant_id == tenant_id,
                LLMCall.created_at >= _midnight(now or datetime.now(UTC)),
            )
        )
    ).one()
    return Used(int(row[0] or 0), Decimal(str(row[1] or 0)))


async def enforce_quota(
    request: Request, user: CurrentUser, session: DbSession, settings: AppSettings
) -> None:
    """A dependency of the routers that call a model. Only a POST spends anything."""
    token_limit = settings.TENANT_DAILY_TOKEN_LIMIT
    cost_limit = Decimal(str(settings.TENANT_DAILY_COST_LIMIT_USD))
    if request.method != "POST" or not (token_limit or cost_limit):
        return
    now = datetime.now(UTC)
    used = await used_today(session, user.tenant_id, now=now)
    await session.commit()  # no database connection is held while the model is called
    if (token_limit and used.tokens >= token_limit) or (cost_limit and used.cost_usd >= cost_limit):
        logger.warning(
            "tenant limit reached: %d tokens, %s USD today",
            used.tokens,
            used.cost_usd,
            extra={"tenant_id": str(user.tenant_id)},
        )
        wait = _midnight(now) + timedelta(days=1) - now
        raise TenantQuotaError(headers={"Retry-After": str(int(wait.total_seconds()) + 1)})
