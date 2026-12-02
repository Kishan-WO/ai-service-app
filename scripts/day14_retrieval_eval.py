"""Day 14, task 4: retrieval metrics of four setups over the golden dataset.

    uv run python scripts/day14_retrieval_eval.py                    what it would send
    uv run python scripts/day14_retrieval_eval.py --rehearse OUT     fake services, nothing sent
    uv run python scripts/day14_retrieval_eval.py --send             REAL services, dev questions

Searches go through find_chunks, the function of POST /search and /ask, on `Day 11 Corpus`;
the database connection is read only. Every vector, model reply and re-ranking is saved with
the time it took, so a second run sends nothing. The app keeps going when query rewriting or
the re-ranker fails; here that would give a setup a false name, so the run STOPS.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import random
import statistics
import sys
import time
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import Settings, get_settings
from ai_service.db.models import Chunk as ChunkRow
from ai_service.db.models import Document
from ai_service.evals.metrics import Chunk
from ai_service.evals.report import (
    GoldenItem,
    QuestionScore,
    check_corpus,
    compare,
    load_golden,
    p95,
    score_question,
    summarise,
)
from ai_service.services.ask_rewrite import standalone_question
from ai_service.services.cohere_rerank import CohereReranker
from ai_service.services.llm import CallContext, ChatMessage, SettingsLLMRegistry
from ai_service.services.llm_types import LLMRequest, LLMResponse
from ai_service.services.rerank import Ranked, Reranker
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_plan import plan_search
from ai_service.services.search_service import embed_query
from ai_service.services.vector_store import PgVectorStore

ROOT = Path.cwd()
TENANT = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")  # Day 11 Corpus
LIMIT = 10  # for the metrics at 10; the app answers from the first 5
REWRITE_TIMEOUT = 30.0  # seconds; the app's own limit is QUERY_TRANSFORM_TIMEOUT_SECONDS (5)
# each setup adds to the one before it
SETUPS: dict[str, dict[str, Any]] = {
    "1 baseline": {"hybrid": False, "rerank": False, "rewrite": False},
    "2 +hybrid": {"hybrid": True, "rerank": False, "rewrite": False},
    "3 +reranker": {"hybrid": True, "rerank": True, "rewrite": False},
    "4 +rewrite": {"hybrid": True, "rerank": True, "rewrite": True},
}
SECONDS_BETWEEN = {"llm": 5.0, "rerank": 6.5}  # free limits: 15 and 10 a minute


# the app's own checks of a rewrite: a result of the setup, not a failure. Recorded per question.
GUARDS = (
    "query rewrite was not usable: searching as asked",
    "query rewrite lost a name or code: searching as asked",
    "question rewrite was not usable: using the original",
)


class FellBack(RuntimeError):
    pass


class Warnings(logging.Handler):
    """Collects the warnings by which the app says that it left a stage out."""

    NAMES = ("ai_service.rerank", "ai_service.query", "ai_service.ask")

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.seen: list[str] = []
        for name in self.NAMES:
            logging.getLogger(name).addHandler(self)

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append(record.getMessage())


class Store:
    """Everything a real service returned, with its time. Saved after each new entry."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.data: dict[str, dict[str, Any]] = (
            json.loads(path.read_text("utf-8")) if path.exists() else {}
        )
        self.sent = {"embed": 0, "llm": 0, "rerank": 0}
        self.last = {"llm": 0.0, "rerank": 0.0}
        self.ms: list[float] = []  # the times of what the current question used

    @staticmethod
    def key(kind: str, *parts: str) -> str:
        return f"{kind}:{hashlib.sha256(chr(0).join(parts).encode()).hexdigest()}"

    async def get(self, kind: str, key: str, make: Any) -> Any:
        if key not in self.data:
            started = time.perf_counter()
            value = await make()
            taken = (time.perf_counter() - started) * 1000
            self.sent[kind] += 1
            self.data[key] = {"value": value, "ms": round(taken, 1)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data), encoding="utf-8")
        self.ms.append(self.data[key]["ms"])
        return self.data[key]["value"]

    async def pace(self, kind: str, wait: bool) -> None:
        """Wait OUTSIDE the app's time limits, so that waiting is not seen as a failure."""
        if wait:
            await asyncio.sleep(max(0.0, self.last[kind] + SECONDS_BETWEEN[kind] - time.time()))
            self.last[kind] = time.time()


