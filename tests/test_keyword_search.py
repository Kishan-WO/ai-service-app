"""Keyword search (Day 13, task 1), without a database: SQLite cannot run this query.

What the SQL finds was checked separately, read only, on PostgreSQL (notes/day-13). Here:
what is sent to the database, what comes back, and that the SQL still fits the index.
"""

import re
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.services import keyword_search as module

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "dc9c9cd03744_full_text_index_on_chunks.py"
)


class FakeSession:
    """Remembers what it was asked and answers with fixed rows."""

    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self.rows = rows
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def execute(self, statement: Any, parameters: dict[str, Any]) -> list[SimpleNamespace]:
        self.calls.append((statement.text, parameters))
        return self.rows


def row(number: int, score: float, metadata: dict[str, Any] | None) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.UUID(int=number),
        document_id=uuid.UUID(int=100 + number),
        chunk_index=number,
        heading=f"heading {number}",
        text=f"text {number}",
        metadata=metadata,
        score=score,
    )


async def search(session: FakeSession, tenant_id: uuid.UUID, question: str, limit: int) -> Any:
    return await module.keyword_search(
        cast(AsyncSession, session), tenant_id=tenant_id, question=question, limit=limit
    )


async def test_the_values_are_sent_apart_from_the_sql() -> None:
    session = FakeSession([])
    tenant = uuid.uuid4()
    question = "x'); drop table chunks; --"

    assert await search(session, tenant, question, 7) == []

    [(sql, parameters)] = session.calls
    assert parameters == {"tenant_id": tenant, "question": question, "limit": 7}
    assert "drop table" not in sql
    assert str(tenant) not in sql


async def test_the_sql_filters_by_tenant_and_limits() -> None:
    session = FakeSession([])
    await search(session, uuid.uuid4(), "model", 5)
    sql = " ".join(session.calls[0][0].split())

    assert "where c.tenant_id = :tenant_id and " in sql
    assert " or c.tenant_id" not in sql
    assert sql.endswith("limit :limit")


async def test_rows_become_results_in_the_order_the_database_gave() -> None:
    session = FakeSession([row(2, 0.9, {"title": "T", "page_start": 3}), row(1, 0.1, None)])

    first, second = await search(session, uuid.uuid4(), "model", 5)

    assert (first.id, first.document_id) == (uuid.UUID(int=2), uuid.UUID(int=102))
    assert (first.chunk_index, first.heading, first.text) == (2, "heading 2", "text 2")
    assert first.score == 0.9
    assert first.metadata == {"title": "T", "page_start": 3}
    assert second.id == uuid.UUID(int=1)
    assert second.metadata == {}  # a row without metadata


def test_the_search_uses_the_same_expression_as_the_index() -> None:
    """PostgreSQL uses an expression index only for the same expression. If the migration
    and the search drift apart, nothing fails: the search just stops using the index."""
    found = re.findall(r'sa\.text\("(to_tsvector\(.*\))"\)', MIGRATION.read_text("utf-8"))

    assert found == [module._CHUNK_VECTOR.replace("c.text", "text")]
    # both places in the query: the filter and the ranking
    assert module._SQL.text.count(module._CHUNK_VECTOR) == 2
