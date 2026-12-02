"""Day 14, task 4, the answer half: answers and judge verdicts for the four setups.

    uv run python scripts/day14_generation_eval.py            shows what it would send
    uv run python scripts/day14_generation_eval.py --send     REAL model and REAL judge
    add --holdout for the held-out questions (the retrieval file day14_retrieval_holdout.json)

Input: scripts/results/day14_retrieval_dev.json (the first 5 results of each setup, as the app
uses 5) and the golden dataset. It rebuilds the numbered sources from the database (read only)
exactly as /ask does, asks the answer model once for each different prompt (setups that retrieve
the same 5 chunks share one call), then judges each different answer: an exact refusal is
checked by code, any other answer by the correctness and the faithfulness judge.

Every answer and verdict is saved as it arrives, so a second run sends only what is missing.
Only development questions are used. Questions without an answer are not here: their search
was not run (they have no retrieval score).
"""

import argparse
import asyncio
import hashlib
import json
import math
import statistics
import sys
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from day14_calibrate_judge import saved_verdict
from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import get_settings
from ai_service.db.models import Chunk as ChunkRow
from ai_service.db.models import Document
from ai_service.evals.judge import is_refusal, judge_correctness, judge_faithfulness
from ai_service.evals.report import GoldenItem, QuestionScore, compare, load_golden, p95
from ai_service.schemas.search import SearchResultItem
from ai_service.services.ask_context import build_context
from ai_service.services.ask_service import ask_messages, ask_prompt
from ai_service.services.llm import CallContext, SettingsLLMRegistry
from ai_service.services.llm_cost import compute_cost
from ai_service.services.llm_types import ChatMessage, LLMRequest, Usage

ROOT = Path(__file__).resolve().parents[1]
SPLIT = "holdout" if "--holdout" in sys.argv else "dev"
RETRIEVAL = ROOT / "scripts" / "results" / f"day14_retrieval_{SPLIT}.json"
OUT = ROOT / "scripts" / "results" / f"day14_generation_{SPLIT}.json"
ANSWERS = (
    ROOT
    / ".eval-cache"
    / "day14"
    / "task4"
    / ("answers.json" if SPLIT == "dev" else f"answers_{SPLIT}.json")  # noqa: E501
)
TENANT = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")  # Day 11 Corpus
SOURCES_SENT = 5  # what /ask sends by default
JUDGE_MODEL = "gemini-3.5-flash-lite"
SECONDS_BETWEEN = {"answer": 5.0, "judge": 6.0}  # free limits: 15 and 10 a minute


def digest(*parts: str) -> str:
    return hashlib.sha256(chr(0).join(parts).encode()).hexdigest()


async def read_sources(
    places: set[tuple[str, int]],
) -> dict[tuple[str, int], SearchResultItem]:
    """The chunks, as search returns them. The database is only read."""
    settings = get_settings()
    engine = create_async_engine(
        str(settings.DATABASE_URL),
        hide_parameters=True,
        connect_args={"server_settings": {"default_transaction_read_only": "on"}},
    )
    found: dict[tuple[str, int], SearchResultItem] = {}
    async with AsyncSession(engine) as session:
        rows = await session.execute(
            select(ChunkRow, Document.source)
            .join(Document, Document.id == ChunkRow.document_id)
            .where(
                ChunkRow.tenant_id == TENANT,
                tuple_(Document.source, ChunkRow.chunk_index).in_(list(places)),
            )
        )
        for chunk, source in rows.all():
            found[(source, chunk.chunk_index)] = SearchResultItem(
                id=chunk.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                heading=chunk.heading,
                text=chunk.text,
                score=0.0,
                metadata=chunk.metadata_json or {},
            )
    await engine.dispose()
    missing = places - found.keys()
    if missing:
        sys.exit(f"STOP: {len(missing)} chunks of the saved search are not in the database")
    return found


def plan(
    retrieval: dict[str, Any], items: dict[str, GoldenItem], chunks: dict[tuple[str, int], Any]
) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    """prompt key -> messages and sources; and for each setup, the prompt key of each question."""
    prompts: dict[str, dict[str, Any]] = {}
    by_setup: dict[str, dict[str, str]] = {}
    for setup, rows in retrieval["questions"].items():
        by_setup[setup] = {}
        for row in rows:
            item = items[row["id"]]
            top = [chunks[(d, i)] for d, i in row["retrieved"][:SOURCES_SENT]]
            context = build_context(top)
            history = [ChatMessage(m.role, m.content) for m in item.history]
            messages = ask_messages(item.question, history, context)
            key = digest(*(f"{m.role}:{m.content}" for m in messages))
            prompts.setdefault(
                key, {"messages": messages, "sources": [c.text for c in top], "id": item.id}
            )
            by_setup[setup][row["id"]] = key
    return prompts, by_setup


