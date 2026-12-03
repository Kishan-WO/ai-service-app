"""Day 13, task 3: do QUERY_REWRITE and MULTI_QUERY find the right text better, and what do
they cost?

    uv run python scripts/day13_query_transform_eval.py            what it would send
    uv run python scripts/day13_query_transform_eval.py --send     REAL model and embeddings

Questions: the 20 labelled questions of Day 9 (right DOCUMENT) and the 5 exact-name
questions of task 4 (ANSWER CHUNK). Flags: off, rewrite, multi, both. Each is searched in
vector and in hybrid mode, with no re-ranker, on `Day 11 Corpus`, read only.

The wordings come from `plan_search` and the results from `find_chunks`, the functions of
POST /search, with the app's time limit for a model call. Only questions are sent, no
document text. The same model request is sent once and its reply is shared by the settings
that need it, so that two different replies cannot look like a difference between flags.
Replies are saved in scripts/results/, vectors in .eval-cache/; a second run sends only
what is missing.

The rule, written before the run: in one search mode, a flag setting HELPS only if, over
the 25 questions, the first right result is higher on more questions than it is lower
compared with the flags off, AND no fewer questions have a right result in the first 5.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import statistics
import sys
import time
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

import httpx
from day13_hybrid_eval import is_answer
from eval_search import SCRIPTS
from keyword_match_eval import labelled
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import Settings, get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services.llm import (
    CallContext,
    LLMClient,
    LLMError,
    LLMRequest,
    LLMResponse,
    SettingsLLMRegistry,
)
from ai_service.services.llm_types import Usage
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_plan import SearchPlan, plan_search
from ai_service.services.search_service import EmbeddingServiceError, embed_query
from ai_service.services.vector_store import PgVectorStore

RESULTS = SCRIPTS / "results"
REPLIES = RESULTS / "day13_transform_replies.json"
OUTPUT = RESULTS / "day13_query_transform.json"
VECTOR_CACHE = SCRIPTS.parent / ".eval-cache" / "day13_transform" / "vectors.json"
DAY11_TENANT_ID = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")
FLAGS = {
    "off": (False, False),
    "rewrite": (True, False),
    "multi": (False, True),
    "both": (True, True),
}
MODES = ("vector", "hybrid")
LIMIT = 10
MODEL_GAP = 5.0  # seconds between the starts of two real model calls, outside their limit
EMBED_GAP = 0.7  # the same for the embedding service (below 90 requests a minute)
STOP_AFTER = 3  # real model errors in a row (not time-outs): stop and keep nothing of them


def load(path: Any, empty: Any) -> Any:
    return json.loads(path.read_text("utf-8")) if path.exists() else empty


def save(path: Any, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def questions() -> list[dict[str, Any]]:
    found = [
        {"id": f"L{q['id']}", "set": "labelled", "query": q["query"], "source": q}
        for q in load(SCRIPTS / "data" / "search_queries.json", None)
    ]
    exact = load(SCRIPTS / "data" / "day13_exact_queries.json", None)["queries"]
    found += [{"id": q["id"], "set": "exact", "query": q["query"], "source": q} for q in exact]
    return found


class Pace:
    def __init__(self, gap: float) -> None:
        self.gap, self.last = gap, float("-inf")

    async def wait(self) -> None:
        await asyncio.sleep(max(0.0, self.last + self.gap - time.monotonic()))


class SharedModel:
    """The real model behind a memory: the same request gets the same reply (or the same
    time-out). Every real call is timed."""

    def __init__(self, real: LLMClient, pace: Pace) -> None:
        self.real, self.pace = real, pace
        self.saved: dict[str, dict[str, Any]] = load(REPLIES, {})
        self.used: list[str] = []  # the keys of the current plan
        self.real_calls = 0
        self.errors_in_a_row = 0
        self.errors: Counter[str] = Counter()

    async def generate(self, request: LLMRequest) -> LLMResponse:
        body = json.dumps([self.real.model, [asdict(m) for m in request.messages]])
        key = hashlib.sha256(body.encode()).hexdigest()
        self.used.append(key)
        if key not in self.saved:
            await self._call(key, request)
        entry = self.saved[key]
        if entry["timed_out"]:
            raise TimeoutError
        return LLMResponse(
            entry["text"], entry["stop_reason"], Usage(**entry["usage"]), entry["model"], "hosted"
        )

    async def _call(self, key: str, request: LLMRequest) -> None:
        self.pace.last = started = time.monotonic()
        self.real_calls += 1
        base = {"feature": request.context.feature, "model": self.real.model}
        try:
            response = await self.real.generate(request)
        except asyncio.CancelledError:  # the app's time limit cut it off
            ms = (time.monotonic() - started) * 1000
            self.saved[key] = base | {"timed_out": True, "ms": round(ms)}
            save(REPLIES, self.saved)
            raise
        except LLMError as exc:  # not saved: another run may try again
            self.errors[exc.kind] += 1
            self.errors_in_a_row += 1
            if self.errors_in_a_row >= STOP_AFTER:
                sys.exit(f"STOP: {STOP_AFTER} model errors in a row: {dict(self.errors)}")
            raise
        self.errors_in_a_row = 0
        usage = response.usage or Usage(0, 0)
        self.saved[key] = base | {
            "timed_out": False,
            "ms": round((time.monotonic() - started) * 1000),
            "text": response.text,
            "stop_reason": response.stop_reason,
            "model": response.model,
            "usage": asdict(usage),
        }
        save(REPLIES, self.saved)


class SharedEmbeddings:
    def __init__(self, http: httpx.AsyncClient, settings: Settings, pace: Pace) -> None:
        self.http, self.settings, self.pace = http, settings, pace
        self.saved: dict[str, dict[str, Any]] = load(VECTOR_CACHE, {})
        for name in ("day10_query_vectors.json", "day13_exact_query_vectors.json"):
            old = load(RESULTS / name, None)
            if old["model"] != settings.JINA_EMBEDDING_MODEL:
                sys.exit(f"STOP: {name} was made by another model")
            for question, vector in old["vectors"].items():
                self.saved.setdefault(question, {"vector": vector, "ms": None})
        self.used: list[str] = []
        self.real_calls = self.failures = 0

    async def __call__(self, value: str) -> list[float]:
        self.used.append(value)
        if value not in self.saved:
            await self.pace.wait()
            self.pace.last = started = time.monotonic()
            self.real_calls += 1
            try:
                vector = await embed_query(value, self.http, self.settings)
            except EmbeddingServiceError:
                self.failures += 1
                raise
            self.saved[value] = {"vector": vector, "ms": round((time.monotonic() - started) * 1000)}
            save(VECTOR_CACHE, self.saved)
        found: list[float] = self.saved[value]["vector"]
        return found


class Notes(logging.Handler):
    """The warnings of the query functions: why an extra was left out."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def first_right(
    question: dict[str, Any], results: Sequence[SearchResultItem], sources: dict[uuid.UUID, str]
) -> int | None:
    for place, item in enumerate(results, 1):
        source = sources[item.document_id]
        if question["set"] == "labelled":
            if source in labelled(question["source"]):
                return place
        elif is_answer(question["source"], source, item.text):
            return place
    return None


