"""Day 18, task 3: the agent against plain RAG on the 10 multi-step tasks (evals/agent_tasks.jsonl).

    uv run python scripts/day18_agent_eval.py                  shows what it would send
    uv run python scripts/day18_agent_eval.py --send           REAL model and REAL judge
    uv run python scripts/day18_agent_eval.py --send --only A01,A02

Both setups get the same task and the same documents (the Day 11 Corpus tenant):
  agent      the hand-written agent of task 1, with the limits of task 2
  plain RAG  one search (5 chunks, as /ask uses) and one answer
Each answer goes to the Day 14 correctness judge with the expected answer and key points of the
task. Success is the judge's verdict. The path is kept apart: did the searches reach every
document the task needs? Every row is saved as it arrives, so a second run sends only what is
missing. An answer that could not be produced (the provider failed) is counted apart, not failed.
"""

import argparse
import asyncio
import json
import time
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.api.deps import get_reranker
from ai_service.core.config import Settings, get_settings
from ai_service.evals.judge import is_refusal, judge_correctness
from ai_service.services.agent import AgentLimits, run_agent
from ai_service.services.ask_context import build_context
from ai_service.services.ask_service import NO_ANSWER, ask_messages
from ai_service.services.llm import CallContext, LLMError, LLMRequest, SettingsLLMRegistry
from ai_service.services.llm_accounting import DbCallRecorder
from ai_service.services.llm_cost import compute_cost
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_service import embed_query
from ai_service.services.tools.builtin import ToolContext, registry
from ai_service.services.vector_store import PgVectorStore

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "evals" / "agent_tasks.jsonl"
OUT = ROOT / "scripts" / "results" / "day18_agent_vs_rag.json"
TENANT = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")  # Day 11 Corpus
SOURCES_SENT = 5  # what /ask sends by default
JUDGE_MODEL = "gemini-3.5-flash-lite"
PAUSE_SECONDS = 3.0  # gentle with the free request limit


def titles_in(observation: str) -> set[str]:
    """The document titles a search_docs result carried."""
    try:
        body = json.loads(observation)
    except json.JSONDecodeError:
        return set()
    found = body.get("result", {}).get("results", []) if isinstance(body, dict) else []
    return {str(item.get("title")) for item in found if isinstance(item, dict)}


async def judge(judge_client: Any, task: dict[str, Any], answer: str) -> dict[str, str]:
    if is_refusal(answer):  # the app's refusal sentence: every task here has an answer
        return {"verdict": "fail", "reason": "refused"}
    judgement = await judge_correctness(
        judge_client,
        question=task["task"],
        expected_answer=task["expected_answer"],
        key_points=task["key_points"],
        answer=answer,
    )
    return {"verdict": judgement.verdict, "reason": judgement.reason}


async def run_agent_task(
    task: dict[str, Any], client: Any, ctx: ToolContext, settings: Settings
) -> dict[str, Any]:
    started = time.perf_counter()
    result = await run_agent(
        client,
        task["task"],
        registry,
        ctx,
        system=get_prompt("agent_system", "v1").render(),
        prices=settings.LLM_PRICES,
        limits=AgentLimits(),
        context=CallContext(tenant_id=str(TENANT), feature="agent_eval"),
    )
    seen: set[str] = set()
    for action in result.actions:
        seen |= titles_in(action.observation)
    return {
        "answer": result.answer,
        "stop_reason": result.stop_reason,
        "steps": result.steps,
        "model_calls": result.model_calls,
        "searches": sum(1 for a in result.actions if a.tool == "search_docs"),
        "cost_usd": str(result.cost_usd) if result.cost_usd is not None else None,
        "tokens_in": result.usage.prompt_tokens if result.usage else None,
        "tokens_out": result.usage.output_tokens if result.usage else None,
        "titles_seen": sorted(seen),
        "path": [{"tool": a.tool, "arguments": a.arguments, "ok": a.ok} for a in result.actions],
        "ms": round((time.perf_counter() - started) * 1000),
    }


async def run_rag_task(
    task: dict[str, Any],
    client: Any,
    sessions: async_sessionmaker[AsyncSession],
    http_client: httpx.AsyncClient,
    settings: Settings,
) -> dict[str, Any]:
    started = time.perf_counter()
    question = task["task"]
    vector = await embed_query(question, http_client, settings)
    async with sessions() as session:
        results = await find_chunks(
            session,
            PgVectorStore(session),
            get_reranker(settings, http_client),
            settings,
            tenant_id=TENANT,
            question=question,
            query_vector=vector,
            limit=SOURCES_SENT,
            hybrid=settings.SEARCH_MODE == "hybrid",
        )
    seen = {str(r.metadata.get("title") or r.heading or "Untitled") for r in results}
    row: dict[str, Any] = {"titles_seen": sorted(seen), "searches": 1}
    if not results:  # as /ask: nothing found, so no model call
        row |= {"answer": NO_ANSWER, "model_calls": 0, "cost_usd": "0", "tokens_in": 0}
        row |= {"tokens_out": 0}
    else:
        messages = ask_messages(question, [], build_context(results))
        response = await client.generate(
            LLMRequest(
                messages,
                cache_system=True,
                context=CallContext(tenant_id=str(TENANT), feature="rag_eval"),
            )
        )
        cost = compute_cost(response.usage, settings.LLM_PRICES.get(response.model))
        usage = response.usage
        row |= {
            "answer": response.text,
            "model_calls": 1,
            "cost_usd": str(cost) if cost is not None else None,
            "tokens_in": usage.prompt_tokens if usage else None,
            "tokens_out": usage.output_tokens if usage else None,
        }
    row["ms"] = round((time.perf_counter() - started) * 1000)
    return row


