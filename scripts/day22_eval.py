"""Run the Day 22 Study Assistant golden set against retrieval and no-retrieval baselines.

    python scripts/day22_eval.py                 preview the run; no model calls
    python scripts/day22_eval.py --send           answer and judge all 30 questions
    python scripts/day22_eval.py --send --split dev
    python scripts/day22_eval.py --send --refresh-holdout

Answers and verdicts are saved under .eval-cache/day22 after each call so an interrupted run can
resume. The final report is written to evals/day22/evaluation-report.json.
"""

import argparse
import asyncio
import json
import math
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.api.deps import get_reranker
from ai_service.core.config import Settings, get_settings
from ai_service.evals.judge import judge_correctness, judge_faithfulness
from ai_service.schemas.search import SearchResultItem
from ai_service.services.ask_context import build_context
from ai_service.services.ask_service import citation_data
from ai_service.services.context_assembly import fit_ask
from ai_service.services.llm import CallContext, LLMClient, SettingsLLMRegistry
from ai_service.services.llm_cost import compute_cost
from ai_service.services.llm_types import LLMRequest
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_plan import plan_search
from ai_service.services.search_service import embed_query
from ai_service.services.study_assistant import (
    _messages,
    _no_sources,
    _system_message,
    canonical_refusal_answer,
)
from ai_service.services.vector_store import PgVectorStore

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "day22" / "golden.jsonl"
STATE = ROOT / ".eval-cache" / "day22" / "evaluation-state.json"
REPORT = ROOT / "evals" / "day22" / "evaluation-report.json"
TENANT = uuid.UUID("13a3d55c-d049-46c5-afaf-b66a8373f0f5")
LIMIT = 5
JUDGE_MODEL = "gemini-3.5-flash-lite"
ANSWER_PAUSE = 5.1
JUDGE_PAUSE = 6.1


