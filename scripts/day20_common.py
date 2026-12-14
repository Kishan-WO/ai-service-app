"""Day 20: the shared runner of the context experiments.

For each golden question and each variant: search, put the prompt together under the budget,
answer with the real model, judge the answer. Every row is saved as it arrives, so a second run
sends only what is missing or failed.

Only development questions that have an answer and no earlier conversation. Never the holdout.
This file is imported by the experiment scripts; it does nothing when run by itself.
"""

import asyncio
import json
import time
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.api.deps import get_reranker
from ai_service.core.config import Settings, get_settings
from ai_service.evals.judge import is_refusal, judge_correctness
from ai_service.evals.report import GoldenItem, load_golden
from ai_service.schemas.search import SearchResultItem
from ai_service.services.ask_context import build_context, user_message
from ai_service.services.ask_service import ask_prompt
from ai_service.services.context_assembly import token_count
from ai_service.services.context_budget import STRATEGIES, Count, Dropped, Item, pack
from ai_service.services.llm import CallContext, LLMError, LLMRequest, SettingsLLMRegistry
from ai_service.services.llm_accounting import DbCallRecorder
from ai_service.services.llm_cost import compute_cost
from ai_service.services.llm_types import ChatMessage
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.retrieval import find_chunks
from ai_service.services.search_service import EmbeddingServiceError, embed_query
from ai_service.services.tools.builtin import registry
from ai_service.services.vector_store import PgVectorStore

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden.jsonl"
RESULTS = ROOT / "scripts" / "results"
TENANT = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")  # Day 11 Corpus, only read
JUDGE_MODEL = "gemini-3.5-flash-lite"
PAUSE_SECONDS = 9.0  # the free limit of the answer model is 15 calls a minute
STOP_AFTER_FAILURES = 3  # in a row: the provider is down or the day's quota is used up
NO_CEILING = 10**9

# pressure for the budget experiments: the same for every variant
MEMORY_FACTS = (
    "User is a MERN developer",
    "User prefers short answers",
    "User is learning AI engineering",
    "User writes Python at work now",
    "User likes examples from Node",
)


@dataclass(frozen=True)
class Variant:
    """One way of putting the context together."""

    name: str
    k: int = 5  # chunks to retrieve
    ceiling: int = NO_CEILING
    strategy: str = "balanced"
    history_turns: int = 0  # earlier question and answer pairs to add
    memory: bool = False
    tools: bool = False
    # reorders the retrieved chunks; None as a result leaves the question out of this variant
    arrange: (
        Callable[[list[SearchResultItem], GoldenItem], list[SearchResultItem] | None] | None
    ) = None


@dataclass(frozen=True)
class Assembled:
    messages: list[ChatMessage]
    tools: tuple[dict[str, Any], ...]
    tokens: int  # my own count of what is sent
    chunks: int
    history_messages: int
    dropped: list[Dropped]


def questions() -> list[GoldenItem]:
    return [i for i in load_golden(GOLDEN) if i.split == "dev" and i.answerable and not i.history]


def pressure_history(items: Sequence[GoldenItem], current: str, turns: int) -> list[ChatMessage]:
    """Earlier turns built from OTHER development questions, the same ones on every run."""
    others = [i for i in items if i.id != current]
    start = next((n for n, i in enumerate(items) if i.id == current), 0)
    history: list[ChatMessage] = []
    for step in range(min(turns, len(others))):
        item = others[(start + step) % len(others)]
        history += [
            ChatMessage("user", item.question),
            ChatMessage("assistant", item.expected_answer or ""),
        ]
    return history


