"""Day 13, task 5: how long does each stage of a search take, and does the re-ranker stay
within its latency budget?

    uv run python scripts/day13_stage_timing.py           the local stages; what --send would send
    uv run python scripts/day13_stage_timing.py --send    also REAL embedding and Cohere requests

The budget was chosen before any timing: the re-ranker may add at most 300 ms at p95. Added
time here: the re-ranker's own request, plus what it costs to fetch RERANK_CANDIDATES chunks
instead of the 5 that are wanted.

The same 25 questions as task 3, on `Day 11 Corpus` in PostgreSQL, read only, with the app's
own search functions. Local stages: saved question vectors, one warm-up round that is not
counted, then 5 rounds. --send: one embedding request and one Cohere request per question;
Cohere gets the question and the text of the chunks found for it. Only times, counts and kinds
of errors are saved, no text. A second run with --send sends only what is missing.
"""

import argparse
import asyncio
import json
import math
import statistics
import sys
import time
import uuid
from collections.abc import Awaitable
from typing import Any

import httpx
from day13_query_transform_eval import VECTOR_CACHE, questions
from eval_search import SCRIPTS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import Settings, get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.cohere_rerank import CohereReranker
from ai_service.services.hybrid_search import combine
from ai_service.services.keyword_search import keyword_search
from ai_service.services.search_service import embed_query
from ai_service.services.vector_store import PgVectorStore

EXACT_VECTORS = SCRIPTS / "results" / "day13_exact_query_vectors.json"
OUTPUT = SCRIPTS / "results" / "day13_stage_timing.json"
DAY11_TENANT_ID = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")
BUDGET_MS = 300
WANTED = 5
ROUNDS = 5
COHERE_GAP = 6.5  # seconds between the starts of two requests: the trial allows 10 a minute
WAIT_LIMIT = 30.0  # far above the app's 3 s, to see how long a request really takes
STOP_AFTER = 3  # failed questions in a row


async def timed[T](work: Awaitable[T]) -> tuple[T, float]:
    started = time.perf_counter()
    result = await work
    return result, (time.perf_counter() - started) * 1000


def p95(values: list[float]) -> float:
    """The nearest-rank p95: 95 of 100 values are at or below it."""
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def summary(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 1),
        "p95_ms": round(p95(values), 1),
        "max_ms": round(max(values), 1),
    }


def show(name: str, values: list[float]) -> None:
    if not values:
        print(f"  {name:<46} no timings")
        return
    s = summary(values)
    print(f"  {name:<46}{s['n']:>4}{s['median_ms']:>10.1f}{s['p95_ms']:>10.1f}{s['max_ms']:>10.1f}")


def heading() -> None:
    print(f"  {'stage (milliseconds)':<46}{'n':>4}{'median':>10}{'p95':>10}{'max':>10}")


def saved_vectors(asked: list[dict[str, Any]]) -> dict[str, list[float]]:
    cache = json.loads(VECTOR_CACHE.read_text("utf-8"))  # entries: {"vector": [...], "ms": n}
    found = {question: entry["vector"] for question, entry in cache.items()}
    found |= json.loads(EXACT_VECTORS.read_text("utf-8"))["vectors"]
    missing = [q["id"] for q in asked if q["query"] not in found]
    if missing:
        sys.exit(f"STOP: no saved vector for {missing}")
    return {q["query"]: found[q["query"]] for q in asked}


async def local_stages(
    session: AsyncSession,
    asked: list[dict[str, Any]],
    vectors: dict[str, list[float]],
    settings: Settings,
) -> tuple[dict[str, list[float]], dict[str, list[SearchResultItem]]]:
    many, wide = settings.RERANK_CANDIDATES, settings.HYBRID_CANDIDATES
    names = (f"vector search, {WANTED}", f"vector search, {many}", f"keyword search, {wide}")
    merge, extra = "merge of the two lists (RRF)", f"extra to fetch {many} instead of {WANTED}"
    times: dict[str, list[float]] = {name: [] for name in (*names, merge, extra)}
    candidates: dict[str, list[SearchResultItem]] = {}
    store = PgVectorStore(session)
    for round_number in range(ROUNDS + 1):  # round 0 warms up and is not counted
        for q in asked:
            await session.execute(text("set transaction read only"))
            vector, question = vectors[q["query"]], q["query"]
            # alternate which size goes first, so that neither always meets a warmer cache
            sizes = (WANTED, many) if round_number % 2 else (many, WANTED)
            found: dict[int, tuple[list[SearchResultItem], float]] = {}
            for size in sizes:
                found[size] = await timed(
                    store.search(tenant_id=DAY11_TENANT_ID, query_vector=vector, limit=size)
                )
            by_meaning = await store.search(
                tenant_id=DAY11_TENANT_ID, query_vector=vector, limit=wide
            )
            by_words, keyword_ms = await timed(
                keyword_search(session, tenant_id=DAY11_TENANT_ID, question=question, limit=wide)
            )
            started = time.perf_counter()
            combine(by_meaning, by_words, limit=many)
            merge_ms = (time.perf_counter() - started) * 1000
            await session.commit()
            candidates[question] = found[many][0]
            if round_number:
                few_ms, many_ms = found[WANTED][1], found[many][1]
                for name, value in zip(
                    (*names, merge, extra),
                    (few_ms, many_ms, keyword_ms, merge_ms, many_ms - few_ms),
                    strict=True,
                ):
                    times[name].append(value)
    return times, candidates