def load_items(split: str) -> list[dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in GOLDEN.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if split != "all":
        rows = [row for row in rows if row["split"] == split]
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Day 22 golden set has duplicate ids")
    return rows


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def response_row(
    *,
    response,
    started: float,
    sources: list[SearchResultItem],
    query: str | None,
    answer: str | None = None,
) -> dict[str, Any]:
    text = answer if answer is not None else response.text
    usage = response.usage if response is not None else None
    model = response.model if response is not None else "none"
    cost_usd = None
    if usage is not None:
        prices = get_settings().LLM_PRICES
        cost = compute_cost(usage, prices.get(model))
        cost_usd = str(cost) if cost is not None else None
    context = build_context(sources)
    return {
        "answer": text,
        "model": model,
        "usage": asdict(usage) if usage is not None else None,
        "cost_usd": cost_usd,
        "ms": round((time.perf_counter() - started) * 1000, 1),
        "search_query": query,
        "retrieved": [
            {
                "chunk_id": str(item.id),
                "document_id": str(item.document_id),
                "chunk_index": item.chunk_index,
                "page_start": item.metadata.get("page_start"),
                "page_end": item.metadata.get("page_end"),
                "title": item.metadata.get("title") or item.heading,
                "score": item.score,
                "text": item.text,
            }
            for item in sources
        ],
        "citations": citation_data(text, context),
    }


async def generate_retrieval_answer(
    item: dict[str, Any],
    *,
    session: AsyncSession,
    settings: Settings,
    client: LLMClient,
    http_client: httpx.AsyncClient,
    reranker,
) -> dict[str, Any]:
    started = time.perf_counter()
    call_context = CallContext(
        tenant_id=str(TENANT),
        feature="study_assistant_eval",
        prompt_name="study_assistant",
        prompt_version="v1",
    )
    plan = await plan_search(
        item["question"],
        embed=lambda text: embed_query(text, http_client, settings),
        model=lambda: client,
        context=call_context,
        settings=settings,
        may_rewrite=True,
    )
    results = await find_chunks(
        session,
        PgVectorStore(session),
        reranker,
        settings,
        tenant_id=TENANT,
        question=plan.question,
        query_vector=plan.vector,
        limit=LIMIT,
        hybrid=settings.SEARCH_MODE == "hybrid",
        other_wordings=plan.other_wordings,
        rerank_question=plan.question,
        log_context={"tenant_id": str(TENANT), "feature": "study_assistant_eval"},
    )
    system = _system_message(item["language"])
    results, _ = fit_ask(
        settings,
        system=system,
        history=[],
        results=results,
        question=item["question"],
    )
    context = build_context(results)
    if not results:
        pieces: list[str] = []
        async for event in _no_sources(item["language"]):
            if hasattr(event, "text"):
                pieces.append(event.text)
        return response_row(
            response=None,
            started=started,
            sources=[],
            query=plan.question,
            answer="".join(pieces),
        )
    messages = _messages(item["question"], None, [], context, system)
    response = await client.generate(
        LLMRequest(messages, cache_system=True, context=call_context)
    )
    refusal = canonical_refusal_answer(response.text, item["language"])
    return response_row(
        response=response,
        started=started,
        sources=results,
        query=plan.question,
        answer=refusal,
    )


async def generate_no_retrieval_answer(
    item: dict[str, Any], *, client: LLMClient
) -> dict[str, Any]:
    started = time.perf_counter()
    system = _system_message(item["language"])
    messages = _messages(item["question"], None, [], build_context([]), system)
    response = await client.generate(
        LLMRequest(
            messages,
            cache_system=True,
            context=CallContext(
                feature="study_assistant_no_retrieval_baseline",
                prompt_name="study_assistant",
                prompt_version="v1",
            ),
        )
    )
    return response_row(response=response, started=started, sources=[], query=None)


def record_refusal(answer: str, language: str) -> bool:
    refusals = {
        "english": "I don't know based on the provided study material.",
        "hindi": "दिए गए अध्ययन सामग्री के आधार पर मुझे इसका उत्तर नहीं पता।",
        "hinglish": "Diye gaye study material ke basis par mujhe iska jawab nahi pata.",
    }
    return answer.strip() == refusals[language]


async def judge_answer(
    item: dict[str, Any],
    answer: dict[str, Any],
    *,
    setup: str,
    judge_client: LLMClient,
    verdicts: dict[str, Any],
) -> None:
    key = f"{item['id']}:{setup}:correctness"
    if key not in verdicts:
        judgement = await judge_correctness(
            judge_client,
            question=item["question"],
            expected_answer=item["expected_answer"]
            or "I don't know based on the provided study material.",
            key_points=item["key_points"],
            answer=answer["answer"],
            context=CallContext(feature="day22_eval_judge"),
        )
        verdicts[key] = {
            "verdict": judgement.verdict,
            "reason": judgement.reason,
            "error": judgement.error,
            "model": judgement.response.model,
            "usage": asdict(judgement.response.usage) if judgement.response.usage else None,
        }

    faith_key = f"{item['id']}:{setup}:faithfulness"
    if setup == "retrieval" and faith_key not in verdicts and answer["retrieved"]:
        if record_refusal(answer["answer"], item["language"]):
            verdicts[faith_key] = {"verdict": "not_applicable", "reason": "refusal"}
        else:
            judgement = await judge_faithfulness(
                judge_client,
                sources=[result["text"] for result in answer["retrieved"]],
                answer=answer["answer"],
                context=CallContext(feature="day22_eval_judge"),
            )
            verdicts[faith_key] = {
                "verdict": judgement.verdict,
                "reason": judgement.reason,
                "error": judgement.error,
                "unverified_quotes": list(judgement.unverified_quotes),
                "model": judgement.response.model,
                "usage": asdict(judgement.response.usage) if judgement.response.usage else None,
            }


async def evaluate(items: list[dict[str, Any]], send: bool) -> None:
    settings = get_settings()
    if settings.VECTOR_STORE != "pgvector":
        raise RuntimeError("Day 22 evaluation currently supports pgvector only")
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {
        "answers": {}, "verdicts": {}
    }
    answers: dict[str, Any] = state["answers"]
    verdicts: dict[str, Any] = state["verdicts"]
    needed_answers = [
        f"{item['id']}:{setup}"
        for item in items
        for setup in ("retrieval", "no_retrieval")
        if (
            f"{item['id']}:{setup}" not in answers
            or answers[f"{item['id']}:{setup}"].get("status") == "error"
        )
    ]
    needed_judges = sum(
        f"{item['id']}:{setup}:correctness" not in verdicts
        for item in items
        for setup in ("retrieval", "no_retrieval")
    )
    print(
        f"questions: {len(items)} | answers missing: {len(needed_answers)} "
        f"| correctness judgements missing: {needed_judges} "
        f"| possible retrieval faithfulness judgements: {len(items)} | judge: {JUDGE_MODEL}"
    )
    if not send:
        print("preview only; add --send to run model and judge calls")
        return

    engine = create_async_engine(
        settings.DATABASE_URL,
        hide_parameters=True,
        connect_args={"server_settings": {"default_transaction_read_only": "on"}},
    )
    sessions: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, expire_on_commit=False
    )
    answer_settings = settings.model_copy(
        update={"LLM_REQUESTS_PER_MINUTE": 0, "LLM_LARGE_REQUESTS_PER_MINUTE": 0}
    )
    answer_registry = SettingsLLMRegistry(answer_settings)
    judge_settings = settings.model_copy(
        update={
            "LLM_LARGE_MODEL": JUDGE_MODEL,
            "LLM_RETRY_ATTEMPTS": 2,
            "LLM_REQUESTS_PER_MINUTE": 0,
            "LLM_LARGE_REQUESTS_PER_MINUTE": 0,
        }
    )
    judge_registry = SettingsLLMRegistry(judge_settings)
    try:
        answer_client = answer_registry.get("hosted")
        judge_client = judge_registry.get("hosted_large")
        async with httpx.AsyncClient(timeout=30) as http_client:
            reranker = get_reranker(settings, http_client)
            for item in items:
                for setup in ("retrieval", "no_retrieval"):
                    key = f"{item['id']}:{setup}"
                    if key not in answers or answers[key].get("status") == "error":
                        try:
                            if setup == "retrieval":
                                async with sessions() as session:
                                    answer = await generate_retrieval_answer(
                                        item,
                                        session=session,
                                        settings=settings,
                                        client=answer_client,
                                        http_client=http_client,
                                        reranker=reranker,
                                    )
                            else:
                                answer = await generate_no_retrieval_answer(
                                    item, client=answer_client
                                )
                            answers[key] = answer
                            write_json(STATE, state)
                            print(f"answer {key} saved", flush=True)
                            await asyncio.sleep(ANSWER_PAUSE)
                        except Exception as exc:
                            answers[key] = {"status": "error", "error": type(exc).__name__}
                            write_json(STATE, state)
                            print(f"answer {key} error: {type(exc).__name__}", flush=True)

                    answer = answers.get(key, {})
                    if answer.get("status") == "error":
                        continue
                    correctness_key = f"{item['id']}:{setup}:correctness"
                    faith_key = f"{item['id']}:{setup}:faithfulness"
                    if correctness_key not in verdicts or (
                        setup == "retrieval"
                        and answer["retrieved"]
                        and faith_key not in verdicts
                    ):
                        try:
                            await judge_answer(
                                item,
                                answer,
                                setup=setup,
                                judge_client=judge_client,
                                verdicts=verdicts,
                            )
                            write_json(STATE, state)
                            print(f"judged {item['id']}:{setup}", flush=True)
                            await asyncio.sleep(JUDGE_PAUSE)
                        except Exception as exc:
                            verdicts.setdefault(
                                correctness_key,
                                {"verdict": "error", "error": type(exc).__name__},
                            )
                            write_json(STATE, state)
                            print(
                                f"judge {item['id']}:{setup} error: {type(exc).__name__}",
                                flush=True,
                            )
    finally:
        await answer_registry.aclose()
        await judge_registry.aclose()
        await engine.dispose()
    report(items, state, settings)


