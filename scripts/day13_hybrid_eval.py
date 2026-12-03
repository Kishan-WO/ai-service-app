"""Day 13, task 4: does hybrid search beat vector search on questions with exact names?

    uv run python scripts/day13_hybrid_eval.py            what it would send
    uv run python scripts/day13_hybrid_eval.py --send     REAL embedding service, then compare

The questions and the rule are in scripts/data/day13_exact_queries.json, written before any
search. The searches go through find_chunks, the function of POST /search, with no re-ranker,
on `Day 11 Corpus` in PostgreSQL. The database is only read. The question vectors are saved,
so a second run sends nothing.
"""

import argparse
import asyncio
import json
import sys
import uuid
from collections.abc import Sequence
from typing import Any

import httpx
from eval_search import SCRIPTS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import Settings, get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.keyword_search import keyword_search
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_service import embed_query
from ai_service.services.vector_store import PgVectorStore

QUERIES = SCRIPTS / "data" / "day13_exact_queries.json"
VECTORS = SCRIPTS / "results" / "day13_exact_query_vectors.json"
RESULTS = SCRIPTS / "results" / "day13_hybrid_eval.json"
DAY11_TENANT_ID = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")
LIMIT = 10
MODES = ("vector", "hybrid")


def flat(value: str) -> str:
    return " ".join(value.split())


def is_answer(query: dict[str, Any], source: str, chunk_text: str) -> bool:
    return source == query["source_document"] and any(
        flat(quote) in flat(chunk_text) for quote in query["answer_quotes"]
    )


def first_answer(
    query: dict[str, Any], results: Sequence[SearchResultItem], source_of: dict[uuid.UUID, str]
) -> int | None:
    return next(
        (
            place
            for place, item in enumerate(results, 1)
            if is_answer(query, source_of[item.document_id], item.text)
        ),
        None,
    )


def verdict(vector: int | None, hybrid: int | None) -> str:
    worst = LIMIT + 1
    before, after = vector or worst, hybrid or worst
    return "better" if after < before else "worse" if after > before else "same"


async def question_vectors(
    queries: list[dict[str, Any]], settings: Settings, send: bool
) -> dict[str, list[float]]:
    saved: dict[str, Any] = (
        json.loads(VECTORS.read_text("utf-8"))
        if VECTORS.exists()
        else {"model": settings.JINA_EMBEDDING_MODEL, "vectors": {}}
    )
    if saved["model"] != settings.JINA_EMBEDDING_MODEL:
        sys.exit("STOP: the saved vectors were made by another model")
    missing = [q["query"] for q in queries if q["query"] not in saved["vectors"]]
    print(f"to send: {len(missing)} questions to {settings.JINA_EMBEDDING_MODEL}")
    for question in missing:
        print(f"  {question}")
    if missing and not send:
        sys.exit("nothing sent (add --send)")
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as http:
        for question in missing:  # one request each, saved at once, never retried here
            saved["vectors"][question] = await embed_query(question, http, settings)
            VECTORS.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    print(f"sent: {len(missing)} requests")
    return {q["query"]: saved["vectors"][q["query"]] for q in queries}


async def run(send: bool) -> None:
    settings = get_settings()
    data = json.loads(QUERIES.read_text("utf-8"))
    vectors = await question_vectors(data["queries"], settings, send)
    engine = create_async_engine(str(settings.DATABASE_URL), hide_parameters=True)
    rows = []
    async with AsyncSession(engine) as session:
        await session.execute(text("set transaction read only"))
        source_of: dict[uuid.UUID, str] = dict(
            (
                await session.execute(
                    text("select id, source from documents where tenant_id = :t"),
                    {"t": DAY11_TENANT_ID},
                )
            ).all()
        )
        await session.commit()
        for q in data["queries"]:
            row: dict[str, Any] = {"id": q["id"], "query": q["query"]}
            for mode in MODES:
                await session.execute(text("set transaction read only"))
                found = await find_chunks(
                    session,
                    PgVectorStore(session),
                    None,  # no re-ranker
                    settings,
                    tenant_id=DAY11_TENANT_ID,
                    question=q["query"],
                    query_vector=vectors[q["query"]],
                    limit=LIMIT,
                    hybrid=mode == "hybrid",
                )
                row[mode] = {
                    "first_answer": first_answer(q, found, source_of),
                    "top": [
                        {
                            "source": source_of[item.document_id],
                            "chunk_index": item.chunk_index,
                            "score": item.score,
                            "answer": is_answer(q, source_of[item.document_id], item.text),
                        }
                        for item in found
                    ],
                }
            # to explain a result: where the answer chunk stands in each of the two lists
            # that hybrid combines
            for name in ("vector_list", "keyword_list"):
                await session.execute(text("set transaction read only"))
                if name == "vector_list":
                    listed = await PgVectorStore(session).search(
                        tenant_id=DAY11_TENANT_ID,
                        query_vector=vectors[q["query"]],
                        limit=settings.HYBRID_CANDIDATES,
                    )
                else:
                    listed = await keyword_search(
                        session,
                        tenant_id=DAY11_TENANT_ID,
                        question=q["query"],
                        limit=settings.HYBRID_CANDIDATES,
                    )
                await session.commit()
                row[f"answer_in_{name}"] = first_answer(q, listed, source_of)
            row["hybrid_is"] = verdict(row["vector"]["first_answer"], row["hybrid"]["first_answer"])
            rows.append(row)
    await engine.dispose()
    report(rows, settings)


def report(rows: list[dict[str, Any]], settings: Settings) -> None:
    print(
        f"\nfirst answer chunk in the first {LIMIT} results (- = not there) | and in each of "
        f"the two lists of {settings.HYBRID_CANDIDATES} that hybrid combines"
    )
    print("id   vector  hybrid  hybrid is | vector list  keyword list")
    for r in rows:
        v, h = r["vector"]["first_answer"], r["hybrid"]["first_answer"]
        print(
            f"{r['id']:<5}{v or '-':<8}{h or '-':<8}{r['hybrid_is']:<10}| "
            f"{r['answer_in_vector_list'] or '-'!s:<13}{r['answer_in_keyword_list'] or '-'}"
        )
    in_five = {
        mode: sum((r[mode]["first_answer"] or LIMIT + 1) <= 5 for r in rows) for mode in MODES
    }
    better = sum(r["hybrid_is"] == "better" for r in rows)
    worse = sum(r["hybrid_is"] == "worse" for r in rows)
    wins = better > worse and in_five["hybrid"] >= in_five["vector"]
    print(
        f"\nan answer chunk in the first 5: vector {in_five['vector']} of {len(rows)}, "
        f"hybrid {in_five['hybrid']} of {len(rows)}"
    )
    print(
        f"hybrid is better on {better}, worse on {worse}, the same on {len(rows) - better - worse}"
    )
    print(f"by the rule written before the run, hybrid beats vector: {'YES' if wins else 'NO'}")
    RESULTS.write_text(
        json.dumps(
            {
                "limit": LIMIT,
                "hybrid_candidates": settings.HYBRID_CANDIDATES,
                "answer_in_first_5": in_five,
                "better": better,
                "worse": worse,
                "hybrid_beats_vector": wins,
                "queries": rows,
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"saved: scripts/results/{RESULTS.name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--send", action="store_true", help="send the missing questions")
    asyncio.run(run(parser.parse_args().send))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    main()