class SavedModel:
    def __init__(self, inner: Any, store: Store) -> None:
        self.inner, self.store = inner, store
        self.backend, self.model = inner.backend, inner.model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        key = self.store.key(
            "llm", self.model, *(f"{m.role}:{m.content}" for m in request.messages)
        )

        async def make() -> list[str]:
            reply = await self.inner.generate(request)
            return [reply.text, reply.stop_reason]

        text, stop = await self.store.get("llm", key, make)
        return LLMResponse(text, stop, None, self.model, self.backend)


class SavedReranker:
    def __init__(self, inner: Reranker, store: Store, name: str) -> None:
        self.inner, self.store, self.name = inner, store, name
        self.seconds = 0.0  # spent here during the current search

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        started = time.perf_counter()

        async def make() -> list[list[float]]:
            found = await self.inner.rank(question, texts, top_n=top_n)
            return [[r.index, r.score] for r in found]

        key = self.store.key("rerank", self.name, str(top_n), question, *texts)
        saved = await self.store.get("rerank", key, make)
        self.seconds = time.perf_counter() - started
        return [Ranked(int(i), score) for i, score in saved]


class FakeModel:
    backend, model = "rehearsal", "rehearsal"

    async def generate(self, request: LLMRequest) -> LLMResponse:
        content = request.messages[-1].content  # the question, unchanged, as a rewrite
        if content.startswith("<question>"):
            text = content.removeprefix("<question>").removesuffix("</question>").strip()
        else:
            text = content.splitlines()[-1].removeprefix("Follow-up question: ")
        return LLMResponse(text, "stop", None, "rehearsal", "")


class ReversingReranker:
    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        return [Ranked(i, 1.0) for i in reversed(range(len(texts)))][:top_n]


def fake_vector(text: str, size: int) -> list[float]:
    rng = random.Random(hashlib.sha256(text.encode()).hexdigest())
    return [rng.gauss(0, 1) for _ in range(size)]


async def read_corpus(engine: Any) -> tuple[list[Chunk], dict[uuid.UUID, str], int]:
    async with AsyncSession(engine) as session:
        names = dict(
            (
                await session.execute(
                    select(Document.id, Document.source).where(Document.tenant_id == TENANT)
                )
            ).all()
        )
        rows = await session.execute(
            select(ChunkRow.document_id, ChunkRow.text).where(ChunkRow.tenant_id == TENANT)
        )
        corpus = [Chunk(names[document_id], text) for document_id, text in rows.all()]
        size = len(
            await session.scalar(
                select(ChunkRow.embedding).where(ChunkRow.tenant_id == TENANT).limit(1)
            )
        )
    return corpus, names, size