def report(items: list[dict[str, Any]], state: dict[str, Any], settings: Settings) -> None:
    answers: dict[str, Any] = state["answers"]
    verdicts: dict[str, Any] = state["verdicts"]
    summary: dict[str, Any] = {}
    print("\nsetup          n   correct pass   faithful pass  hit@5  mean USD  p95 ms")
    for setup in ("retrieval", "no_retrieval"):
        rows = [(item, answers.get(f"{item['id']}:{setup}", {})) for item in items]
        valid = [(item, row) for item, row in rows if row and row.get("status") != "error"]
        correct = [
            verdicts.get(f"{item['id']}:{setup}:correctness", {}).get("verdict")
            for item, _ in valid
        ]
        faith = [
            verdicts.get(f"{item['id']}:{setup}:faithfulness", {}).get("verdict")
            for item, _ in valid
            if setup == "retrieval"
        ]
        hits = []
        for item, row in valid:
            if not item["answerable"] or setup != "retrieval":
                continue
            expected_title = (
                "Planetary Fact Sheet - Metric Study Table"
                if item["source"] == "planetary-fact-sheet-study-table.pdf"
                else "Space-Based Astronomy Educator Guide"
            )
            hits.append(any(
                result.get("title") == expected_title
                and result.get("page_start") is not None
                and result.get("page_end") is not None
                and result.get("page_start") <= item["source_page"] <= result.get("page_end")
                for result in row.get("retrieved", [])
            ))
        costs = [
            float(row["cost_usd"])
            for _, row in valid
            if row.get("cost_usd") is not None
        ]
        times = [float(row["ms"]) for _, row in valid if row.get("ms") is not None]
        entry = {
            "questions": len(valid),
            "correctness_pass": sum(v == "pass" for v in correct),
            "correctness_judged": sum(v in {"pass", "fail"} for v in correct),
            "faithfulness_pass": sum(v == "pass" for v in faith),
            "faithfulness_judged": sum(v in {"pass", "fail"} for v in faith),
            "retrieval_hit_at_5": (sum(hits) / len(hits)) if hits else None,
            "answer_model_usd_mean": (sum(costs) / len(costs)) if costs else None,
            "answer_p95_ms": sorted(times)[math.ceil(0.95 * len(times)) - 1] if times else None,
            "by_language": {},
            "exact_refusals": {
                "questions": sum(not item["answerable"] for item in items),
                "pass": sum(
                    row.get("answer", "").strip() == item["expected_answer"]
                    for item in items
                    if not item["answerable"]
                    for row in [answers.get(f"{item['id']}:{setup}", {})]
                ),
            },
        }
        for language in ("english", "hindi", "hinglish"):
            chosen = [item for item in items if item["language"] == language]
            entry["by_language"][language] = {
                "questions": len(chosen),
                "correct_pass": sum(
                    verdicts.get(f"{item['id']}:{setup}:correctness", {}).get("verdict") == "pass"
                    for item in chosen
                ),
            }
        summary[setup] = entry
        hit = "n/a" if entry["retrieval_hit_at_5"] is None else f"{entry['retrieval_hit_at_5']:.2f}"
        usd = (
            "n/a"
            if entry["answer_model_usd_mean"] is None
            else f"{entry['answer_model_usd_mean']:.5f}"
        )
        p95_ms = "n/a" if entry["answer_p95_ms"] is None else f"{entry['answer_p95_ms']:.0f}"
        faith_text = (
            f"{entry['faithfulness_pass']}/{entry['faithfulness_judged']}"
            if setup == "retrieval" else "n/a"
        )
        print(
            f"{setup:<14}{entry['questions']:>3}  "
            f"{entry['correctness_pass']}/{entry['correctness_judged']:<10} "
            f"{faith_text:<13} {hit:>5}  {usd:>8}  {p95_ms:>6}"
        )
    retrieval_rows = [
        (item, answers.get(f"{item['id']}:retrieval", {})) for item in items
    ]
    retrieval_rows = [
        (item, row) for item, row in retrieval_rows if row and row.get("status") != "error"
    ]
    invalid_citations = sum(
        len(row.get("citations", {}).get("invalid_citations", []))
        for _, row in retrieval_rows
    )
    total_citations = sum(
        len(row.get("citations", {}).get("citations", []))
        for _, row in retrieval_rows
    )
    slowest = sorted(
        (
            {
                "id": item["id"],
                "latency_ms": row["ms"],
                "answer": row["answer"],
                "correctness": verdicts.get(
                    f"{item['id']}:retrieval:correctness", {}
                ).get("verdict"),
                "faithfulness": verdicts.get(
                    f"{item['id']}:retrieval:faithfulness", {}
                ).get("verdict", "not_applicable"),
            }
            for item, row in retrieval_rows
            if row.get("ms") is not None
        ),
        key=lambda row: row["latency_ms"],
        reverse=True,
    )[:5]
    report_data = {
        "dataset": str(GOLDEN.relative_to(ROOT)),
        "questions": len(items),
        "dataset_composition": {
            "answerable": sum(item["answerable"] for item in items),
            "unanswerable": sum(not item["answerable"] for item in items),
            "by_language": {
                language: sum(item["language"] == language for item in items)
                for language in ("english", "hindi", "hinglish")
            },
        },
        "judge_model": JUDGE_MODEL,
        "answer_model": settings.LLM_MODEL,
        "limit": LIMIT,
        "tenant": "day22-test-tenant",
        "retrieval_mode": settings.SEARCH_MODE,
        "summary": summary,
        "citation_validation": {
            "retrieval_answers": len(retrieval_rows),
            "citation_count": total_citations,
            "invalid_citation_count": invalid_citations,
        },
        "slowest_answers_review": slowest,
        "answers": answers,
        "verdicts": verdicts,
    }
    write_json(REPORT, report_data)
    print(f"\nreport: {REPORT}")


