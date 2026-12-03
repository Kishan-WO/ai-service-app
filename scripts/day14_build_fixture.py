"""Day 14, task 6: build the small fixture corpus of the smoke eval (evals/fixture/).

    uv run python scripts/day14_build_fixture.py

Run once on my PC. It copies chunks and their vectors from `Day 11 Corpus` (the database is
only read) and question vectors that were saved on earlier days. Nothing is sent. Only
FastAPI and Pydantic documentation is copied (both MIT). The licence texts are taken from the
installed `fastapi` and `pydantic` packages.
"""

import asyncio
import base64
import hashlib
import json
import random
import uuid
from array import array
from collections.abc import Sequence
from importlib.metadata import distribution
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import get_settings
from ai_service.db.models import Chunk as ChunkRow
from ai_service.db.models import Document
from ai_service.evals.metrics import Chunk
from ai_service.evals.report import GoldenItem, check_corpus, load_golden

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evals" / "fixture"
TENANT = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")  # Day 11 Corpus
PREFIXES = ("fastapi-docs/", "pydantic-docs/")
SEED, QUESTIONS, OTHER_DOCUMENTS = 14, 15, 6
COMMITS = {
    "fastapi-docs/": (
        "fastapi/fastapi",
        "05e6df7e906c3decba377c37548019973f40bf15",
        "docs/en/docs/",
    ),
    "pydantic-docs/": ("pydantic/pydantic", "17873f3b65e085aa721a634857ca9fd042e83af4", "docs/"),
}


def pack(vector: Sequence[float]) -> str:
    return base64.b64encode(array("f", vector).tobytes()).decode()


def saved_question_vectors(model: str) -> dict[str, str]:
    """question text -> vector, from what earlier days saved."""
    found: dict[str, str] = {}
    for name in ("day10_query_vectors.json", "day13_exact_query_vectors.json"):
        data = json.loads((ROOT / "scripts" / "results" / name).read_text("utf-8"))
        assert data["model"] == model, name
        found |= {question: pack(vector) for question, vector in data["vectors"].items()}
    cache = ROOT / ".eval-cache" / "day12" / "query_vectors.jsonl"
    by_hash = {
        row["key"]: row["vector"]
        for row in map(json.loads, cache.read_text("utf-8").splitlines())
        if row["model"] == model
    }
    for item in load_golden(ROOT / "evals" / "golden.jsonl"):
        key = hashlib.sha256(item.question.encode()).hexdigest()
        if key in by_hash:
            found.setdefault(item.question, by_hash[key])
    return found


def choose(pool: list[GoldenItem]) -> list[GoldenItem]:
    """All exact-ID and table questions of the pool, the rest at random with a fixed seed."""
    always = [i for i in pool if i.category in ("exact_id", "table")]
    rest = sorted((i for i in pool if i not in always), key=lambda i: i.id)
    chosen = always + random.Random(SEED).sample(rest, QUESTIONS - len(always))
    order = [i.id for i in pool]
    return sorted(chosen, key=lambda i: order.index(i.id))


def notice() -> str:
    licences = ""
    for package in ("fastapi", "pydantic"):
        files = [f for f in distribution(package).files or [] if f.name == "LICENSE"]
        assert len(files) == 1, package
        text = files[0].locate().read_text(encoding="utf-8").strip()
        licences += f"\n## Licence of {package}\n```\n{text}\n```\n"
    rows = "".join(
        f"| `{prefix}` | [{repo}](https://github.com/{repo}) | `{commit}` | `{path}` | MIT |\n"
        for prefix, (repo, commit, path) in COMMITS.items()
    )
    return (
        "# Third-party text in this folder\n\n"
        "`chunks.jsonl` holds parts of the documentation of two other projects. It is here only "
        "as test data for my search code.\n\n"
        "| Documents | Project | Commit | Folder in that project | Licence |\n"
        "|---|---|---|---|---|\n"
        f"{rows}\n"
        "- FastAPI documentation, (c) Sebastian Ramirez, MIT licence.\n"
        "- Pydantic documentation, (c) Pydantic Services Inc., MIT licence.\n\n"
        "**What I changed:** my pipeline cleaned the Markdown and split it into chunks; only some "
        "documents are included. Code examples that the FastAPI pages pull from files outside "
        "that folder are not in this text.\n\n"
        "The licence texts below were copied from the installed Python packages of the same "
        "projects, not from the exact commits above.\n" + licences
    )


