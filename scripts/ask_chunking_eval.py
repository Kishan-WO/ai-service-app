"""Day 12, task 4: the same 10 questions against the three chunking strategies of Day 11.

A LOCAL comparison. The documents of `Day 11 Corpus` are chunked three times here, a vector
that already exists for the same text is reused, the missing ones are made once and kept in a
file, and each strategy is searched on its own with an exact cosine search. The numbered
sources and the prompt are made by the same code as POST /ask. It is not the /ask route and
not pgvector's index. The database is only READ.

    uv run python scripts/ask_chunking_eval.py prepare          nothing is sent
    uv run python scripts/ask_chunking_eval.py embed            what it would send
    uv run python scripts/ask_chunking_eval.py embed --send     REAL embedding service
    uv run python scripts/ask_chunking_eval.py answer           what it would send
    uv run python scripts/ask_chunking_eval.py answer --send    REAL embedding service and model
    uv run python scripts/ask_chunking_eval.py sheet            the scoring sheet, no names
    uv run python scripts/ask_chunking_eval.py report           after the sheet is filled in

Every vector and answer is saved as soon as it arrives, so running a command again sends only
what is still missing. DO NOT open the cache folder before scoring: it says which strategy
gave which answer.
"""

import argparse
import asyncio
import base64
import hashlib
import json
import math
import random
import re
import sys
import uuid
from array import array
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from ai_service.core.config import Settings, get_settings
from ai_service.db.models import Chunk, Document
from ai_service.schemas.search import SearchResultItem
from ai_service.services.ask_citations import check_citations
from ai_service.services.ask_context import AskContext, build_context
from ai_service.services.ask_service import NO_ANSWER, ask_messages, ask_prompt
from ai_service.services.chunk_save import text_hash
from ai_service.services.chunk_stage import ChunkOptions, Strategy, chunk_document
from ai_service.services.cleaning import clean_document
from ai_service.services.embedding import (
    EXTRA_TOKENS_PER_TEXT,
    Pacer,
    embed_passages,
    make_batches,
)
from ai_service.services.llm import CallContext, LLMClient, LLMRequest, SettingsLLMRegistry
from ai_service.services.parsing import parse_file
from ai_service.services.search_service import embed_query
from ai_service.services.tokenizer import TokenCounter, find_tokenizer_file, load_token_counter

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent / "ai-eng-learning" / "day-9" / "corpus" / "data"
QUESTIONS = ROOT / "scripts" / "data" / "ask_chunking_questions.json"
CACHE = ROOT / ".eval-cache" / "day12"
SHEET = ROOT / "notes" / "day-12" / "scoring-sheet.md"
RESULT = ROOT / "scripts" / "results" / "day12_chunking_eval.json"
DAY11_TENANT_ID = uuid.UUID("beb99e9d-a673-4112-8a37-635f6c30e3e9")

STRATEGIES: tuple[Strategy, ...] = ("fixed", "recursive", "markdown")
MAX_TOKENS, OVERLAP_TOKENS, TOP_K = 400, 60, 5
TOKEN_CEILING = 2_100_000  # measured need: 1,903,008. Above this, something is wrong: stop
SCORES = ("correct", "partial", "wrong")


@dataclass(frozen=True)
class LocalChunk:
    source: str
    index: int
    heading: str
    text: str
    title: str
    page_start: int | None
    page_end: int | None

    @property
    def digest(self) -> str:
        return text_hash(self.text)  # no contextual headers: the embedded text is the text


# ---------- the database, read only


async def read_database(settings: Settings) -> tuple[list[Document], dict[str, list[float]]]:
    """The documents of Day 11 Corpus and the vectors it has, by text hash."""
    engine = create_async_engine(str(settings.DATABASE_URL), hide_parameters=True)
    async with AsyncSession(engine) as session:
        await session.execute(text("set transaction read only"))
        documents = list(
            await session.scalars(
                select(Document)
                .where(Document.tenant_id == DAY11_TENANT_ID)
                .order_by(Document.source)
            )
        )
        rows = await session.execute(
            select(Chunk.text_hash, Chunk.embedding).where(
                Chunk.tenant_id == DAY11_TENANT_ID,
                Chunk.embedding_model == settings.JINA_EMBEDDING_MODEL,
            )
        )
        vectors = {digest: [float(x) for x in vector] for digest, vector in rows}
    await engine.dispose()
    return documents, vectors


