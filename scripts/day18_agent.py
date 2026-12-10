"""Day 18, task 1: run the agent on one question and print every step. Calls the REAL model.

Run it like this:

    uv run python scripts/day18_agent.py <user email> "your question"
"""

import argparse
import asyncio
import json
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.api.deps import get_reranker
from ai_service.core.config import get_settings
from ai_service.db.models import User
from ai_service.services.agent import AgentLimits, run_agent
from ai_service.services.llm import CallContext, SettingsLLMRegistry
from ai_service.services.llm_accounting import DbCallRecorder
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.tools.builtin import ToolContext, registry
from ai_service.services.vector_store import PgVectorStore


async def run(email: str, question: str, limits: AgentLimits) -> None:
    settings = get_settings()
    assert settings.VECTOR_STORE == "pgvector", "this script supports pgvector only"
    engine = create_async_engine(settings.DATABASE_URL, hide_parameters=True)
    sessions: async_sessionmaker[AsyncSession] = async_sessionmaker(engine, expire_on_commit=False)
    llm = SettingsLLMRegistry(settings, DbCallRecorder(sessions))
    try:
        async with sessions() as session:
            user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            raise SystemExit(f"no user with the email {email}")

        async with httpx.AsyncClient(timeout=30) as http_client:
            ctx = ToolContext(
                tenant_id=user.tenant_id,
                session_factory=sessions,
                store_factory=PgVectorStore,
                reranker=get_reranker(settings, http_client),
                settings=settings,
                http_client=http_client,
            )
            result = await run_agent(
                llm.get("hosted"),
                question,
                registry,
                ctx,
                system=get_prompt("agent_system", "v1").render(),
                prices=settings.LLM_PRICES,
                limits=limits,
                context=CallContext(
                    tenant_id=str(user.tenant_id), user_id=str(user.id), feature="agent"
                ),
            )
    finally:
        await llm.aclose()
        await engine.dispose()

    for action in result.actions:
        arguments = json.dumps(action.arguments, ensure_ascii=False)
        print(f"step {action.step}: {action.tool}({arguments})")
        print(f"        {'ok' if action.ok else 'ERROR'}, {len(action.observation)} characters")
    used = result.usage
    print(
        f"\nstopped: {result.stop_reason} after {result.steps} steps, "
        f"{result.model_calls} model calls"
    )
    if used:
        print(f"tokens: {used.prompt_tokens} in, {used.output_tokens} out")
    print(f"cost: {result.cost_usd} USD" if result.cost_usd is not None else "cost: unknown")
    print(f"\n{result.answer}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Day 18 agent on one question.")
    parser.add_argument("email", help="whose documents to search")
    parser.add_argument("question")
    defaults = AgentLimits()
    parser.add_argument("--max-steps", type=int, default=defaults.max_steps)
    parser.add_argument("--max-seconds", type=float, default=defaults.max_seconds)
    parser.add_argument("--max-cost", type=Decimal, default=defaults.max_cost_usd, help="USD")
    arguments = parser.parse_args()
    limits = AgentLimits(
        max_steps=arguments.max_steps,
        max_seconds=arguments.max_seconds,
        max_cost_usd=arguments.max_cost,
    )
    asyncio.run(run(arguments.email, arguments.question, limits))


if __name__ == "__main__":
    main()