def assemble(
    question: str,
    results: Sequence[SearchResultItem],
    variant: Variant,
    *,
    history: Sequence[ChatMessage],
    count: Count,
) -> Assembled:
    """The request for one question, after the budget has had its say."""
    system = ask_prompt().render()
    schemas = tuple(registry.schemas()) if variant.tools else ()
    facts = MEMORY_FACTS if variant.memory else ()
    newest = len(history) - 1
    items = [Item("system", "system", system), Item("question", "question", question)]
    if schemas:
        items.append(Item("tools", "tools", json.dumps(list(schemas))))
    items += [Item(f"memory:{n}", "memory", f, rank=n) for n, f in enumerate(facts)]
    items += [
        Item(f"chunk:{n}", "chunk", build_context([r]).text, rank=n) for n, r in enumerate(results)
    ]
    items += [
        Item(f"history:{n}", "history", m.content, rank=newest - n) for n, m in enumerate(history)
    ]
    packed = pack(items, ceiling=variant.ceiling, shares=STRATEGIES[variant.strategy], count=count)

    kept = {item.key for item in packed.items}
    chunks = [r for n, r in enumerate(results) if f"chunk:{n}" in kept]
    earlier = [m for n, m in enumerate(history) if f"history:{n}" in kept]
    while earlier and earlier[0].role != "user":
        earlier.pop(0)
    remembered = [f for n, f in enumerate(facts) if f"memory:{n}" in kept]
    if remembered:
        block = get_prompt("memory_context", "v1").render(facts=remembered)
        system = f"{system}\n\n{block}"
    messages = [
        ChatMessage("system", system),
        *earlier,
        ChatMessage("user", user_message(question, build_context(chunks))),
    ]
    return Assembled(messages, schemas, packed.tokens, len(chunks), len(earlier), packed.dropped)


def summary(rows: Sequence[dict[str, Any]]) -> str:
    """One line for the rows of one variant."""
    done = [r for r in rows if r.get("verdict") not in (None, "error")]
    if not done:
        return "nothing judged"

    def mean(key: str) -> float:
        values = [float(r[key]) for r in done if r.get(key) is not None]
        return sum(values) / len(values) if values else 0.0

    dropped = Counter(key.split(":")[0] for r in done for key, _ in r["dropped"])
    left_out = ", ".join(f"{kind} {n}" for kind, n in sorted(dropped.items())) or "nothing"
    return (
        f"correct {sum(r['verdict'] == 'pass' for r in done)}/{len(done)}  "
        f"my tokens {mean('context_tokens'):.0f}  model tokens {mean('tokens_in'):.0f}  "
        f"usd/q {mean('cost_usd'):.5f}  s/q {mean('ms') / 1000:.1f}  dropped: {left_out}"
    )


def missing(
    items: Sequence[GoldenItem], variants: Sequence[Variant], rows: dict[str, Any]
) -> list[tuple[GoldenItem, Variant]]:
    """What still has to be sent: never answered, or failed."""
    todo = []
    for item in items:
        for variant in variants:
            row = rows.get(f"{item.id}:{variant.name}")
            if row is None or row.get("status") == "error" or row.get("verdict") == "error":
                todo.append((item, variant))
    return todo


async def _one(
    item: GoldenItem,
    variant: Variant,
    items: Sequence[GoldenItem],
    *,
    results: list[SearchResultItem],
    client: Any,
    judge_client: Any,
    settings: Settings,
    count: Count,
) -> dict[str, Any]:
    arranged = results if variant.arrange is None else variant.arrange(results, item)
    if arranged is None:
        return {"status": "left_out"}
    history = pressure_history(items, item.id, variant.history_turns)
    built = assemble(item.question, arranged, variant, history=history, count=count)
    started = time.perf_counter()
    response = await client.generate(
        LLMRequest(
            built.messages,
            tools=built.tools,
            allow_tool_calls=False,  # the schemas take room, the answer must be text
            context=CallContext(tenant_id=str(TENANT), feature="context_eval"),
        )
    )
    ms = round((time.perf_counter() - started) * 1000)
    usage = response.usage
    cost = compute_cost(usage, settings.LLM_PRICES.get(response.model))
    row: dict[str, Any] = {
        "answer": response.text,
        "context_tokens": built.tokens,
        "tokens_in": usage.prompt_tokens if usage else None,
        "tokens_out": usage.output_tokens if usage else None,
        "cost_usd": str(cost) if cost is not None else None,
        "ms": ms,
        "chunks": built.chunks,
        "history_messages": built.history_messages,
        "dropped": [[d.key, d.reason] for d in built.dropped],
    }
    if not response.text.strip() or is_refusal(response.text):
        return row | {"verdict": "fail", "reason": "refused or empty"}
    judgement = await judge_correctness(
        judge_client,
        question=item.question,
        expected_answer=item.expected_answer or "",
        key_points=item.key_points,
        answer=response.text,
    )
    return row | {"verdict": judgement.verdict, "reason": judgement.reason}