# ---------- chunking, the same functions as the ingestion job


def chunk_corpus(
    documents: Sequence[Document], counter: TokenCounter
) -> dict[Strategy, list[LocalChunk]]:
    """The three strategies, plus "auto" to check that this reproduces Day 11 Corpus."""
    names: tuple[Strategy, ...] = (*STRATEGIES, "auto")
    out: dict[Strategy, list[LocalChunk]] = {name: [] for name in names}
    for document in documents:
        source = document.source or ""
        given: str | None
        if source.startswith("openstax"):  # the textbook was ingested from its saved text
            name = source.split("/")[1] + ".txt"
            data, given = document.content.encode("utf-8"), document.title
        else:
            file = DATA / source
            name, data = file.name, file.read_bytes()
            given = document.title if file.suffix == ".pdf" else None
        parsed = parse_file(name, data)
        cleaned = clean_document(parsed)
        for strategy, chunks in out.items():
            done = chunk_document(
                cleaned,
                kind=parsed.kind,
                filename=name,
                counter=counter,
                options=ChunkOptions(strategy, MAX_TOKENS, OVERLAP_TOKENS, False),
                given_title=given,
            )
            chunks.extend(
                LocalChunk(
                    source=source,
                    index=p.chunk.index,
                    heading=" > ".join(p.chunk.headings),
                    text=p.chunk.text,
                    title=done.title,
                    page_start=p.page_start,
                    page_end=p.page_end,
                )
                for p in done.chunks
            )
    return out


def missing_texts(
    corpus: Mapping[Strategy, Sequence[LocalChunk]], known: Mapping[str, object]
) -> dict[str, str]:
    """hash -> text, for every chunk of the three strategies that has no vector. Each once."""
    return {
        chunk.digest: chunk.text
        for strategy in STRATEGIES
        for chunk in corpus[strategy]
        if chunk.digest not in known
    }


# ---------- the cache: one line per vector


def pack(vector: Sequence[float]) -> str:
    return base64.b64encode(array("f", vector).tobytes()).decode()


def unpack(value: str) -> list[float]:
    found = array("f")
    found.frombytes(base64.b64decode(value))
    return list(found)


