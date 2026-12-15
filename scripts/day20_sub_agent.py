"""Day 20: 10 long documents all at once, or read by sub-agents that return a note each.

    uv run python scripts/day20_sub_agent.py            shows the documents and the calls
    uv run python scripts/day20_sub_agent.py --send     REAL model and REAL judge

For each question the 10 documents are the ones its answer comes from, filled up with the
longest other documents of at most 30,000 characters. A question whose own documents are
longer is not used: 10 of the very longest are about 1.5 million characters, more than my
limit of 250,000 tokens a minute. Development questions only, never the holdout.
"""

import argparse
import asyncio
import json
import time
from typing import Any

from day20_common import (
    JUDGE_MODEL,
    PAUSE_SECONDS,
    RESULTS,
    TENANT,
    questions,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_service.core.config import get_settings
from ai_service.db.models import Document
from ai_service.evals.judge import judge_correctness
from ai_service.evals.report import GoldenItem
from ai_service.services.llm import SettingsLLMRegistry
from ai_service.services.llm_accounting import DbCallRecorder
from ai_service.services.llm_cost import compute_cost
from ai_service.services.sub_agent import (
    Report,
    SourceDocument,
    answer_all_at_once,
    answer_with_sub_agents,
)

DOCUMENTS = 10
MAX_CHARS = 30_000  # one document
OUT = RESULTS / "day20_sub_agent.json"
WAYS = {"all_at_once": answer_all_at_once, "sub_agents": answer_with_sub_agents}


def usable(items: list[GoldenItem], corpus: dict[str, SourceDocument]) -> list[GoldenItem]:
    """The questions whose own documents are short enough to be used whole."""
    return [i for i in items if all(s.document in corpus for s in i.sources)]


def choose(item: GoldenItem, corpus: dict[str, SourceDocument]) -> list[SourceDocument]:
    """The documents the answer is in, then the longest others, in a fixed order."""
    needed = [s.document for s in item.sources]
    longest = sorted(corpus, key=lambda name: (-len(corpus[name].text), name))
    names = list(dict.fromkeys(needed + longest))[:DOCUMENTS]
    return [corpus[name] for name in sorted(names)]  # where the answer is must not stand out


async def load_corpus(sessions: async_sessionmaker[AsyncSession]) -> dict[str, SourceDocument]:
    async with sessions() as session:
        rows = await session.scalars(select(Document).where(Document.tenant_id == TENANT))
        return {
            d.source: SourceDocument(d.title, d.content)
            for d in rows
            if len(d.content) <= MAX_CHARS
        }


async def run(send: bool, number: int) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, hide_parameters=True)
    sessions: async_sessionmaker[AsyncSession] = async_sessionmaker(engine, expire_on_commit=False)
    try:
        corpus = await load_corpus(sessions)
        items = usable(questions(), corpus)[:number]
        for item in items:
            chosen = choose(item, corpus)
            size = sum(len(d.text) for d in chosen)
            print(f"{item.id}: {len(chosen)} documents, {size:,} characters")
        calls = len(items) * (1 + DOCUMENTS + 1)
        print(f"about {calls} answer calls and {2 * len(items)} judge calls")
        if not send:
            print("nothing was sent (add --send)")
            return

        llm = SettingsLLMRegistry(settings, DbCallRecorder(sessions))
        judge_settings = settings.model_copy(
            update={"LLM_LARGE_MODEL": JUDGE_MODEL, "LLM_LARGE_REQUESTS_PER_MINUTE": 0}
        )
        judge_llm = SettingsLLMRegistry(judge_settings)
        rows: dict[str, Any] = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {}
        try:
            for item in items:
                chosen = choose(item, corpus)
                for way, answer in WAYS.items():
                    key = f"{item.id}:{way}"
                    if key in rows:
                        continue
                    started = time.perf_counter()
                    report: Report = await answer(llm.get("hosted"), item.question, chosen)
                    ms = round((time.perf_counter() - started) * 1000)
                    judgement = await judge_correctness(
                        judge_llm.get("hosted_large"),
                        question=item.question,
                        expected_answer=item.expected_answer or "",
                        key_points=item.key_points,
                        answer=report.answer,
                    )
                    price = settings.LLM_PRICES.get(llm.get("hosted").model)
                    cost = compute_cost(report.usage, price)
                    rows[key] = {
                        "verdict": judgement.verdict,
                        "main_input_tokens": report.main_input_tokens,
                        "total_input_tokens": report.usage.prompt_tokens,
                        "output_tokens": report.usage.output_tokens,
                        "model_calls": report.model_calls,
                        "failed": list(report.failed),
                        "cost_usd": str(cost) if cost is not None else None,
                        "ms": ms,
                        "answer": report.answer,
                    }
                    OUT.parent.mkdir(exist_ok=True)
                    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
                    print(
                        f"  {key:18} {judgement.verdict:5} main {report.main_input_tokens:>6}  "
                        f"total {report.usage.prompt_tokens:>6}  cost {cost}  {ms / 1000:.1f}s",
                        flush=True,
                    )
                    await asyncio.sleep(PAUSE_SECONDS * 6)  # up to 11 calls just went out
        finally:
            await llm.aclose()
            await judge_llm.aclose()
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare one big request with sub-agents.")
    parser.add_argument("--send", action="store_true", help="really call the model and the judge")
    parser.add_argument("--questions", type=int, default=3, help="how many questions")
    arguments = parser.parse_args()
    asyncio.run(run(arguments.send, arguments.questions))


if __name__ == "__main__":
    main()