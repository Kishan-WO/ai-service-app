import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ai_service.api.quota import used_today
from ai_service.core.config import get_settings
from ai_service.db.models import LLMCall

from .conftest import Registrar
from .fakes import FakeRegistry

CHAT = "/api/v1/chat"
Sessions = async_sessionmaker[AsyncSession]


async def tenant_of(client: httpx.AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    return uuid.UUID(me["tenant"]["id"])


async def spend(
    sessions: Sessions,
    tenant: uuid.UUID,
    *,
    tokens: int = 0,
    cost: str = "0",
    days_ago: int = 0,
) -> None:
    async with sessions() as session:
        session.add(
            LLMCall(
                tenant_id=tenant,
                feature="chat",
                backend="hosted",
                model="m",
                operation="stream",
                status="ok",
                input_tokens=tokens,
                cost_usd=Decimal(cost),
                latency_ms=1.0,
                created_at=datetime.now(UTC) - timedelta(days=days_ago),
            )
        )
        await session.commit()


def limit(monkeypatch: pytest.MonkeyPatch, *, tokens: int = 0, cost: float = 0.0) -> None:
    monkeypatch.setattr(get_settings(), "TENANT_DAILY_TOKEN_LIMIT", tokens)
    monkeypatch.setattr(get_settings(), "TENANT_DAILY_COST_LIMIT_USD", cost)


async def test_a_tenant_over_its_token_limit_is_refused(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await spend(session_factory, await tenant_of(client, auth_headers), tokens=1000)
    limit(monkeypatch, tokens=1000)

    response = await client.post(CHAT, json={"message": "hi"}, headers=auth_headers)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "TENANT_QUOTA_EXCEEDED"
    assert 0 < int(response.headers["retry-after"]) <= 86_400
    assert llm.hosted.requests == []  # no model call


async def test_the_money_limit_works_too(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await spend(session_factory, await tenant_of(client, auth_headers), cost="0.50")
    limit(monkeypatch, cost=0.50)

    response = await client.post(CHAT, json={"message": "hi"}, headers=auth_headers)

    assert response.status_code == 429


async def test_one_tenants_use_does_not_count_against_another(
    client: httpx.AsyncClient,
    register: Registrar,
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    busy = await register("busy@example.com")
    quiet = await register("quiet@example.com")
    await spend(session_factory, await tenant_of(client, busy), tokens=5000)
    limit(monkeypatch, tokens=1000)

    response = await client.post(CHAT, json={"message": "hi"}, headers=quiet)

    assert response.status_code == 200


async def test_reading_still_works_over_the_limit(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    session_factory: Sessions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await spend(session_factory, await tenant_of(client, auth_headers), tokens=5000)
    limit(monkeypatch, tokens=1000)

    response = await client.get("/api/v1/chat/conversations", headers=auth_headers)

    assert response.status_code == 200


async def test_yesterday_does_not_count(
    client: httpx.AsyncClient, auth_headers: dict[str, str], session_factory: Sessions
) -> None:
    tenant = await tenant_of(client, auth_headers)
    await spend(session_factory, tenant, tokens=900, days_ago=1)
    await spend(session_factory, tenant, tokens=100, cost="0.01")

    async with session_factory() as session:
        used = await used_today(session, tenant)

    assert (used.tokens, used.cost_usd) == (100, Decimal("0.01"))


async def test_with_no_limit_nothing_is_refused(
    client: httpx.AsyncClient, auth_headers: dict[str, str], session_factory: Sessions
) -> None:
    await spend(session_factory, await tenant_of(client, auth_headers), tokens=10**9)

    response = await client.post(CHAT, json={"message": "hi"}, headers=auth_headers)

    assert response.status_code == 200