def cache_file(name: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    ignore = CACHE.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")  # nothing in here goes into git
    return CACHE / name


def load_vectors(name: str, model: str) -> dict[str, list[float]]:
    file = cache_file(name)
    if not file.exists():
        return {}
    rows = (json.loads(line) for line in file.read_text(encoding="utf-8").splitlines())
    return {row["key"]: unpack(row["vector"]) for row in rows if row["model"] == model}


def save_vectors(name: str, model: str, vectors: Mapping[str, Sequence[float]]) -> None:
    with cache_file(name).open("a", encoding="utf-8") as out:
        for key, vector in vectors.items():
            out.write(json.dumps({"key": key, "model": model, "vector": pack(vector)}) + "\n")


def query_key(question: str) -> str:
    return hashlib.sha256(question.encode()).hexdigest()


# ---------- search


def normalise(vector: Sequence[float]) -> list[float]:
    length = math.sqrt(math.sumprod(vector, vector))
    return [x / length for x in vector]


def top_chunks(
    chunks: Sequence[LocalChunk],
    vectors: Mapping[str, list[float]],  # normalised
    query: Sequence[float],
    limit: int = TOP_K,
) -> list[tuple[float, LocalChunk]]:
    """Exact cosine search over every chunk of one strategy. Equal scores keep corpus order."""
    wanted = normalise(query)
    scored = [(math.sumprod(vectors[c.digest], wanted), c) for c in chunks]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored[:limit]


def as_results(found: Sequence[tuple[float, LocalChunk]]) -> list[SearchResultItem]:
    """The shape the search of the app returns, so that build_context can be used as it is."""
    return [
        SearchResultItem(
            id=uuid.uuid5(DAY11_TENANT_ID, f"{c.source}|{c.index}|{c.digest}"),
            document_id=uuid.uuid5(DAY11_TENANT_ID, c.source),
            chunk_index=c.index,
            heading=c.heading,
            text=c.text,
            score=round(score, 4),
            metadata={"title": c.title, "page_start": c.page_start, "page_end": c.page_end},
        )
        for score, c in found
    ]


def evidence_found(evidence: Sequence[str], context: AskContext, results: Sequence[Any]) -> int:
    """How many of the question's source quotes are in the sources that were sent."""
    sent = " ".join(" ".join(r.text.split()) for r in results)
    return sum(" ".join(quote.split()) in sent for quote in evidence)


# ---------- the commands


def load_questions() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    return found


async def prepared(
    settings: Settings,
) -> tuple[dict[Strategy, list[LocalChunk]], dict[str, list[float]], TokenCounter, int]:
    """Chunks, every vector that exists (database and cache), and how many came from the
    database. It stops if the chunking here is not the chunking of Day 11 Corpus."""
    documents, stored = await read_database(settings)
    counter = load_token_counter(find_tokenizer_file(None))
    corpus = chunk_corpus(documents, counter)
    absent = sum(c.digest not in stored for c in corpus["auto"])
    extra = len(set(stored) - {c.digest for c in corpus["auto"]})
    print(f"documents: {len(documents)} | vectors in Day 11 Corpus: {len(stored):,}")
    print(
        f"check, 'auto' chunked here against Day 11 Corpus: {len(corpus['auto']):,} chunks, "
        f"{absent} not in the database, {extra} in the database only"
    )
    if absent or extra:
        sys.exit("STOP: this is not the chunking of Day 11 Corpus, so vectors cannot be reused")
    cached = load_vectors("chunk_vectors.jsonl", settings.JINA_EMBEDDING_MODEL)
    return corpus, {**cached, **stored}, counter, len(stored)


def size_of(texts: Sequence[str], counter: TokenCounter) -> int:
    return sum(counter.count(t) + EXTRA_TOKENS_PER_TEXT for t in texts)


async def command_prepare(settings: Settings) -> None:
    corpus, known, counter, _ = await prepared(settings)
    for strategy in STRATEGIES:
        chunks = corpus[strategy]
        without = {c.digest: c.text for c in chunks if c.digest not in known}
        print(
            f"{strategy:<10} {len(chunks):>5,} chunks | without a vector: "
            f"{len(without):>5,} texts, {size_of(list(without.values()), counter):>9,} tokens"
        )
    todo = missing_texts(corpus, known)
    print(
        f"to embed, each text once: {len(todo):,} texts, "
        f"{size_of(list(todo.values()), counter):,} tokens (estimate)"
    )


async def command_embed(
    settings: Settings, send: bool, http: httpx.AsyncClient, pacer: Pacer
) -> None:
    corpus, known, counter, _ = await prepared(settings)
    todo = missing_texts(corpus, known)
    texts = list(todo.values())
    sizes = [counter.count(t) + EXTRA_TOKENS_PER_TEXT for t in texts]
    batches = make_batches(sizes, settings.JINA_BATCH_TEXTS, settings.JINA_BATCH_TOKENS)
    print(
        f"to send: {len(texts):,} texts, {sum(sizes):,} tokens (estimate), {len(batches)} "
        f"requests, about {sum(sizes) / settings.JINA_TOKENS_PER_MINUTE:.0f} minutes"
    )
    if sum(sizes) > TOKEN_CEILING:
        sys.exit(f"STOP: more than {TOKEN_CEILING:,} tokens, which is not what was measured")
    if not send:
        print("nothing sent (add --send)")
        return
    billed = retries = 0
    for number, batch in enumerate(batches, start=1):
        group = [texts[i] for i in batch]
        found = await embed_passages(
            group, http=http, settings=settings, counter=counter, pacer=pacer
        )
        save_vectors(
            "chunk_vectors.jsonl",
            settings.JINA_EMBEDDING_MODEL,
            {text_hash(t): v for t, v in zip(group, found.vectors, strict=True)},
        )
        billed += found.billed_tokens
        retries += found.retries
        if number % 20 == 0 or number == len(batches):
            print(f"  {number}/{len(batches)} requests | billed so far {billed:,}", flush=True)
    print(f"done: billed {billed:,} tokens (estimate {sum(sizes):,}) | retries {retries}")


def load_answers() -> dict[str, dict[str, Any]]:
    file = cache_file("answers.json")
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


async def command_answer(
    settings: Settings, send: bool, http: httpx.AsyncClient, client: LLMClient | None
) -> None:
    corpus, known, _, _ = await prepared(settings)
    todo = missing_texts(corpus, known)
    if todo:
        sys.exit(f"{len(todo):,} chunk texts have no vector yet: run 'embed --send' first")
    questions = load_questions()
    answers = load_answers()
    queries = load_vectors("query_vectors.jsonl", settings.JINA_EMBEDDING_MODEL)
    new_queries = [q for q in questions if query_key(q["question"]) not in queries]
    pending = sum(f"{q['id']}|{s}" not in answers for q in questions for s in STRATEGIES)
    print(
        f"to send: {len(new_queries)} question embeddings and at most {pending} model calls "
        "(strategies that retrieve the same 5 texts share one call)"
    )
    if not send:
        print("nothing sent (add --send)")
        return
    assert client is not None
    for q in new_queries:
        vector = await embed_query(q["question"], http, settings)
        key = query_key(q["question"])
        queries[key] = vector
        save_vectors("query_vectors.jsonl", settings.JINA_EMBEDDING_MODEL, {key: vector})

    unit = {digest: normalise(vector) for digest, vector in known.items()}
    prompt = ask_prompt()
    calls = 0
    for q in questions:
        for strategy in STRATEGIES:
            name = f"{q['id']}|{strategy}"
            if name in answers:
                continue
            found = top_chunks(corpus[strategy], unit, queries[query_key(q["question"])])
            results = as_results(found)
            context = build_context(results)
            messages = ask_messages(q["question"], [], context)
            sent = hashlib.sha256(json.dumps([asdict(m) for m in messages]).encode()).hexdigest()
            # The same prompt is asked once. Asking twice could give two different answers,
            # and that chance difference would look like a difference between strategies.
            same = next((a for a in answers.values() if a["prompt_sha256"] == sent), None)
            if same:
                reply = {k: same[k] for k in ("answer", "stop_reason", "model", "usage")}
                shared = True
            else:
                response = await client.generate(
                    LLMRequest(
                        messages,
                        cache_system=True,
                        context=CallContext(
                            feature="ask_eval",
                            prompt_name=prompt.name,
                            prompt_version=prompt.version,
                        ),
                    )
                )
                calls += 1
                reply = {
                    "answer": response.text,
                    "stop_reason": response.stop_reason,
                    "model": response.model,
                    "usage": asdict(response.usage) if response.usage else None,
                }
                shared = False
            check = check_citations(reply["answer"], context.citations)
            answers[name] = {
                **reply,
                "shared_call": shared,
                "prompt_sha256": sent,
                "cited": [c.number for c in check.cited],
                "invalid_citations": check.invalid,
                "evidence_found": evidence_found(q["evidence"], context, results),
                "evidence_total": len(q["evidence"]),
                "retrieved": [
                    {"score": round(s, 4), "source": c.source, "chunk_index": c.index}
                    for s, c in found
                ],
            }
            cache_file("answers.json").write_text(
                json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        print(f"  {q['id']} done", flush=True)  # nothing about the strategies is shown
    used = [a["usage"] for a in answers.values() if a["usage"] and not a["shared_call"]]
    models = Counter(a["model"] for a in answers.values() if not a["shared_call"])
    print(f"answers: {len(answers)} | model calls in this run: {calls} | models: {dict(models)}")
    print(
        "tokens of all calls: "
        f"{sum(u['input_tokens'] + u['cache_read_tokens'] for u in used):,} in, "
        f"{sum(u['output_tokens'] for u in used):,} out"
    )
    cut = sum(a["stop_reason"] != "stop" for a in answers.values())
    print(f"answers that did not end normally: {cut}")


def command_sheet(rng: random.Random) -> None:
    questions = load_questions()
    answers = load_answers()
    if len(answers) != len(questions) * len(STRATEGIES):
        sys.exit(f"only {len(answers)} answers: run 'answer --send' first")
    if SHEET.exists():
        sys.exit(f"{SHEET.name} exists: it is not overwritten (your scores could be in it)")
    key: dict[str, dict[str, str]] = {}
    lines = [
        "# Day 12, task 4: scoring sheet",
        "",
        "Write `correct`, `partial` or `wrong` after each `Score`. Do not open `.eval-cache/`.",
        "",
        "| Score | Rule |",
        "|---|---|",
        "| correct | every key point is there, and no statement is false |",
        "| partial | at least one key point is there, at least one is missing, and no "
        "statement is false |",
        "| wrong | no key point, or a false statement, or the refusal sentence |",
        "",
        "The letters A, B and C mean a different strategy order in each question. The `[1]` "
        "numbers are not part of the score.",
    ]
    for q in questions:
        order = list(STRATEGIES)
        rng.shuffle(order)
        key[q["id"]] = dict(zip("ABC", order, strict=True))
        lines += ["", f"## {q['id']}. {q['question']}", "", f"**Expected:** {q['expected_answer']}"]
        lines += ["", "**Key points**", *(f"- {point}" for point in q["key_points"])]
        for letter, strategy in key[q["id"]].items():
            answer = answers[f"{q['id']}|{strategy}"]["answer"].strip()
            quoted = "\n".join(f"> {line}".rstrip() for line in answer.split("\n"))
            lines += ["", f"### {q['id']} answer {letter}", "", quoted, ""]
            lines += [f"Score {q['id']} {letter}:"]
    cache_file("key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    SHEET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written: {SHEET} ({len(questions)} questions, 3 answers each)")


def read_scores(sheet: str) -> dict[tuple[str, str], str]:
    """Only whole lines "Score Q1 A: partial". Anything else is not a score."""
    found: dict[tuple[str, str], str] = {}
    for question, letter, value in re.findall(
        r"^Score (Q\d+) ([ABC]):[ \t]*(.*?)[ \t]*$", sheet, re.MULTILINE
    ):
        found[(question, letter)] = value.strip("*` ").lower()
    return found


def command_report() -> None:
    questions = load_questions()
    answers = load_answers()
    key = json.loads(cache_file("key.json").read_text(encoding="utf-8"))
    scores = read_scores(SHEET.read_text(encoding="utf-8"))
    bad = [
        f"{q['id']} {letter}"
        for q in questions
        for letter in "ABC"
        if scores.get((q["id"], letter)) not in SCORES
    ]
    if bad:
        sys.exit(f"not scored yet, or not one of {SCORES}: {', '.join(bad)}")

    rows: list[dict[str, Any]] = []
    for q in questions:
        for letter, strategy in key[q["id"]].items():
            answer = answers[f"{q['id']}|{strategy}"]
            rows.append(
                {
                    "id": q["id"],
                    "category": q["category"],
                    "strategy": strategy,
                    "letter": letter,
                    "score": scores[(q["id"], letter)],
                    "refused": answer["answer"].strip() == NO_ANSWER,
                    **answer,
                }
            )
    table = {(r["id"], r["strategy"]): r for r in rows}
    print("score, and (source quotes found in the 5 sources)")
    print(f"{'':<5}" + "".join(f"{s:<18}" for s in STRATEGIES))
    for q in questions:
        cells = (table[(q["id"], s)] for s in STRATEGIES)
        print(
            f"{q['id']:<5}"
            + "".join(
                f"{r['score']} ({r['evidence_found']}/{r['evidence_total']})".ljust(18)
                for r in cells
            )
        )
    split = {q["id"] for q in questions if q["category"].startswith("split table")}
    groups = (
        ("all 10", {q["id"] for q in questions}),
        ("the 2 split-table questions", split),
        ("the other 8", {q["id"] for q in questions} - split),
    )
    for label, ids in groups:
        print(f"\n{label}")
        for strategy in STRATEGIES:
            counted = Counter(
                r["score"] for r in rows if r["id"] in ids and r["strategy"] == strategy
            )
            print(f"  {strategy:<10}" + "  ".join(f"{s} {counted[s]}" for s in SCORES))
    RESULT.write_text(
        json.dumps({"top_k": TOP_K, "key": key, "rows": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(f"\nsaved: {RESULT}")


async def run(args: argparse.Namespace) -> None:
    settings = get_settings()
    if args.command == "prepare":
        await command_prepare(settings)
    elif args.command == "sheet":
        command_sheet(random.Random())
    elif args.command == "report":
        command_report()
    else:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as http:
            if args.command == "embed":
                pacer = Pacer(settings.JINA_TOKENS_PER_MINUTE, settings.JINA_REQUESTS_PER_MINUTE)
                await command_embed(settings, args.send, http, pacer)
                return
            # no recorder: the calls are not written to the llm_calls table
            registry = SettingsLLMRegistry(settings) if args.send else None
            try:
                client = registry.get("hosted") if registry else None
                await command_answer(settings, args.send, http, client)
            finally:
                if registry:
                    await registry.aclose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["prepare", "embed", "answer", "sheet", "report"])
    parser.add_argument("--send", action="store_true", help="send the real requests")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    main()
