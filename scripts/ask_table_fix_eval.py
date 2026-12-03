"""Day 12, task 5: what fixes the broken-table questions?

    uv run python scripts/ask_table_fix_eval.py parent                 fix B, search only
    uv run python scripts/ask_table_fix_eval.py parent-answer          what it would send
    uv run python scripts/ask_table_fix_eval.py parent-answer --send   REAL model

Local, like scripts/ask_chunking_eval.py, whose chunks, saved vectors and search it uses.
The database is only read. "parent" sends NOTHING: the vectors of the 10 questions were saved
by task 4. For each question it counts how many of the quotes of the expected answer (for Q1 and
Q2: the table rows) are in the sources that the model would get.

Fix B, parent-child: search the small Markdown chunks, then send the WHOLE SECTION of each
chunk that was found (each section once, in the order of its best chunk). Text without
Markdown headings (PDF, textbook) counts as one section, which would be the whole document,
so those chunks are sent as they are.

"parent-answer" asks the model Q1 and Q2 only, each once, with the sources of parent-child
after 10 results, and the same prompt code as POST /ask.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from typing import Any

import ask_chunking_eval as ev

from ai_service.core.config import Settings, get_settings
from ai_service.services.ask_citations import check_citations
from ai_service.services.ask_context import build_context
from ai_service.services.ask_service import ask_messages, ask_prompt
from ai_service.services.chunking import _sections, markdown_blocks, markdown_chunks
from ai_service.services.cleaning import clean_document
from ai_service.services.llm import CallContext, LLMRequest, SettingsLLMRegistry
from ai_service.services.parsing import parse_file
from ai_service.services.tokenizer import TokenCounter

RESULT = ev.ROOT / "scripts" / "results" / "day12_table_fix_parent.json"
ANSWERS = ev.ROOT / "scripts" / "results" / "day12_table_fix_parent_answers.json"
TASK4 = ev.RESULT  # the retrieved chunks of task 4, to check that the baseline is the same
LIMITS = (5, 10)  # chosen in the plan, before any of these searches

Found = list[tuple[float, ev.LocalChunk]]
Parents = dict[tuple[str, int], ev.LocalChunk]  # (document, chunk index) -> its section


async def parents_of(settings: Settings, counter: TokenCounter) -> Parents:
    """For every chunk of a Markdown file, the section it was cut from, shaped like a chunk."""
    documents, _ = await ev.read_database(settings)
    parents: Parents = {}
    for document in documents:
        source = document.source or ""
        if not source.endswith(".md"):
            continue
        file = ev.DATA / source
        text = clean_document(parse_file(file.name, file.read_bytes())).text
        sections = _sections(markdown_blocks(text))
        spans = [(blocks[0].start, blocks[-1].end) for _, blocks in sections]
        for chunk in markdown_chunks(
            text, counter, max_tokens=ev.MAX_TOKENS, overlap_tokens=ev.OVERLAP_TOKENS
        ):
            number = next(n for n, (start, end) in enumerate(spans) if start <= chunk.start < end)
            start, end = spans[number]
            parents[(source, chunk.index)] = ev.LocalChunk(
                source=source,
                index=number,  # the number of the section, not of a chunk
                heading=" > ".join(sections[number][0]),
                text=text[start:end],
                title=document.title,
                page_start=None,
                page_end=None,
            )
    return parents


def to_parents(found: Found, parents: Parents) -> Found:
    """Each found chunk becomes its section. A section is kept once, where it came first."""
    out: Found = []
    seen: set[tuple[str, int, str]] = set()
    for score, chunk in found:
        parent = parents.get((chunk.source, chunk.index), chunk)
        key = (parent.source, parent.index, parent.digest)
        if key not in seen:
            seen.add(key)
            out.append((score, parent))
    return out


def measure(question: dict[str, Any], found: Found, counter: TokenCounter) -> dict[str, Any]:
    results = ev.as_results(found)
    context = build_context(results)
    quotes = question["evidence"]
    if question["category"].startswith("split table") and quotes[0].startswith("#"):
        quotes = quotes[1:]  # Q2: the heading is not a table row
    return {
        "quotes_found": ev.evidence_found(quotes, context, results),
        "quotes_total": len(quotes),
        "sources": len(results),
        "context_tokens": counter.count(context.text),
    }


def check_baseline(rows: Sequence[dict[str, Any]]) -> None:
    """The plain top 5 here must be what task 4 retrieved with the markdown strategy."""
    saved = {
        r["id"]: [(x["source"], x["chunk_index"]) for x in r["retrieved"]]
        for r in json.loads(TASK4.read_text(encoding="utf-8"))["rows"]
        if r["strategy"] == "markdown"
    }
    same = sum(row["baseline_top5"] == saved[row["id"]] for row in rows)
    print(f"check, plain top 5 equals what task 4 retrieved: {same} of {len(rows)} questions")
    if same != len(rows):
        sys.exit("STOP: the baseline is not the one of task 4")


async def command_parent() -> None:
    settings = get_settings()
    corpus, known, counter, _ = await ev.prepared(settings)
    queries = ev.load_vectors("query_vectors.jsonl", settings.JINA_EMBEDDING_MODEL)
    questions = ev.load_questions()
    if ev.missing_texts(corpus, known) or any(
        ev.query_key(q["question"]) not in queries for q in questions
    ):
        sys.exit("STOP: a vector is missing; this command sends nothing")
    unit = {digest: ev.normalise(vector) for digest, vector in known.items()}
    parents = await parents_of(settings, counter)
    chunks = corpus["markdown"]
    lost = sum((c.source, c.index) not in parents for c in chunks if c.source.endswith(".md"))
    print(f"markdown chunks: {len(chunks):,} | Markdown-file chunks without a section: {lost}")

    rows = []
    for q in questions:
        vector = queries[ev.query_key(q["question"])]
        row: dict[str, Any] = {"id": q["id"]}
        for limit in LIMITS:
            found = ev.top_chunks(chunks, unit, vector, limit=limit)
            if limit == 5:
                row["baseline_top5"] = [(c.source, c.index) for _, c in found]
            row[f"chunks_{limit}"] = measure(q, found, counter)
            row[f"parents_{limit}"] = measure(q, to_parents(found, parents), counter)
        rows.append(row)
    check_baseline(rows)

    ways = [f"{kind}_{limit}" for limit in LIMITS for kind in ("chunks", "parents")]
    print("\nquotes in the sources (for Q1 and Q2: table rows), and (tokens of the sources)")
    print(f"{'':<5}" + "".join(f"{w:<18}" for w in ways))
    for row in rows:
        cells = (row[w] for w in ways)
        print(
            f"{row['id']:<5}"
            + "".join(
                f"{m['quotes_found']}/{m['quotes_total']} ({m['context_tokens']:,})".ljust(18)
                for m in cells
            )
        )
    print(
        f"{'all':<5}"
        + "".join(
            f"{sum(r[w]['quotes_found'] == r[w]['quotes_total'] for r in rows)} of 10 full".ljust(
                18
            )
            for w in ways
        )
    )
    middle = {w: sorted(r[w]["context_tokens"] for r in rows) for w in ways}
    print(
        f"{'med':<5}"
        + "".join(f"{(middle[w][4] + middle[w][5]) / 2:,.0f} tokens".ljust(18) for w in ways)
    )
    RESULT.write_text(json.dumps({"rows": rows}, indent=1), encoding="utf-8")
    print(f"\nsaved: scripts/results/{RESULT.name}")


async def command_parent_answer(send: bool) -> None:
    settings = get_settings()
    corpus, known, counter, _ = await ev.prepared(settings)
    queries = ev.load_vectors("query_vectors.jsonl", settings.JINA_EMBEDDING_MODEL)
    unit = {digest: ev.normalise(vector) for digest, vector in known.items()}
    parents = await parents_of(settings, counter)
    answers: dict[str, Any] = (
        json.loads(ANSWERS.read_text(encoding="utf-8")) if ANSWERS.exists() else {}
    )
    prompt = ask_prompt()
    todo = []
    for q in ev.load_questions():
        if not q["category"].startswith("split table") or q["id"] in answers:
            continue
        vector = queries[ev.query_key(q["question"])]
        found = to_parents(ev.top_chunks(corpus["markdown"], unit, vector, limit=10), parents)
        measured = measure(q, found, counter)
        if measured["quotes_found"] != measured["quotes_total"]:
            sys.exit(f"STOP: {q['id']} does not have all its rows, which was measured before")
        todo.append((q, found, measured))
        print(
            f"{q['id']}: {measured['quotes_found']}/{measured['quotes_total']} rows, "
            f"{measured['sources']} sources, {measured['context_tokens']:,} tokens of sources"
        )
    print(f"to send: {len(todo)} model calls, nothing to the embedding service")
    if not send:
        print("nothing sent (add --send)")
        return
    registry = SettingsLLMRegistry(settings)  # no recorder: nothing is written to llm_calls
    try:
        client = registry.get("hosted")
        for q, found, measured in todo:
            context = build_context(ev.as_results(found))
            response = await client.generate(
                LLMRequest(
                    ask_messages(q["question"], [], context),
                    cache_system=True,
                    context=CallContext(
                        feature="ask_eval", prompt_name=prompt.name, prompt_version=prompt.version
                    ),
                )
            )
            check = check_citations(response.text, context.citations)
            answers[q["id"]] = {
                "question": q["question"],
                "answer": response.text,
                "stop_reason": response.stop_reason,
                "model": response.model,
                "usage": asdict(response.usage) if response.usage else None,
                "cited": [c.number for c in check.cited],
                "invalid_citations": check.invalid,
                **measured,
                "retrieved": [
                    {"source": c.source, "section": c.index, "heading": c.heading} for _, c in found
                ],
            }
            ANSWERS.write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        await registry.aclose()
    for name, a in answers.items():
        print()
        print(
            f"===== {name}  ({a['model']}, stop: {a['stop_reason']}, cited {a['cited']}, "
            f"invalid {a['invalid_citations']}, usage {a['usage']})"
        )
        print(a["answer"].strip())
    print()
    print(f"saved: scripts/results/{ANSWERS.name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["parent", "parent-answer"])
    parser.add_argument("--send", action="store_true", help="send the real requests")
    args = parser.parse_args()
    if args.command == "parent":
        asyncio.run(command_parent())
    else:
        asyncio.run(command_parent_answer(args.send))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    main()