def score(rows: list[dict[str, Any]], flag: str, mode: str) -> dict[str, Any]:
    worst = LIMIT + 1
    places = [r[flag][mode]["first_right"] for r in rows]
    base = [r["off"][mode]["first_right"] for r in rows]
    better = sum((p or worst) < (b or worst) for p, b in zip(places, base, strict=True))
    worse = sum((p or worst) > (b or worst) for p, b in zip(places, base, strict=True))
    in_five = sum((p or worst) <= 5 for p in places)
    base_five = sum((b or worst) <= 5 for b in base)
    return {
        "in_first_5": in_five,
        "in_first_10": sum(p is not None for p in places),
        "mrr_at_10": round(sum(1 / p for p in places if p) / len(rows), 3),
        "better": better,
        "worse": worse,
        "helps": flag != "off" and better > worse and in_five >= base_five,
    }


def spread(values: list[float]) -> str:
    return (
        f"median {statistics.median(values):>7,.0f} | max {max(values):>7,.0f}" if values else "-"
    )


async def run() -> None:
    settings = get_settings()
    asked = questions()
    notes = Notes()
    logging.getLogger("ai_service.query").addHandler(notes)
    engine = create_async_engine(str(settings.DATABASE_URL), hide_parameters=True)
    registry = SettingsLLMRegistry(settings)  # no recorder: nothing is written to llm_calls
    model_pace = Pace(MODEL_GAP)
    rows: list[dict[str, Any]] = []
    try:
        async with (
            httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as http,
            AsyncSession(engine) as session,
        ):
            model = SharedModel(registry.get("hosted"), model_pace)
            embed = SharedEmbeddings(http, settings, Pace(EMBED_GAP))
            await session.execute(text("set transaction read only"))
            sources: dict[uuid.UUID, str] = dict(
                (
                    await session.execute(
                        text("select id, source from documents where tenant_id = :t"),
                        {"t": DAY11_TENANT_ID},
                    )
                ).all()
            )
            await session.commit()
            for number, question in enumerate(asked, 1):
                row: dict[str, Any] = {k: question[k] for k in ("id", "set", "query")}
                for flag, (rewrite, multi) in FLAGS.items():
                    model.used, embed.used, notes.messages = [], [], []
                    if flag != "off":
                        await model_pace.wait()
                    plan: SearchPlan = await plan_search(
                        question["query"],
                        embed=embed,
                        model=lambda: model,  # type: ignore[arg-type,return-value]
                        context=CallContext(feature="query_eval"),
                        settings=settings.model_copy(
                            update={"QUERY_REWRITE": rewrite, "MULTI_QUERY": multi}
                        ),
                    )
                    calls = [model.saved[k] for k in model.used if k in model.saved]
                    entry: dict[str, Any] = {
                        "searched": plan.question,
                        "other_wordings": [w.text for w in plan.other_wordings],
                        "model_calls": len(model.used),
                        "model_ms": sum(c["ms"] for c in calls),
                        "embed_ms": sum(
                            embed.saved[t]["ms"] or 0
                            for t in set(embed.used)
                            if t != question["query"] and t in embed.saved
                        ),
                        "tokens_in": sum(
                            c["usage"]["input_tokens"] + c["usage"]["cache_read_tokens"]
                            for c in calls
                            if not c["timed_out"]
                        ),
                        "tokens_out": sum(
                            c["usage"]["output_tokens"] for c in calls if not c["timed_out"]
                        ),
                        "notes": list(notes.messages),
                    }
                    for mode in MODES:
                        await session.execute(text("set transaction read only"))
                        started = time.monotonic()
                        found = await find_chunks(
                            session,
                            PgVectorStore(session),
                            None,  # no re-ranker
                            settings,
                            tenant_id=DAY11_TENANT_ID,
                            question=plan.question,
                            query_vector=plan.vector,
                            limit=LIMIT,
                            hybrid=mode == "hybrid",
                            other_wordings=plan.other_wordings,
                        )
                        entry[mode] = {
                            "first_right": first_right(question, found, sources),
                            "search_ms": round((time.monotonic() - started) * 1000),
                        }
                    row[flag] = entry
                rows.append(row)
                print(f"  {number}/{len(asked)} {question['id']} done", flush=True)
    finally:
        await registry.aclose()
        await engine.dispose()
    report(rows, model, embed)