async def run_experiment(
    name: str, variants: Sequence[Variant], *, send: bool, limit: int | None = None
) -> None:
    """Run what is missing of one experiment and print the table."""
    settings = get_settings()
    assert settings.VECTOR_STORE == "pgvector", "these scripts support pgvector only"
    out = RESULTS / f"day20_{name}.json"
    items = questions()
    chosen = items[:limit] if limit else items
    rows: dict[str, Any] = json.loads(out.read_text("utf-8")) if out.exists() else {}
    todo = missing(chosen, variants, rows)
    print(f"{len(chosen)} questions x {len(variants)} variants, {len(todo)} runs missing")
    print(f"that is up to {len(todo)} answer calls and {len(todo)} judge calls")

    def report() -> None:
        for variant in variants:
            found = [rows.get(f"{i.id}:{variant.name}") for i in chosen]
            print(f"{variant.name:18} {summary([r for r in found if r])}")

    if not send:
        print("nothing was sent (add --send)")
        report()
        return

    engine = create_async_engine(settings.DATABASE_URL, hide_parameters=True)
    sessions: async_sessionmaker[AsyncSession] = async_sessionmaker(engine, expire_on_commit=False)
    llm = SettingsLLMRegistry(settings, DbCallRecorder(sessions))
    judge_settings = settings.model_copy(
        update={"LLM_LARGE_MODEL": JUDGE_MODEL, "LLM_LARGE_REQUESTS_PER_MINUTE": 0}
    )
    judge_llm = SettingsLLMRegistry(judge_settings)
    count = token_count(settings)
    found: dict[tuple[str, int], list[SearchResultItem]] = {}  # one search per question and k
    failures = 0
    try:
        async with httpx.AsyncClient(timeout=30) as http_client:
            reranker = get_reranker(settings, http_client)
            for item, variant in todo:
                key = f"{item.id}:{variant.name}"
                try:
                    if (item.id, variant.k) not in found:
                        vector = await embed_query(item.question, http_client, settings)
                        async with sessions() as session:
                            found[item.id, variant.k] = await find_chunks(
                                session,
                                PgVectorStore(session),
                                reranker,
                                settings,
                                tenant_id=TENANT,
                                question=item.question,
                                query_vector=vector,
                                limit=variant.k,
                                hybrid=settings.SEARCH_MODE == "hybrid",
                            )
                    row = await _one(
                        item,
                        variant,
                        items,
                        results=found[item.id, variant.k],
                        client=llm.get("hosted"),
                        judge_client=judge_llm.get("hosted_large"),
                        settings=settings,
                        count=count,
                    )
                    failures = 0
                except (LLMError, EmbeddingServiceError) as exc:
                    # the model or the search service: the row is sent again on the next run
                    row = {"status": "error", "error": type(exc).__name__}
                    failures += 1
                rows[key] = row
                out.parent.mkdir(exist_ok=True)
                out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
                print(f"  {key}: {row.get('verdict', row.get('status'))}", flush=True)
                if failures >= STOP_AFTER_FAILURES:
                    print("stopping: the provider keeps failing. Run again later to go on.")
                    break
                await asyncio.sleep(PAUSE_SECONDS)
    finally:
        await llm.aclose()
        await judge_llm.aclose()
        await engine.dispose()
    report()