async def outside_stages(
    asked: list[dict[str, Any]],
    candidates: dict[str, list[SearchResultItem]],
    settings: Settings,
    saved: dict[str, dict[str, Any]],
    keep: Any,
) -> None:
    assert settings.COHERE_API_KEY is not None
    in_a_row, last = 0, float("-inf")
    async with httpx.AsyncClient(timeout=httpx.Timeout(WAIT_LIMIT, connect=5.0)) as http:
        reranker = CohereReranker(
            http,
            api_key=settings.COHERE_API_KEY,
            model=settings.COHERE_RERANK_MODEL,
            url=settings.COHERE_RERANK_URL,
        )
        for q in asked:
            if q["id"] in saved:
                continue
            await asyncio.sleep(max(0.0, last + COHERE_GAP - time.monotonic()))
            last = time.monotonic()
            texts = [item.text for item in candidates[q["query"]]]
            row: dict[str, Any] = {"documents": len(texts)}
            for stage in ("embedding", "rerank"):
                started = time.perf_counter()
                try:  # one attempt each: a retry would be a different time
                    async with asyncio.timeout(WAIT_LIMIT):
                        if stage == "embedding":
                            await embed_query(q["query"], http, settings)
                        else:
                            await reranker.rank(q["query"], texts, top_n=WANTED)
                except Exception as exc:  # only the kind: its text could hold a document
                    row[f"{stage}_error"] = type(exc).__name__
                row[f"{stage}_ms"] = round((time.perf_counter() - started) * 1000, 1)
            saved[q["id"]] = row
            keep()
            failed = [k for k in row if k.endswith("_error")]
            print(f"  {q['id']:<4} {row}", flush=True)
            in_a_row = in_a_row + 1 if failed else 0
            if in_a_row == STOP_AFTER:
                print(f"STOP: {STOP_AFTER} questions in a row had a failed request")
                return


async def run(send: bool) -> None:
    settings = get_settings()
    asked = questions()
    vectors = saved_vectors(asked)
    engine = create_async_engine(str(settings.DATABASE_URL), hide_parameters=True)
    async with AsyncSession(engine) as session:
        times, candidates = await local_stages(session, asked, vectors, settings)
    await engine.dispose()

    print(f"\n{len(asked)} questions, {ROUNDS} counted rounds. Local stages:")
    heading()
    for name, values in times.items():
        show(name, values)

    old = json.loads(OUTPUT.read_text("utf-8")) if OUTPUT.exists() else {}
    saved: dict[str, dict[str, Any]] = old.get("outside", {})
    report: dict[str, Any] = {
        "budget_ms": BUDGET_MS,
        "wanted": WANTED,
        "rerank_candidates": settings.RERANK_CANDIDATES,
        "local": {name: summary(values) for name, values in times.items()},
        "outside": saved,
    }

    def keep() -> None:
        OUTPUT.write_text(json.dumps(report, indent=1), encoding="utf-8")

    keep()
    missing = [q for q in asked if q["id"] not in saved]
    documents = [item.text for q in missing for item in candidates[q["query"]]]
    print(
        f"\nto send with --send: {len(missing)} embedding requests (the questions) and "
        f"{len(missing)} Cohere requests to {settings.COHERE_RERANK_MODEL}, with "
        f"{len(documents)} chunk texts ({len(set(documents))} different ones, "
        f"{sum(map(len, documents)):,} characters in all)"
    )
    if send and missing:
        if settings.COHERE_API_KEY is None or settings.JINA_API_KEY is None:
            sys.exit("STOP: a key is missing")
        await outside_stages(asked, candidates, settings, saved, keep)
    if not saved:
        print("nothing sent" if not send else "no timings")
        return

    good = {
        stage: [r[f"{stage}_ms"] for r in saved.values() if f"{stage}_error" not in r]
        for stage in ("embedding", "rerank")
    }
    failed = {stage: sum(f"{stage}_error" in r for r in saved.values()) for stage in good}
    print("\nOutside services (one request per question; successful ones in the table):")
    heading()
    show("question embedding", good["embedding"])
    show("Cohere re-rank", good["rerank"])
    print(f"  failed: embedding {failed['embedding']}, re-rank {failed['rerank']}")
    if good["rerank"]:
        extra = times[f"extra to fetch {settings.RERANK_CANDIDATES} instead of {WANTED}"]
        # a failed request counts too: the user waited for it
        every = [r["rerank_ms"] for r in saved.values()]
        added = p95(every) + p95(extra)
        within = sum(ms + statistics.median(extra) <= BUDGET_MS for ms in every)
        report["verdict"] = {
            "rerank_all": summary(every),
            "added_p95_ms_upper": round(added, 1),
            "within_budget": added <= BUDGET_MS,
            "requests_within_budget": within,
        }
        print(
            f"\nadded at p95: re-rank {p95(every):.1f} + extra search {p95(extra):.1f} = "
            f"{added:.1f} ms (the sum of two p95s) | budget {BUDGET_MS} ms: "
            f"{'WITHIN' if added <= BUDGET_MS else 'OVER'}"
        )
        print(f"requests within the budget (re-rank + median extra): {within} of {len(every)}")
        keep()
    print(f"saved: scripts/results/{OUTPUT.name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--send", action="store_true", help="send the real requests")
    asyncio.run(run(parser.parse_args().send))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    main()
