"""Day 13, task 1, step 2: how should the keyword search match words?

    uv run python scripts/keyword_match_eval.py

Nothing is sent and nothing is written to the database: one read-only transaction on
`Day 11 Corpus`. There is no full-text index yet, so the text is converted while the query
runs. The results are the same with an index; the speed is not, so no time is measured.

Compared, on the 20 labelled queries of Day 9:
- the text search configuration: simple, english, hindi
- how many words must match: all of them, any of them, or any of them with the parts of a
  code name kept together ("any-kept")
- ts_rank as it is, or divided by 1 + log(chunk length) (normalisation 1)

A query is a "hit" when a chunk of a labelled document is among the first N results.
"""

import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from ai_service.core.config import get_settings

SCRIPTS = Path(__file__).resolve().parent
QUERIES = SCRIPTS / "data" / "search_queries.json"
RESULTS = SCRIPTS / "results" / "day13_keyword_matching.json"
DAY11_TENANT_ID = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")
CANDIDATES = 50  # how many results each search will give to the fusion
CONFIGS = ("simple", "english", "hindi")  # only these go into the SQL text
MODES = ("all", "any", "any-kept")
NORMALISATIONS = (0, 1)


def query_sql(config: str, mode: str) -> str:
    """plainto_tsquery takes the words of a plain question and joins them with & (all). For
    "any", every & becomes |. It also splits response_model into two separate words.

    "any-kept" (added after the first run showed that) makes one phrase query for each word
    that stands between spaces and joins those with |, so the parts of response_model must
    stand next to each other. Neither reads search operators from the user's text."""
    assert config in CONFIGS and mode in MODES
    if mode == "any-kept":
        part = f"phraseto_tsquery('{config}', word)::text"
        return (
            f"(select coalesce(string_agg({part}, ' | ') filter (where {part} <> ''), '') "
            "from unnest(regexp_split_to_array(:question, '[[:space:]]+')) as word)::tsquery"
        )
    words = f"plainto_tsquery('{config}', :question)"
    return words if mode == "all" else f"replace({words}::text, '&', '|')::tsquery"


async def search(
    connection: AsyncConnection, config: str, mode: str, normalisation: int, question: str
) -> tuple[int, list[str]]:
    """(chunks that match, documents of the first CANDIDATES results, best first)."""
    vector = f"to_tsvector('{config}', c.text)"
    sql = f"""
        with q as (select {query_sql(config, mode)} as query)
        select d.source, count(*) over () as matching
        from chunks c join documents d on d.id = c.document_id cross join q
        where c.tenant_id = :tenant and d.tenant_id = :tenant and {vector} @@ q.query
        order by ts_rank({vector}, q.query, {int(normalisation)}) desc, c.id
        limit {CANDIDATES}
    """
    rows = (
        await connection.execute(text(sql), {"tenant": DAY11_TENANT_ID, "question": question})
    ).all()
    return (rows[0].matching if rows else 0), [row.source for row in rows]


def labelled(query: dict[str, Any]) -> set[str]:
    """The arXiv labels of Day 9 have no ".pdf"; the documents of Day 11 do."""
    return {
        d + ".pdf" if d.startswith("arxiv") and not d.endswith(".pdf") else d
        for d in query["correct_docs"]
    }


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ranks = [row["first_correct_rank"] for row in rows]
    matched = sorted(row["matching_chunks"] for row in rows)
    middle = len(matched) // 2
    return {
        "queries": len(rows),
        "with_results": sum(row["matching_chunks"] > 0 for row in rows),
        "hit_at_5": sum(r is not None and r <= 5 for r in ranks),
        "hit_at_50": sum(r is not None for r in ranks),
        "mrr_at_50": round(sum(1 / r for r in ranks if r) / len(rows), 3),
        "median_matching_chunks": (matched[middle] + matched[~middle]) / 2,
    }


async def main() -> None:
    queries = json.loads(QUERIES.read_text(encoding="utf-8"))
    engine = create_async_engine(str(get_settings().DATABASE_URL), hide_parameters=True)
    variants: list[dict[str, Any]] = []
    async with engine.connect() as connection:
        await connection.execute(text("set transaction read only"))
        sources = set(
            (
                await connection.execute(
                    text("select source from documents where tenant_id = :tenant"),
                    {"tenant": DAY11_TENANT_ID},
                )
            ).scalars()
        )
        unknown = {d for q in queries for d in labelled(q)} - sources
        if unknown:
            sys.exit(f"labelled documents that are not in the database: {sorted(unknown)}")
        for config in CONFIGS:
            for mode in MODES:
                for normalisation in NORMALISATIONS:
                    rows = []
                    for query in queries:
                        matching, found = await search(
                            connection, config, mode, normalisation, query["query"]
                        )
                        correct = labelled(query)
                        first = next(
                            (n for n, source in enumerate(found, 1) if source in correct), None
                        )
                        rows.append(
                            {
                                "id": query["id"],
                                "language": query["language"],
                                "matching_chunks": matching,
                                "first_correct_rank": first,
                            }
                        )
                    variants.append(
                        {
                            "config": config,
                            "mode": mode,
                            "normalisation": normalisation,
                            "all": summary(rows),
                            "by_language": {
                                language: summary([r for r in rows if r["language"] == language])
                                for language in ("en", "hinglish", "hindi")
                            },
                            "queries": rows,
                        }
                    )
    await engine.dispose()

    print(f"{len(queries)} labelled queries, first {CANDIDATES} results\n")
    print("config   words     norm | any result  hit@5  hit@50  MRR    | matching chunks (median)")
    for v in variants:
        s = v["all"]
        print(
            f"{v['config']:<8} {v['mode']:<8}  {v['normalisation']:>4} | {s['with_results']:>10}"
            f"  {s['hit_at_5']:>5}  {s['hit_at_50']:>6}  {s['mrr_at_50']:.3f}  |"
            f" {s['median_matching_chunks']:>10,.1f}"
        )
    RESULTS.write_text(
        json.dumps({"candidates": CANDIDATES, "variants": variants}, indent=1), encoding="utf-8"
    )
    print(f"\nsaved: scripts/results/{RESULTS.name}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    asyncio.run(main())
