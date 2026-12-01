"""Scoring one run of retrieval over the golden dataset.

No search and no model call happens here: this takes what a search returned and turns it into
numbers that can be compared between two setups.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ai_service.evals.metrics import (
    Chunk,
    Span,
    best_useful_results,
    covers,
    hit_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)

KS = (5, 10)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(_Strict):
    document: str = Field(min_length=1)
    quotes: list[str] = Field(min_length=1)


class Message(_Strict):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class GoldenItem(_Strict):
    id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    language: str = Field(min_length=1)
    question: str = Field(min_length=1)
    answerable: bool
    expected_answer: str | None
    key_points: list[str]
    sources: list[Source]
    split: Literal["dev", "holdout"]
    history: list[Message] = []
    why_unanswerable: str | None = None

    @model_validator(mode="after")
    def answerable_fits_the_rest(self) -> Self:
        has = (bool(self.expected_answer), bool(self.key_points), bool(self.sources))
        if self.answerable and not all(has):
            raise ValueError("an answerable question needs an answer, key points and sources")
        if not self.answerable and (any(has) or not self.why_unanswerable):
            raise ValueError("an unanswerable question has only the reason why")
        return self

    @property
    def spans(self) -> list[Span]:
        return [Span(source.document, tuple(source.quotes)) for source in self.sources]


def load_golden(path: Path) -> list[GoldenItem]:
    """Every question of the dataset. A bad line or a repeated id stops the run."""
    items: list[GoldenItem] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            items.append(GoldenItem.model_validate_json(line))
        except ValidationError as exc:
            raise ValueError(f"line {number} of the dataset is not valid: {exc}") from exc
    if not items:
        raise ValueError("the dataset is empty")
    ids = [item.id for item in items]
    if repeated := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"repeated ids: {repeated}")
    return items


def check_corpus(items: Sequence[GoldenItem], corpus: Sequence[Chunk]) -> None:
    """Every needed span must be in some chunk. Otherwise a score would mean nothing."""
    missing = sorted(
        {
            item.id
            for item in items
            for span in item.spans
            if not any(covers(chunk, span) for chunk in corpus)
        }
    )
    if missing:
        raise ValueError(f"sources not found in the corpus: {missing}")


@dataclass(frozen=True)
class QuestionScore:
    id: str
    category: str
    language: str
    values: dict[str, float]  # "recall@5" and so on


def score_question(
    item: GoldenItem,
    retrieved: Sequence[Chunk],
    corpus: Sequence[Chunk],
    *,
    limit: int,
    ks: Sequence[int] = KS,
) -> QuestionScore:
    """The metrics of one answerable question. `limit` is how many results were asked for."""
    if not item.answerable:
        raise ValueError(f"{item.id} has no answer: it has no retrieval score")
    if limit < max(ks):
        raise ValueError(f"only {limit} results were asked for: there is no score at {max(ks)}")
    if len(retrieved) > limit:
        raise ValueError(f"{len(retrieved)} results came back, more than the {limit} asked for")
    spans = item.spans
    values: dict[str, float] = {}
    for k in ks:
        best = best_useful_results(corpus, spans, k)
        values[f"hit@{k}"] = hit_at_k(retrieved, spans, k)
        values[f"recall@{k}"] = recall_at_k(retrieved, spans, k)
        values[f"precision@{k}"] = precision_at_k(retrieved, spans, k)
        values[f"rr@{k}"] = reciprocal_rank(retrieved, spans, k)
        values[f"ndcg@{k}"] = ndcg_at_k(retrieved, spans, k, best)
    return QuestionScore(item.id, item.category, item.language, values)


@dataclass(frozen=True)
class Group:
    questions: int  # a mean is never reported without its count
    means: dict[str, float]  # the mean of "rr@k" over questions is MRR


def _group(scores: Sequence[QuestionScore]) -> Group:
    names = scores[0].values
    if any(score.values.keys() != names.keys() for score in scores):
        raise ValueError("the questions were not scored with the same metrics")
    return Group(len(scores), {n: sum(s.values[n] for s in scores) / len(scores) for n in names})


def summarise(scores: Sequence[QuestionScore]) -> dict[str, Group]:
    """The means over all questions, and for each category and language."""
    if not scores:
        raise ValueError("there is nothing to summarise")
    groups = {"all": _group(scores)}
    for field in ("category", "language"):
        for value in sorted({getattr(score, field) for score in scores}):
            chosen = [score for score in scores if getattr(score, field) == value]
            groups[f"{field}: {value}"] = _group(chosen)
    return groups


@dataclass(frozen=True)
class Comparison:
    better: list[str]
    worse: list[str]
    same: int


def compare(
    base: Sequence[QuestionScore], other: Sequence[QuestionScore], metric: str
) -> Comparison:
    """Which questions got better or worse. An average hides "better on 5, worse on 5"."""
    before = {score.id: score.values[metric] for score in base}
    after = {score.id: score.values[metric] for score in other}
    if len(before) != len(base) or len(after) != len(other) or before.keys() != after.keys():
        raise ValueError("both runs must hold the same questions, each once")
    better = sorted(i for i in before if after[i] > before[i] + 1e-9)
    worse = sorted(i for i in before if after[i] < before[i] - 1e-9)
    return Comparison(better, worse, len(before) - len(better) - len(worse))


def p95(values: Sequence[float]) -> float:
    """The nearest-rank p95, as on Day 13: 95 of 100 values are at or below it."""
    if not values:
        raise ValueError("there are no values")
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]