async def run(items: list[GoldenItem], out: Path, rehearse: bool, cache: Path) -> None:
    base = get_settings().model_copy(
        update={
            "VECTOR_STORE": "pgvector",
            "LLM_FALLBACK_BACKEND": None,
            "LLM_REQUESTS_PER_MINUTE": 0,
        }
    )
    engine = create_async_engine(
        str(base.DATABASE_URL),
        hide_parameters=True,
        connect_args={"server_settings": {"default_transaction_read_only": "on"}},
    )
    corpus, names, size = await read_corpus(engine)
    check_corpus(items, corpus)
    store, warnings = Store(cache), Warnings()
    if rehearse:
        SECONDS_BETWEEN.update(llm=0.0, rerank=0.0)
    results: dict[str, list[dict[str, Any]]] = {}
    scores: dict[str, list[QuestionScore]] = {}
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as http:
        model = SavedModel(
            FakeModel() if rehearse else SettingsLLMRegistry(base).get("hosted"), store
        )
        if rehearse:
            ranking: Reranker = ReversingReranker()
        else:
            if base.COHERE_API_KEY is None:
                sys.exit("COHERE_API_KEY is not set")
            ranking = CohereReranker(
                http,
                api_key=base.COHERE_API_KEY,
                model=base.COHERE_RERANK_MODEL,
                url=base.COHERE_RERANK_URL,
            )
        reranker = SavedReranker(ranking, store, "fake" if rehearse else base.COHERE_RERANK_MODEL)

        async def embed(text: str) -> list[float]:
            async def make() -> list[float]:
                if rehearse:
                    return fake_vector(text, size)
                return await embed_query(text, http, base)

            return await store.get(
                "embed", store.key("embed", base.JINA_EMBEDDING_MODEL, text), make
            )

        for name, setup in SETUPS.items():
            settings: Settings = base.model_copy(
                update={
                    "QUERY_REWRITE": setup["rewrite"],
                    "MULTI_QUERY": False,
                    "RERANKER": "none",
                    # the app waits 5 s for a rewrite and then searches as asked (Q8 timed out
                    # twice at 5 s). To measure what rewriting does, wait longer; the time it took
                    # is saved and counted in the latency of setup 4.
                    "QUERY_TRANSFORM_TIMEOUT_SECONDS": REWRITE_TIMEOUT,
                }
            )
            results[name], scores[name] = [], []
            for item in items:
                if not item.answerable:
                    continue
                store.ms, reranker.seconds, warnings.seen = [], 0.0, []
                history = [ChatMessage(m.role, m.content) for m in item.history]
                context = CallContext(feature="eval")
                # each question needs at most one model call: wait here, before the app's clock
                may_call = bool(history) or setup["rewrite"]
                await store.pace("llm", wait=may_call)
                llm_before = store.sent["llm"]
                question = await standalone_question(
                    item.question, history, client=model, context=context
                )
                plan = await plan_search(
                    question,
                    embed=embed,
                    model=lambda: model,
                    context=context,
                    settings=settings,
                    may_rewrite=not history,
                )
                if may_call and store.sent["llm"] == llm_before:
                    store.last["llm"] = 0.0  # a saved reply: the next one need not wait
                await store.pace("rerank", wait=setup["rerank"])
                sent_before = store.sent["rerank"]
                started = time.perf_counter()
                async with AsyncSession(engine, expire_on_commit=False) as session:
                    found = await find_chunks(
                        session,
                        PgVectorStore(session),
                        reranker if setup["rerank"] else None,
                        settings,
                        tenant_id=TENANT,
                        question=plan.question,
                        query_vector=plan.vector,
                        limit=LIMIT,
                        hybrid=setup["hybrid"],
                        other_wordings=plan.other_wordings,
                        rerank_question=question,
                    )
                database_ms = (time.perf_counter() - started - reranker.seconds) * 1000
                if setup["rerank"] and store.sent["rerank"] == sent_before:
                    store.last["rerank"] = 0.0  # nothing was sent: no need to wait next time
                if failed := [w for w in warnings.seen if w not in GUARDS]:
                    raise FellBack(f"{name}, {item.id}: a stage was left out: {failed}")
                total_ms = sum(store.ms) + database_ms  # saved service times + the database now
                retrieved = [Chunk(names[r.document_id], r.text) for r in found]
                score = score_question(item, retrieved, corpus, limit=LIMIT)
                scores[name].append(score)
                results[name].append(
                    {
                        "id": item.id,
                        "category": item.category,
                        "language": item.language,
                        "searched": plan.question,
                        "ms": round(total_ms, 1),
                        "scores": score.values,
                        "rewrite_rejected": list(warnings.seen),
                        "retrieved": [[names[r.document_id], r.chunk_index] for r in found],
                    }
                )
            print(f"{name}: {len(scores[name])} questions", flush=True)
    await engine.dispose()
    report(scores, results, store, out, rehearse)