async def main() -> None:
    settings = get_settings()
    vectors = saved_question_vectors(settings.JINA_EMBEDDING_MODEL)
    pool = [
        i
        for i in load_golden(ROOT / "evals" / "golden.jsonl")
        if i.answerable
        and i.split == "dev"
        and not i.history
        and i.question in vectors
        and all(s.document.startswith(PREFIXES) for s in i.sources)
    ]
    chosen = choose(pool)
    needed = sorted({s.document for i in chosen for s in i.sources})
    engine = create_async_engine(
        str(settings.DATABASE_URL),
        hide_parameters=True,
        connect_args={"server_settings": {"default_transaction_read_only": "on"}},
    )
    async with AsyncSession(engine) as session:
        documents = (
            await session.execute(
                select(Document.id, Document.source, Document.title).where(
                    Document.tenant_id == TENANT
                )
            )
        ).all()
        other_pool = sorted(
            source
            for _, source, _ in documents
            if source.startswith(PREFIXES) and source not in needed
        )
        others = sorted(random.Random(SEED).sample(other_pool, OTHER_DOCUMENTS))
        wanted = {d: (source, title) for d, source, title in documents if source in needed + others}
        rows = (
            await session.scalars(select(ChunkRow).where(ChunkRow.document_id.in_(list(wanted))))
        ).all()
    await engine.dispose()
    assert {r.embedding_model for r in rows} == {settings.JINA_EMBEDDING_MODEL}
    chunks: list[dict[str, Any]] = sorted(
        (
            {
                "document": wanted[r.document_id][0],
                "chunk_index": r.chunk_index,
                "heading": r.heading,
                "text": r.text,
                "metadata": r.metadata_json,
                "vector": pack([float(x) for x in r.embedding]),
            }
            for r in rows
        ),
        key=lambda c: (c["document"], c["chunk_index"]),
    )
    check_corpus(chosen, [Chunk(c["document"], c["text"]) for c in chunks])
    OUT.mkdir(parents=True, exist_ok=True)

    def write(name: str, text: str) -> None:
        (OUT / name).write_bytes(text.encode("utf-8"))

    def jsonl(items: list[dict[str, Any]]) -> str:
        lines = (json.dumps(item, ensure_ascii=False) for item in items)
        return "".join(line + chr(10) for line in lines)

    titles = {source: title for source, title in wanted.values()}
    write("documents.jsonl", jsonl({"source": s, "title": titles[s]} for s in sorted(titles)))
    write("chunks.jsonl", jsonl(chunks))
    write(
        "questions.json",
        json.dumps(
            {
                "embedding_model": settings.JINA_EMBEDDING_MODEL,
                "chosen": f"seed {SEED}: every exact_id and table question of the pool, "
                "the others at random",
                "questions": [{"id": i.id, "vector": vectors[i.question]} for i in chosen],
            },
            indent=1,
        )
        + "\n",
    )
    write("NOTICE.md", notice())
    print(f"pool: {len(pool)} questions | chosen: {len(chosen)} {[i.id for i in chosen]}")
    from collections import Counter

    print("categories:", dict(Counter(i.category for i in chosen)))
    print("languages:", dict(Counter(i.language for i in chosen)))
    print(f"documents: {len(needed)} needed + {len(others)} others {others}")
    print(f"chunks: {len(chunks)} | every needed source is in the fixture")


if __name__ == "__main__":
    asyncio.run(main())