def report(rows: list[dict[str, Any]], model: Any, embed: Any) -> None:
    summary: dict[str, Any] = {}
    for mode in MODES:
        print(f"\n{mode} search: position of the first right result in the first {LIMIT}")
        print("flags    | first 5  first 10  MRR   | against off: higher lower | helps")
        for flag in FLAGS:
            s = score(rows, flag, mode)
            parts = {
                name: score([r for r in rows if r["set"] == name], flag, mode)
                for name in ("labelled", "exact")
            }
            summary[f"{mode}/{flag}"] = {"all": s, **parts}
            print(
                f"{flag:<8} | {s['in_first_5']:>4}/{len(rows)} {s['in_first_10']:>5}/{len(rows)}"
                f"   {s['mrr_at_10']:.3f} | {s['better']:>18} {s['worse']:>5} | "
                f"{'-' if flag == 'off' else 'YES' if s['helps'] else 'no'}"
                f"    (labelled first 5: {parts['labelled']['in_first_5']}/20, "
                f"exact: {parts['exact']['in_first_5']}/5)"
            )
    print("\ntime and tokens for each question, in milliseconds")
    for flag in FLAGS:
        entries = [r[flag] for r in rows]
        added = [e["model_ms"] + e["embed_ms"] for e in entries]
        print(f"{flag:<8} model + extra embeddings: {spread(added)}")
        for mode in MODES:
            searches = spread([e[mode]["search_ms"] for e in entries])
            print(f"         {mode:<6} search:          {searches}")
        left_out = Counter(note for e in entries for note in e["notes"])
        changed = sum(e["searched"] != r["query"] for e, r in zip(entries, rows, strict=True))
        used = sum(e["model_calls"] for e in entries)
        tokens_in = sum(e["tokens_in"] for e in entries)
        tokens_out = sum(e["tokens_out"] for e in entries)
        wordings = sum(len(e["other_wordings"]) for e in entries)
        print(
            f"         model calls used {used} | tokens {tokens_in:,} in, {tokens_out:,} out"
            f" | text changed {changed} | other wordings {wordings}"
        )
        for note, count in left_out.items():
            print(f"         {count} x {note}")
    timeouts = sum(entry["timed_out"] for entry in model.saved.values())
    print(
        f"\nreal requests in this run: {model.real_calls} model, {embed.real_calls} embedding | "
        f"model calls that ran out of time (all runs): {timeouts} | model errors: "
        f"{dict(model.errors) or 'none'} | embedding failures: {embed.failures}"
    )
    save(OUTPUT, {"limit": LIMIT, "summary": summary, "questions": rows})
    print(f"saved: scripts/results/{OUTPUT.name} and {REPLIES.name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--send", action="store_true", help="send the real requests")
    if not parser.parse_args().send:
        asked = questions()
        print(f"questions: {len(asked)} (only these questions, and rewordings of them, are sent)")
        for q in asked:
            print(f"  {q['id']:<4} {q['query']}")
        settings = get_settings()
        n = len(asked)
        print(
            f"\nchat model {settings.LLM_MODEL}: at most {3 * n} calls ({n} rewrites, {n} + {n} "
            "requests for other wordings), more only if the app's own retry runs"
        )
        print(
            f"embeddings {settings.JINA_EMBEDDING_MODEL}: at most {7 * n} short texts "
            f"({n} rewrites, {3 * n} + {3 * n} wordings); the {n} questions have saved vectors"
        )
        print("re-ranker: none | document text sent: none | database: read only")
        print("nothing sent (add --send)")
        return
    asyncio.run(run())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    main()
