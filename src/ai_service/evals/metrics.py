"""Retrieval metrics for the golden dataset."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class Span:
    """One thing a question needs from a document. Any one of its quotes is enough."""

    document: str
    quotes: tuple[str, ...]


@dataclass(frozen=True)
class Chunk:
    """A retrieved result: its document and its text."""

    document: str
    text: str


def flat(text: str) -> str:
    """Treat every run of spaces and line breaks as one space."""
    return " ".join(text.split())


def covers(chunk: Chunk, span: Span) -> bool:
    """True when the chunk is from the span's document and holds one of its quotes."""
    quotes = [flat(quote) for quote in span.quotes]
    if not quotes or "" in quotes:
        raise ValueError("a span needs quotes that are not empty")
    if chunk.document != span.document:
        return False
    text = flat(chunk.text)
    return any(quote in text for quote in quotes)


def new_spans(chunks: Sequence[Chunk], spans: Sequence[Span], k: int) -> list[int]:
    """For each of the first k results: how many spans it brings that no higher result did."""
    if k < 1:
        raise ValueError("k must be at least 1")
    if not spans:
        raise ValueError("a question without spans has no retrieval score")
    found: set[int] = set()
    counts: list[int] = []
    for chunk in chunks[:k]:
        fresh = {i for i, span in enumerate(spans) if i not in found and covers(chunk, span)}
        found |= fresh
        counts.append(len(fresh))
    return counts


def hit_at_k(chunks: Sequence[Chunk], spans: Sequence[Span], k: int) -> float:
    """1 when at least one of the first k results brings a needed span, else 0."""
    return float(any(new_spans(chunks, spans, k)))


def recall_at_k(chunks: Sequence[Chunk], spans: Sequence[Span], k: int) -> float:
    """The share of the needed spans that the first k results bring."""
    return sum(new_spans(chunks, spans, k)) / len(spans)


def precision_at_k(chunks: Sequence[Chunk], spans: Sequence[Span], k: int) -> float:
    """The share of k that is useful. A result that only repeats a span is not useful."""
    return sum(count > 0 for count in new_spans(chunks, spans, k)) / k


def reciprocal_rank(chunks: Sequence[Chunk], spans: Sequence[Span], k: int) -> float:
    """1 / the rank of the first useful result in the first k, or 0. MRR is its mean."""
    for rank, count in enumerate(new_spans(chunks, spans, k), start=1):
        if count:
            return 1 / rank
    return 0.0


def best_useful_results(corpus: Sequence[Chunk], spans: Sequence[Span], k: int) -> int:
    """The most results, in a list of k from this corpus, that could each bring a new span."""
    if k < 1:
        raise ValueError("k must be at least 1")
    if not spans:
        raise ValueError("a question without spans has no retrieval score")
    covered = (frozenset(i for i, s in enumerate(spans) if covers(c, s)) for c in corpus)
    groups = {group for group in covered if group}
    missing = set(range(len(spans))) - set().union(*groups)
    if missing:
        raise ValueError(f"spans not found in the corpus, at positions {sorted(missing)}")

    @cache
    def longest(found: frozenset[int], places: int) -> int:
        if places == 0:
            return 0
        tails = (1 + longest(found | g, places - 1) for g in groups if not g <= found)
        return max(tails, default=0)

    return longest(frozenset(), k)


def dcg(gains: Sequence[int]) -> float:
    """Discounted cumulative gain: a gain counts for less the lower its rank."""
    return sum(gain / math.log2(rank + 1) for rank, gain in enumerate(gains, start=1))


def ndcg_at_k(chunks: Sequence[Chunk], spans: Sequence[Span], k: int, best_useful: int) -> float:
    """DCG of the results / DCG of the best list. best_useful comes from best_useful_results."""
    gains = [int(count > 0) for count in new_spans(chunks, spans, k)]
    if not 1 <= best_useful <= min(k, len(spans)):
        raise ValueError("best_useful must be from 1 to k, and at most the number of spans")
    if sum(gains) > best_useful:
        raise ValueError("more useful results than the corpus allows: is it the same corpus?")
    return dcg(gains) / dcg([1] * best_useful)
