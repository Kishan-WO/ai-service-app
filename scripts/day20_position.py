"""Day 20, task 4: lost in the middle. Does the place of the key chunk change the answer?

    uv run python scripts/day20_position.py            shows what it would send
    uv run python scripts/day20_position.py --send     REAL model and REAL judge

40 chunks, the same ones every time. Only the place of the chunk (or chunks) holding the
answer changes: first, middle or last. A question whose answer is not among the 40 is left
out of all three, so the three are compared on the same questions.
"""

import argparse
import asyncio
import uuid

from day20_common import TENANT, Variant, run_experiment
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from ai_service.core.config import get_settings
from ai_service.db.models import Document
from ai_service.evals.metrics import Chunk, covers
from ai_service.evals.report import GoldenItem
from ai_service.schemas.search import SearchResultItem

K = 40
POSITIONS = ("start", "middle", "end")
documents: dict[uuid.UUID, str] = {}  # document id -> the name the golden set uses


def place(
    results: list[SearchResultItem], item: GoldenItem, position: str
) -> list[SearchResultItem] | None:
    """The chunks with the answer moved to one place; None when the answer is not there."""
    key: list[SearchResultItem] = []
    others: list[SearchResultItem] = []
    found: set[int] = set()
    for result in results:
        chunk = Chunk(documents[result.document_id], result.text)
        brings = {n for n, span in enumerate(item.spans) if covers(chunk, span)}
        # a second chunk with the same quote stays with the others
        if brings - found:
            key.append(result)
            found |= brings
        else:
            others.append(result)
    if len(found) < len(item.spans):
        return None
    at = {"start": 0, "middle": len(others) // 2, "end": len(others)}[position]
    return others[:at] + key + others[at:]


def variant(position: str) -> Variant:
    return Variant(position, k=K, arrange=lambda results, item: place(results, item, position))


async def load_documents() -> None:
    engine = create_async_engine(get_settings().DATABASE_URL, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            rows = await connection.execute(
                select(Document.id, Document.source).where(Document.tenant_id == TENANT)
            )
            documents.update({row.id: row.source for row in rows})
    finally:
        await engine.dispose()


async def run(*, send: bool, limit: int | None) -> None:
    if send:
        await load_documents()
    variants = [variant(position) for position in POSITIONS]
    await run_experiment("position", variants, send=send, limit=limit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the place of the key chunk.")
    parser.add_argument("--send", action="store_true", help="really call the model and the judge")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    arguments = parser.parse_args()
    asyncio.run(run(send=arguments.send, limit=arguments.limit))


if __name__ == "__main__":
    main()
