"""Day 14, task 6: the smoke eval, run locally by scripts/run_smoke_eval.ps1.

No key, no outside service, no model.

    uv run python scripts/ci_smoke_eval.py                  compare with the saved baseline
    uv run python scripts/ci_smoke_eval.py --write-baseline measure and save the baseline

It loads the small fixture corpus (evals/fixture/) into an EMPTY PostgreSQL database whose
name ends in `_smoke`, runs 15 questions through the real `find_chunks` in vector and in
hybrid mode with question vectors saved earlier, scores them with the same code as the real
comparison, and checks the wiring of the answer step with a fake model.

It fails (exit code 1) when a mean score is more than one question (1/15) below the baseline,
or when a wiring check fails.

What it can show: broken search, fusion, filtering or scoring code. What it cannot show: that
a real model's answers got worse (the model here is fake), or quality on the full corpus.
"""

import argparse
import asyncio
import base64
import hashlib
import json
import sys
import uuid
from array import array
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import get_settings
from ai_service.db.models import Chunk as ChunkRow
from ai_service.db.models import Document, Tenant
from ai_service.evals.metrics import Chunk
from ai_service.evals.report import check_corpus, load_golden, score_question, summarise
from ai_service.services.ask_citations import check_citations
from ai_service.services.ask_context import build_context, user_message
from ai_service.services.ask_service import NO_ANSWER, ask_messages, no_answer_events
from ai_service.services.retrieval import find_chunks
from ai_service.services.vector_store import PgVectorStore

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evals" / "fixture"
BASELINE = FIXTURE / "baseline.json"
LIMIT = 10
SHOWN = ("hit@5", "recall@5", "rr@5", "ndcg@5", "recall@10")
MODES = {"vector": False, "hybrid": True}


def unpack(value: str) -> list[float]:
    found = array("f")
    found.frombytes(base64.b64decode(value))
    return list(found)


def read_lines(name: str) -> list[dict[str, Any]]:
    text = (FIXTURE / name).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


async def load_fixture(session: AsyncSession, model: str) -> uuid.UUID:
    """Fill an empty database. Anything else is refused: this must never touch real data."""
    if await session.scalar(select(func.count()).select_from(Tenant)):
        sys.exit("STOP: the database is not empty. The smoke eval needs a database of its own.")
    tenant = Tenant(id=uuid.uuid5(uuid.NAMESPACE_URL, "smoke-eval"), name="smoke eval")
    session.add(tenant)
    chunks = read_lines("chunks.jsonl")
    documents: dict[str, Document] = {}
    for row in read_lines("documents.jsonl"):
        text = "\n\n".join(c["text"] for c in chunks if c["document"] == row["source"])
        # a stable id from the source, so that two runs load the same data
        documents[row["source"]] = Document(
            id=uuid.uuid5(tenant.id, row["source"]),
            tenant_id=tenant.id,
            title=row["title"],
            source=row["source"],
            content=text,
            content_hash=hashlib.sha256(text.encode()).hexdigest(),
        )
    session.add_all(documents.values())
    await session.flush()
    ids = {source: document.id for source, document in documents.items()}
    for c in chunks:
        session.add(
            ChunkRow(
                id=uuid.uuid5(tenant.id, f"{c['document']}|{c['chunk_index']}"),
                tenant_id=tenant.id,
                document_id=ids[c["document"]],
                chunk_index=c["chunk_index"],
                heading=c["heading"],
                text=c["text"],
                text_hash=hashlib.sha256(c["text"].encode()).hexdigest(),
                embedding=unpack(c["vector"]),
                embedding_model=model,
                metadata_json=c["metadata"],
            )
        )
    await session.commit()
    return tenant.id


async def main(write_baseline: bool) -> int:
    settings = get_settings()
    name = make_url(str(settings.DATABASE_URL)).database or ""
    if not name.endswith("_smoke"):
        sys.exit(f"STOP: the database is called {name!r}; its name must end in '_smoke'.")
    engine = create_async_engine(str(settings.DATABASE_URL), hide_parameters=True)
    questions = json.loads((FIXTURE / "questions.json").read_text(encoding="utf-8"))
    golden = {item.id: item for item in load_golden(ROOT / "evals" / "golden.jsonl")}
    items = [golden[q["id"]] for q in questions["questions"]]
    vectors = {q["id"]: unpack(q["vector"]) for q in questions["questions"]}
    corpus = [Chunk(c["document"], c["text"]) for c in read_lines("chunks.jsonl")]
    check_corpus(items, corpus)
    problems: list[str] = []
    means: dict[str, dict[str, float]] = {}
    async with AsyncSession(engine, expire_on_commit=False) as session:
        tenant = await load_fixture(session, questions["embedding_model"])
        for mode, hybrid in MODES.items():
            scores = []
            for item in items:
                found = await find_chunks(
                    session,
                    PgVectorStore(session),
                    None,
                    settings,
                    tenant_id=tenant,
                    question=item.question,
                    query_vector=vectors[item.id],
                    limit=LIMIT,
                    hybrid=hybrid,
                )
                documents = {
                    d.id: d.source
                    for d in await session.scalars(
                        select(Document).where(Document.tenant_id == tenant)
                    )
                }
                retrieved = [Chunk(documents[r.document_id], r.text) for r in found]
                scores.append(score_question(item, retrieved, corpus, limit=LIMIT))
                # the answer step with a fake model: sources, numbering and citation check
                top = found[:5]
                context = build_context(top)
                message = ask_messages(item.question, [], context)[-1].content
                if message != user_message(item.question, context) or len(context.citations) != len(
                    top
                ):
                    problems.append(f"{mode}, {item.id}: the sources were not put in the prompt")
                if any(f'<source id="{n}"' not in message for n in range(1, len(top) + 1)):
                    problems.append(f"{mode}, {item.id}: a source is missing from the prompt")
                check = check_citations(f"It is so [1] and [{len(top) + 1}].", context.citations)
                if [c.number for c in check.cited] != [1] or check.invalid != [len(top) + 1]:
                    problems.append(f"{mode}, {item.id}: the citation check is wrong")
            means[mode] = {m: summarise(scores)["all"].means[m] for m in SHOWN}
    events = [event async for event in no_answer_events()]
    if getattr(events[0], "text", None) != NO_ANSWER:
        problems.append("the answer for a search with no result is not the refusal sentence")
    await engine.dispose()

    print(f"fixture questions: {len(items)}")
    print("mode      " + " ".join(f"{m:>10}" for m in SHOWN))
    for mode, row in means.items():
        print(f"{mode:<9} " + " ".join(f"{row[m]:>10.3f}" for m in SHOWN))
    if write_baseline:
        BASELINE.write_text(
            json.dumps({"questions": len(items), "means": means}, indent=1) + "\n", encoding="utf-8"
        )
        print(f"baseline written to {BASELINE.relative_to(ROOT)}")
    else:
        base = json.loads(BASELINE.read_text(encoding="utf-8"))
        allowed = 1 / base["questions"]  # one question
        for mode, row in means.items():
            for metric, value in row.items():
                floor = base["means"][mode][metric] - allowed
                if value < floor - 1e-9:
                    problems.append(
                        f"{mode} {metric} is {value:.3f}, below {floor:.3f} "
                        f"(baseline {base['means'][mode][metric]:.3f} minus one question)"
                    )
    for problem in problems:
        print("FAIL:", problem)
    print("smoke eval:", "FAILED" if problems else "passed")
    return 1 if problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-baseline", action="store_true")
    sys.exit(asyncio.run(main(parser.parse_args().write_baseline)))