def _cell(row: dict[str, Any]) -> str:
    if not row:
        return "-"
    verdict = row.get("verdict", row.get("status", "?"))
    return f"{verdict:<6} path {'yes' if row.get('path_ok') else 'no ':<3}"


def _summary(rows: dict[str, Any], tasks: list[dict[str, Any]], system: str) -> None:
    done = [rows.get(f"{t['id']}:{system}", {}) for t in tasks]
    done = [r for r in done if r.get("verdict") in ("pass", "fail")]
    if not done:
        return
    costs = [Decimal(r["cost_usd"]) for r in done if r.get("cost_usd") is not None]
    cost = sum(costs, Decimal(0)) / len(costs) if costs else None
    count = len(done)
    print(
        f"{system:<6} judged {count}  success {sum(r['verdict'] == 'pass' for r in done)}/{count}"
        f"  path complete {sum(bool(r['path_ok']) for r in done)}/{count}"
        f"  model calls {sum(r['model_calls'] for r in done) / count:.1f}"
        f"  usd/task {cost}  ms/task {sum(r['ms'] for r in done) / count:.0f}"
    )


def report(tasks: list[dict[str, Any]], rows: dict[str, Any]) -> None:
    print("\nid   kind                 | agent                  steps  usd         | plain RAG")
    for task in tasks:
        agent, rag = rows.get(f"{task['id']}:agent", {}), rows.get(f"{task['id']}:rag", {})
        print(
            f"{task['id']}  {task['kind']:<20} | {_cell(agent):<22} {agent.get('steps', '-'):>5}"
            f"  {agent.get('cost_usd', '-')!s:<11} | {_cell(rag)} {rag.get('cost_usd', '-')}"
        )
    print()
    _summary(rows, tasks, "agent")
    _summary(rows, tasks, "rag")


async def run(tasks: list[dict[str, Any]], send: bool) -> None:
    settings = get_settings()
    assert settings.VECTOR_STORE == "pgvector", "this script supports pgvector only"
    assert not settings.QUERY_REWRITE and not settings.MULTI_QUERY, "plain RAG means no extras"
    rows: dict[str, Any] = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    todo = [(t, s) for t in tasks for s in ("agent", "rag") if f"{t['id']}:{s}" not in rows]
    print(f"{len(tasks)} tasks, {len(todo)} runs missing (agent and rag), judge {JUDGE_MODEL}")
    if not send:
        print("nothing was sent (add --send)")
        report(tasks, rows)
        return

    engine = create_async_engine(settings.DATABASE_URL, hide_parameters=True)
    sessions: async_sessionmaker[AsyncSession] = async_sessionmaker(engine, expire_on_commit=False)
    llm = SettingsLLMRegistry(settings, DbCallRecorder(sessions))
    judge_settings = settings.model_copy(
        update={
            "LLM_LARGE_MODEL": JUDGE_MODEL,
            "LLM_RETRY_ATTEMPTS": 3,
            "LLM_LARGE_REQUESTS_PER_MINUTE": 0,
        }
    )
    judge_llm = SettingsLLMRegistry(judge_settings)
    try:
        client, judge_client = llm.get("hosted"), judge_llm.get("hosted_large")
        async with httpx.AsyncClient(timeout=30) as http_client:
            ctx = ToolContext(
                tenant_id=TENANT,
                session_factory=sessions,
                store_factory=PgVectorStore,
                reranker=get_reranker(settings, http_client),
                settings=settings,
                http_client=http_client,
            )
            for task, system in todo:
                key = f"{task['id']}:{system}"
                try:
                    if system == "agent":
                        row = await run_agent_task(task, client, ctx, settings)
                    else:
                        row = await run_rag_task(task, client, sessions, http_client, settings)
                    row["path_ok"] = set(task["required_titles"]) <= set(row["titles_seen"])
                    row |= await judge(judge_client, task, row["answer"])
                except LLMError as exc:
                    row = {"status": "error", "error": exc.kind}
                rows[key] = row
                OUT.parent.mkdir(exist_ok=True)
                OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
                print(f"  {key}: {row.get('verdict', row.get('status'))}", flush=True)
                await asyncio.sleep(PAUSE_SECONDS)
    finally:
        await llm.aclose()
        await judge_llm.aclose()
        await engine.dispose()
    report(tasks, rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--send", action="store_true", help="really call the model and the judge")
    parser.add_argument("--only", help="comma-separated task ids, for example A01,A02")
    arguments = parser.parse_args()
    tasks = [json.loads(line) for line in TASKS.read_text("utf-8").splitlines() if line.strip()]
    if arguments.only:
        wanted = set(arguments.only.split(","))
        tasks = [t for t in tasks if t["id"] in wanted]
    asyncio.run(run(tasks, arguments.send))


if __name__ == "__main__":
    main()