async def main(send: bool) -> None:
    retrieval = json.loads(RETRIEVAL.read_text("utf-8"))
    assert not retrieval["rehearsal"], "the retrieval file is a rehearsal"
    items = {i.id: i for i in load_golden(ROOT / "evals" / "golden.jsonl")}
    assert all(
        items[r["id"]].split == SPLIT for rows in retrieval["questions"].values() for r in rows
    )
    places = {
        (d, i)
        for rows in retrieval["questions"].values()
        for r in rows
        for d, i in r["retrieved"][:SOURCES_SENT]
    }
    chunks = await read_sources(places)
    prompts, by_setup = plan(retrieval, items, chunks)
    answers: dict[str, Any] = json.loads(ANSWERS.read_text("utf-8")) if ANSWERS.exists() else {}
    saved = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"verdicts": {}}
    verdicts: dict[str, Any] = saved["verdicts"]
    asked = sum(len(v) for v in by_setup.values())
    to_answer = [k for k in prompts if k not in answers]
    print(
        f"setups: {len(by_setup)} | questions: {asked // len(by_setup)} each | answers needed: {asked}"  # noqa: E501
    )
    print(
        f"different prompts (the others share a call): {len(prompts)} | already answered: {len(prompts) - len(to_answer)}"  # noqa: E501
    )
    print(
        f"answer calls to send: {len(to_answer)} to the answer model; judge calls: at most {2 * len(prompts)} (an exact refusal needs none)"  # noqa: E501
    )
    if not send:
        print("nothing sent (add --send)")
        return

    base = get_settings().model_copy(
        update={"LLM_FALLBACK_BACKEND": None, "LLM_REQUESTS_PER_MINUTE": 0}
    )
    answerer = SettingsLLMRegistry(base).get("hosted")
    prompt = ask_prompt()
    last = 0.0
    for key in to_answer:
        await asyncio.sleep(max(0.0, last + SECONDS_BETWEEN["answer"] - time.time()))
        last = time.time()
        started = time.perf_counter()
        response = await answerer.generate(
            LLMRequest(
                prompts[key]["messages"],
                cache_system=True,
                context=CallContext(
                    feature="ask_eval", prompt_name=prompt.name, prompt_version=prompt.version
                ),
            )
        )
        answers[key] = {
            "text": response.text,
            "stop_reason": response.stop_reason,
            "model": response.model,
            "usage": asdict(response.usage) if response.usage else None,
            "ms": round((time.perf_counter() - started) * 1000, 1),
        }
        ANSWERS.parent.mkdir(parents=True, exist_ok=True)
        ANSWERS.write_text(json.dumps(answers, ensure_ascii=False), "utf-8")
        print(f"  answer {len(answers)}/{len(prompts)} saved", flush=True)

    judge_settings = base.model_copy(
        update={
            "LLM_LARGE_MODEL": JUDGE_MODEL,
            "LLM_RETRY_ATTEMPTS": 3,
            "LLM_LARGE_REQUESTS_PER_MINUTE": 0,
        }
    )
    judge = SettingsLLMRegistry(judge_settings).get("hosted_large")
    last = 0.0
    for key, entry in prompts.items():
        text = answers[key]["text"]
        item = items[entry["id"]]
        if is_refusal(text):
            continue
        for check in ("correct", "faithful"):
            name = f"{key} {check}"
            if name in verdicts:
                continue
            await asyncio.sleep(max(0.0, last + SECONDS_BETWEEN["judge"] - time.time()))
            last = time.time()
            if check == "correct":
                judgement = await judge_correctness(
                    judge,
                    question=item.question,
                    expected_answer=item.expected_answer or "",
                    key_points=item.key_points,
                    answer=text,
                    history=[ChatMessage(m.role, m.content) for m in item.history],
                )
            else:
                judgement = await judge_faithfulness(judge, sources=entry["sources"], answer=text)
            verdicts[name] = saved_verdict(judgement)
            OUT.write_text(
                json.dumps({"verdicts": verdicts}, ensure_ascii=False, indent=1), "utf-8"
            )
            print(f"  judged {len(verdicts)} ({item.id} {check})", flush=True)

    report(retrieval, items, by_setup, prompts, answers, verdicts, base.LLM_PRICES, send)


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def report(
    retrieval: dict[str, Any],
    items: dict[str, GoldenItem],
    by_setup: dict[str, dict[str, str]],
    prompts: dict[str, Any],
    answers: dict[str, Any],
    verdicts: dict[str, Any],
    prices: Any,
    send: bool,
) -> None:
    table: dict[str, Any] = {}
    per_question: dict[str, list[QuestionScore]] = {}
    print(
        "\nsetup          n  recall@5 nDCG@5 | refused  correct  faithful (of judged) errors | usd/query  ms median  ms p95"  # noqa: E501
    )
    for setup, keys in by_setup.items():
        rows = {r["id"]: r for r in retrieval["questions"][setup]}
        refused = [q for q, k in keys.items() if is_refusal(answers[k]["text"])]
        correct = {
            q: ("fail" if q in refused else verdicts[f"{k} correct"]["verdict"])
            for q, k in keys.items()
        }
        faithful = {
            q: verdicts[f"{k} faithful"]["verdict"] for q, k in keys.items() if q not in refused
        }
        costs, times = [], []
        for q, k in keys.items():
            usage = answers[k]["usage"]
            cost = compute_cost(Usage(**usage), prices.get(answers[k]["model"])) if usage else None
            costs.append(float(cost) if cost is not None else math.nan)
            times.append(rows[q]["ms"] + answers[k]["ms"])
        known = [c for c in costs if not math.isnan(c)]
        means = retrieval["table"][setup]["groups"]["all"]["means"]
        n = len(keys)
        table[setup] = {
            "questions": n,
            "recall@5": means["recall@5"],
            "ndcg@5": means["ndcg@5"],
            "exact_refusals_on_answerable": len(refused),
            "correct_pass": sum(v == "pass" for v in correct.values()),
            "correct_errors": sum(v == "error" for v in correct.values()),
            "faithful_pass": sum(v == "pass" for v in faithful.values()),
            "faithful_judged": len(faithful),
            "faithful_errors": sum(v == "error" for v in faithful.values()),
            "usd_per_query": mean(known) if known else None,
            "cost_known": f"{len(known)}/{n}",
            "median_ms": round(statistics.median(times), 1),
            "p95_ms": round(p95(times), 1),
            "correct_by_question": correct,
            "faithful_by_question": faithful,
        }
        t = table[setup]
        print(
            f"{setup:<13}{n:>3}  {t['recall@5']:>8.3f} {t['ndcg@5']:>6.3f} | {len(refused):>7}  {t['correct_pass']:>3}/{n}   {t['faithful_pass']:>3}/{len(faithful)}            {t['correct_errors'] + t['faithful_errors']:>3}  | "  # noqa: E501
            f"{(t['usd_per_query'] or 0):>9.5f}  {t['median_ms']:>9} {t['p95_ms']:>7}"
        )
        per_question[setup] = [
            QuestionScore(
                q,
                items[q].category,
                items[q].language,
                {
                    "correct": 1.0 if v == "pass" else 0.0,
                    "faithful": 1.0 if faithful.get(q) == "pass" else 0.0,
                },
            )
            for q, v in correct.items()
        ]
    names = list(by_setup)
    changes: dict[str, Any] = {}
    for a, b in zip(names, names[1:], strict=False):
        for metric in ("correct", "faithful"):
            # faithfulness is judged only for answers that are not a refusal: compare the
            # questions that both setups answered
            both = set(table[a][f"{metric}_by_question"]) & set(table[b][f"{metric}_by_question"])
            c = compare(
                [s for s in per_question[a] if s.id in both],
                [s for s in per_question[b] if s.id in both],
                metric,
            )
            changes[f"{a} -> {b} {metric}"] = {
                "compared": len(both),
                "better": c.better,
                "worse": c.worse,
                "same": c.same,
            }
            print(
                f"{a} -> {b} | {metric} ({len(both)} compared): better {len(c.better)} "
                f"{c.better} | worse {len(c.worse)} {c.worse} | same {c.same}"
            )
    unverified = sum(len(v["unverified_quotes"]) for v in verdicts.values())
    statements = sum(sum(s["supported"] for s in v["statements"]) for v in verdicts.values())
    used = [v["usage"] for v in verdicts.values() if v["usage"]]
    print(
        f"\njudge calls: {len(verdicts)} | quotes not found exactly: {unverified} of {statements} | tokens in {sum(u['input_tokens'] + u['cache_read_tokens'] for u in used):,}, out {sum(u['output_tokens'] for u in used):,}"  # noqa: E501
    )
    OUT.write_text(
        json.dumps(
            {"verdicts": verdicts, "table": table, "changes": changes, "judge_model": JUDGE_MODEL},
            ensure_ascii=False,
            indent=1,
        ),
        "utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--holdout", action="store_true", help="the held-out split, once")
    asyncio.run(main(parser.parse_args().send))