def report(
    scores: dict[str, list[QuestionScore]],
    results: dict[str, list[dict[str, Any]]],
    store: Store,
    out: Path,
    rehearse: bool,
) -> None:
    shown = ("hit@5", "recall@5", "precision@5", "rr@5", "ndcg@5", "recall@10", "ndcg@10")
    table: dict[str, Any] = {}
    print("\nsetup         n  " + " ".join(f"{m:>11}" for m in shown) + "   median ms  p95 ms")
    for name, found in scores.items():
        groups = summarise(found)
        times = [r["ms"] for r in results[name]]
        table[name] = {
            "groups": {g: {"questions": v.questions, "means": v.means} for g, v in groups.items()},
            "median_ms": round(statistics.median(times), 1),
            "p95_ms": round(p95(times), 1),
        }
        means = groups["all"].means
        print(
            f"{name:<12}{groups['all'].questions:>3}  "
            + " ".join(f"{means[m]:>11.3f}" for m in shown)
            + f"   {table[name]['median_ms']:>9} {table[name]['p95_ms']:>7}"
        )
    names = list(scores)
    changes: dict[str, Any] = {}
    for before, after in zip(names, names[1:], strict=False):
        changes[f"{before} -> {after}"] = {}
        for metric in ("recall@5", "ndcg@5"):
            c = compare(scores[before], scores[after], metric)
            changes[f"{before} -> {after}"][metric] = {
                "better": c.better,
                "worse": c.worse,
                "same": c.same,
            }
            print(
                f"{before} -> {after} | {metric}: better {len(c.better)} {c.better} | "
                f"worse {len(c.worse)} {c.worse} | same {c.same}"
            )
    for name, rows in results.items():
        if rejected := [r["id"] for r in rows if r["rewrite_rejected"]]:
            print(f"{name}: the app rejected the rewrite for {len(rejected)}: {rejected}")
    print(f"\nsent in this run: {store.sent}" + (" (all fake)" if rehearse else ""))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "rehearsal": rehearse,
                "limit": LIMIT,
                "setups": SETUPS,
                "table": table,
                "changes": changes,
                "questions": results,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--send", action="store_true")
    mode.add_argument("--rehearse", metavar="OUT")
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument(
        "--setups", help="comma-separated numbers of the setups to run, for example 1,2"
    )
    args = parser.parse_args()
    if args.setups:
        wanted = set(args.setups.split(","))
        for name in [n for n in SETUPS if n.split()[0] not in wanted]:
            del SETUPS[name]
    items = [i for i in load_golden(ROOT / "evals" / "golden.jsonl") if i.split == args.split]
    answerable = [i for i in items if i.answerable]
    follow_ups = sum(bool(i.history) for i in answerable)
    print(
        f"{args.split} questions: {len(items)} | setups: {list(SETUPS)} | with a retrieval score: {len(answerable)} | "  # noqa: E501
        f"follow-ups among them: {follow_ups}"
    )
    if args.rehearse:
        out = Path(args.rehearse)
        asyncio.run(run(items, out, True, out.with_suffix(".cache.json")))
    elif args.send:
        asyncio.run(
            run(
                items,
                ROOT / "scripts" / "results" / f"day14_retrieval_{args.split}.json",
                False,
                ROOT
                / ".eval-cache"
                / "day14"
                / "task4"
                / ("cache.json" if args.split == "dev" else f"cache_{args.split}.json"),
            )
        )
    else:
        uses_rewrite = any(s["rewrite"] for s in SETUPS.values())
        rewrites = (len(answerable) - follow_ups) if uses_rewrite else 0
        reranks = len(answerable) * sum(bool(s["rerank"]) for s in SETUPS.values())
        print(
            f"at most: {len(answerable) + rewrites} question embeddings | "
            f"{follow_ups + rewrites} calls to the rewriting model | "
            f"{reranks} re-rankings"
        )
        print("nothing sent (add --send)")


if __name__ == "__main__":
    main()