async def main(args: argparse.Namespace) -> None:
    items = load_items(args.split)
    if args.limit:
        items = items[:args.limit]
    if args.refresh_holdout and STATE.exists():
        state = json.loads(STATE.read_text(encoding="utf-8"))
        holdout_ids = {
            item["id"] for item in load_items("holdout") if item in items
        }
        for case_id in holdout_ids:
            for setup in ("retrieval", "no_retrieval"):
                state["answers"].pop(f"{case_id}:{setup}", None)
                state["verdicts"].pop(f"{case_id}:{setup}:correctness", None)
                state["verdicts"].pop(f"{case_id}:{setup}:faithfulness", None)
        write_json(STATE, state)
    print(
        f"split={args.split} questions={len(items)} "
        f"answer_setups={2 * len(items)} max_correctness_judges={2 * len(items)} "
        f"max_retrieval_faithfulness_judges={len(items)}"
    )
    await evaluate(items, args.send)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--send", action="store_true", help="send model and judge requests")
    parser.add_argument("--split", choices=("all", "dev", "holdout"), default="all")
    parser.add_argument("--limit", type=int, help="first N questions in the chosen split")
    parser.add_argument(
        "--refresh-holdout",
        action="store_true",
        help="rerun held-out questions rather than using cached answers and judgements",
    )
    asyncio.run(main(parser.parse_args()))
