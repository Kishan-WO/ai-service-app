"""Day 18, task 3: the agent against plain RAG on the golden dev questions.

    uv run python scripts/day18_golden_compare.py                   shows what it would send
    uv run python scripts/day18_golden_compare.py --send            REAL model and REAL judge
    uv run python scripts/day18_golden_compare.py --send --limit 5  only the first 5 questions

Only development questions that have an answer and no earlier conversation (43 of the 65).
The holdout is never used here. Questions without an answer are left out: the agent does not
use the app's exact refusal sentence, so "refused when it should" would not be fair to it.

It reuses the functions of day18_agent_eval.py: the same agent, the same plain RAG, the same
correctness judge. Every row is saved as it arrives, so a second run sends only what is missing.
"""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
from day18_agent_eval import (
    JUDGE_MODEL,
    PAUSE_SECONDS,
    TENANT,
    judge,
    run_agent_task,
    run_rag_task,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.api.deps import get_reranker
from ai_service.core.config import get_settings
from ai_service.evals.report import load_golden
from ai_service.services.llm import LLMError, SettingsLLMRegistry
from ai_service.services.llm_accounting import DbCallRecorder
from ai_service.services.tools.builtin import ToolContext
from ai_service.services.vector_store import PgVectorStore

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden.jsonl"
OUT = ROOT / "scripts" / "results" / "day18_golden_agent_vs_rag.json"


def load_questions() -> list[dict[str, Any]]:
    """The golden items in the shape the Day 18 functions expect."""
    items = [i for i in load_golden(GOLDEN) if i.split == "dev" and i.answerable and not i.history]
    return [
        {
            "id": i.id,
            "kind": i.category,
            "task": i.question,
            "expected_answer": i.expected_answer,
            "key_points": i.key_points,
            "required_titles": [],  # the golden set names documents by path, not by title
        }
        for i in items
    ]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _line(rows: list[dict[str, Any]]) -> str:
    done = [r for r in rows if r.get("verdict") in ("pass", "fail")]
    if not done:
        return "nothing judged"
    costs = [float(r["cost_usd"]) for r in done if r.get("cost_usd") is not None]
    return (
        f"correct {sum(r['verdict'] == 'pass' for r in done)}/{len(done)}  "
        f"usd/q {_mean(costs):.5f}  model calls {_mean([r['model_calls'] for r in done]):.1f}  "
        f"s/q {_mean([r['ms'] for r in done]) / 1000:.1f}"
    )


def report(questions: list[dict[str, Any]], rows: dict[str, Any]) -> None:
    def pick(system: str, ids: set[str] | None = None) -> list[dict[str, Any]]:
        found = (rows.get(f"{q['id']}:{system}") for q in questions if not ids or q["id"] in ids)
        return [r for r in found if r]

    print(f"\nall ({len(questions)})\n  agent: {_line(pick('agent'))}")
    print(f"  rag:   {_line(pick('rag'))}")
    for kind in sorted({q["kind"] for q in questions}):
        ids = {q["id"] for q in questions if q["kind"] == kind}
        print(f"\n{kind} ({len(ids)})\n  agent: {_line(pick('agent', ids))}")
        print(f"  rag:   {_line(pick('rag', ids))}")
    agent = [r for r in pick("agent") if r.get("verdict")]
    no_search = [r for r in agent if r["steps"] == 0]
    stopped = [r for r in agent if r["stop_reason"] != "answered"]
    errors = [k for k, v in rows.items() if v.get("status") == "error"]
    print(f"\nagent answered without any search: {len(no_search)} of {len(agent)}")
    print(f"agent stopped by a limit: {len(stopped)} of {len(agent)}")
    print(f"runs that failed at the provider (counted apart): {len(errors)}")
    pairs = [(rows.get(f"{q['id']}:agent", {}), rows.get(f"{q['id']}:rag", {})) for q in questions]
    both = [(a, r) for a, r in pairs if a.get("verdict") and r.get("verdict")]
    only_agent = sum(a["verdict"] == "pass" and r["verdict"] == "fail" for a, r in both)
    only_rag = sum(a["verdict"] == "fail" and r["verdict"] == "pass" for a, r in both)
    print(f"correct only with the agent: {only_agent}   correct only with plain RAG: {only_rag}")


async def run(questions: list[dict[str, Any]], send: bool) -> None:
    settings = get_settings()
    assert settings.VECTOR_STORE == "pgvector", "this script supports pgvector only"
    assert not settings.QUERY_REWRITE and not settings.MULTI_QUERY, "plain RAG means no extras"
    rows: dict[str, Any] = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
    todo = [(q, s) for q in questions for s in ("agent", "rag") if f"{q['id']}:{s}" not in rows]
    print(f"{len(questions)} questions, {len(todo)} runs missing, judge {JUDGE_MODEL}")
    if not send:
        print("nothing was sent (add --send)")
        report(questions, rows)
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
            for question, system in todo:
                key = f"{question['id']}:{system}"
                try:
                    if system == "agent":
                        row = await run_agent_task(question, client, ctx, settings)
                    else:
                        row = await run_rag_task(question, client, sessions, http_client, settings)
                    row |= await judge(judge_client, question, row["answer"])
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
    report(questions, rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--send", action="store_true", help="really call the model and the judge")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    arguments = parser.parse_args()
    questions = load_questions()
    if arguments.limit:
        questions = questions[: arguments.limit]
    asyncio.run(run(questions, arguments.send))


if __name__ == "__main__":
    main()