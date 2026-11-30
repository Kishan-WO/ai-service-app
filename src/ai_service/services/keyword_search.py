"""Keyword search over chunks with PostgreSQL full-text search (Day 13, task 1).

PostgreSQL only: SQLite, which the unit tests use, has no full-text search of this kind.
"""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.schemas.search import SearchResultItem

# The chunk side must be written like the index of migration dc9c9cd03744, with the values in
# the SQL itself and not as parameters, or PostgreSQL does not use the index.
_CHUNK_VECTOR = "to_tsvector('english', replace(c.text, '.', ' '))"

# The question side: one phrase for each word between spaces, joined with | (any of them).
# Inside a word a dot is read as a space, so the parts of response_model or
# pydantic.deprecated must stand next to each other. Words such as "how" give nothing.
_SQL = text(
    f"""
    with q as (
        select coalesce(string_agg(part, ' | '), '')::tsquery as query
        from (
            select phraseto_tsquery('english', replace(word, '.', ' '))::text as part
            from unnest(regexp_split_to_array(:question, '[[:space:]]+')) as word
        ) as parts
        where part <> ''
    )
    select c.id, c.document_id, c.chunk_index, c.heading, c.text, c.metadata,
           ts_rank({_CHUNK_VECTOR}, q.query) as score
    from chunks as c cross join q
    where c.tenant_id = :tenant_id and {_CHUNK_VECTOR} @@ q.query
    order by score desc, c.id
    limit :limit
    """
)


async def keyword_search(
    session: AsyncSession, *, tenant_id: uuid.UUID, question: str, limit: int
) -> list[SearchResultItem]:
    """This tenant's chunks that share a word with the question, best first.

    `score` is PostgreSQL's ts_rank. It is NOT a cosine similarity, and the two must not be
    compared: the fusion uses only the positions in the lists.
    """
    rows = await session.execute(
        _SQL, {"tenant_id": tenant_id, "question": question, "limit": limit}
    )
    return [
        SearchResultItem(
            id=row.id,
            document_id=row.document_id,
            chunk_index=row.chunk_index,
            heading=row.heading,
            text=row.text,
            score=row.score,
            metadata=row.metadata or {},
        )
        for row in rows
    ]
