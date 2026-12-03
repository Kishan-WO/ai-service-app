"""Day 14, task 2: retrieval metrics. Steps: 1 matching, 2 hit, recall, precision and RR, 3 nDCG."""

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import FrozenInstanceError
from itertools import permutations

import pytest

from ai_service.evals.metrics import (
    Chunk,
    Span,
    best_useful_results,
    covers,
    dcg,
    flat,
    hit_at_k,
    ndcg_at_k,
    new_spans,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)

Metric = Callable[[Sequence[Chunk], Sequence[Span], int], float]
SPAN = Span("fruit.md", ("A ripe banana is yellow.",))


def test_flat_makes_every_run_of_space_one_space() -> None:
    assert flat("  The   yellow\r\n\nfruit \t is ripe.  ") == "The yellow fruit is ripe."


def test_line_breaks_in_the_chunk_still_match() -> None:
    chunk = Chunk("fruit.md", "Fruit facts.\nA ripe banana\nis   yellow. It is sweet.")
    assert covers(chunk, SPAN)


def test_line_breaks_in_the_quote_still_match() -> None:
    span = Span("fruit.md", ("A ripe\n   banana is yellow.",))
    assert covers(Chunk("fruit.md", "A ripe banana is yellow."), span)


def test_the_same_sentence_in_another_document_is_not_a_match() -> None:
    assert not covers(Chunk("cars.md", "A ripe banana is yellow."), SPAN)


def test_a_cut_quote_is_not_a_match() -> None:
    assert not covers(Chunk("fruit.md", "A ripe banana is"), SPAN)


def test_capital_letters_must_be_the_same() -> None:
    assert not covers(Chunk("fruit.md", "a ripe banana is yellow."), SPAN)


@pytest.mark.parametrize("text", ["first way of saying it", "second way of saying it"])
def test_any_one_quote_is_enough(text: str) -> None:
    span = Span("a.md", ("first way", "second way"))
    assert covers(Chunk("a.md", f"Here is the {text}."), span)


def test_no_quote_in_the_text_is_not_a_match() -> None:
    assert not covers(Chunk("a.md", "something else"), Span("a.md", ("first way", "second way")))


@pytest.mark.parametrize("quotes", [(), ("",), (" \n\t ",), ("banana", "")])
@pytest.mark.parametrize("document", ["fruit.md", "cars.md"])
def test_a_span_without_usable_quotes_is_an_error(quotes: tuple[str, ...], document: str) -> None:
    # also for another document: a bad span must not hide behind "no match"
    with pytest.raises(ValueError, match="not empty"):
        covers(Chunk(document, "banana"), Span("fruit.md", quotes))


@pytest.mark.parametrize(("thing", "field"), [(SPAN, "document"), (Chunk("a.md", "text"), "text")])
def test_spans_and_chunks_cannot_be_changed(thing: object, field: str) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(thing, field, "other")


# Step 2. The numbers are the hand-calculated ones of the learning note (Notes/01).
METRICS = (hit_at_k, recall_at_k, precision_at_k, reciprocal_rank)


def question(gains: list[int], needed: int) -> tuple[list[Chunk], list[Span]]:
    """A result list where each 1 brings the next needed fact and each 0 is noise."""
    spans = [Span("d.md", (f"fact-{n}.",)) for n in range(needed)]
    facts = iter(range(needed))
    chunks = [Chunk("d.md", f"fact-{next(facts)}." if gain else "noise") for gain in gains]
    return chunks, spans


HAND = {
    "Q1": ([1, 0, 1, 0, 0], 3, (1.0, 2 / 3, 0.4, 1.0)),
    "Q2": ([0, 0, 1, 0, 0], 1, (1.0, 1.0, 0.2, 1 / 3)),
    "Q3": ([0, 0, 0, 0, 0], 1, (0.0, 0.0, 0.0, 0.0)),
}


@pytest.mark.parametrize("name", HAND)
def test_hand_calculated_questions(name: str) -> None:
    gains, needed, expected = HAND[name]
    chunks, spans = question(gains, needed)
    assert new_spans(chunks, spans, 5) == gains
    assert [metric(chunks, spans, 5) for metric in METRICS] == pytest.approx(expected)


def test_hand_calculated_means() -> None:
    rows = []
    for gains, needed, _ in HAND.values():
        chunks, spans = question(gains, needed)
        rows.append([metric(chunks, spans, 5) for metric in METRICS])
    means = [sum(column) / len(rows) for column in zip(*rows, strict=True)]
    assert means == pytest.approx([2 / 3, 5 / 9, 0.2, 4 / 9])


def test_the_first_question_at_k_1() -> None:
    chunks, spans = question([1, 0, 1, 0, 0], 3)
    assert [metric(chunks, spans, 1) for metric in METRICS] == pytest.approx([1.0, 1 / 3, 1.0, 1.0])


def test_a_span_found_twice_counts_once() -> None:
    spans = [Span("d.md", ("fact.",))]
    chunks = [Chunk("d.md", "fact."), Chunk("d.md", "again: fact.")]
    assert new_spans(chunks, spans, 5) == [1, 0]
    assert recall_at_k(chunks, spans, 5) == 1.0
    assert precision_at_k(chunks, spans, 5) == pytest.approx(0.2)


def test_one_chunk_can_bring_several_spans() -> None:
    spans = [Span("d.md", ("one.",)), Span("d.md", ("two.",)), Span("d.md", ("three.",))]
    chunks = [Chunk("d.md", "noise"), Chunk("d.md", "one. two."), Chunk("d.md", "two. three.")]
    assert new_spans(chunks, spans, 5) == [0, 2, 1]
    assert recall_at_k(chunks, spans, 5) == 1.0
    # two useful results, however many spans each brought
    assert precision_at_k(chunks, spans, 5) == pytest.approx(0.4)


def test_results_below_k_are_not_looked_at() -> None:
    chunks, spans = question([0, 0, 0, 0, 0, 1], 1)
    assert [metric(chunks, spans, 5) for metric in METRICS] == [0.0, 0.0, 0.0, 0.0]
    assert reciprocal_rank(chunks, spans, 6) == pytest.approx(1 / 6)


def test_precision_divides_by_k_even_with_fewer_results() -> None:
    chunks, spans = question([1], 1)
    assert precision_at_k(chunks, spans, 5) == pytest.approx(0.2)


def test_the_right_sentence_from_the_wrong_document_scores_nothing() -> None:
    spans = [Span("a.md", ("fact.",))]
    assert [metric([Chunk("b.md", "fact.")], spans, 5) for metric in METRICS] == [0, 0, 0, 0]


@pytest.mark.parametrize("metric", METRICS)
def test_no_results_scores_zero(metric: Metric) -> None:
    assert metric([], [Span("d.md", ("fact.",))], 5) == 0.0


@pytest.mark.parametrize("metric", METRICS)
def test_a_question_without_spans_is_refused(metric: Metric) -> None:
    with pytest.raises(ValueError, match="without spans"):
        metric([Chunk("d.md", "text")], [], 5)


@pytest.mark.parametrize("k", [0, -1])
@pytest.mark.parametrize("metric", METRICS)
def test_k_below_1_is_refused(metric: Metric, k: int) -> None:
    with pytest.raises(ValueError, match="k must be at least 1"):
        metric([Chunk("d.md", "fact.")], [Span("d.md", ("fact.",))], k)


# Step 3: nDCG. The ideal list is the best the corpus's chunks allow.
def one_fact_per_chunk(needed: int) -> list[Chunk]:
    return [Chunk("d.md", f"fact-{n}.") for n in range(needed)]


def facts(*letters: str) -> list[Span]:
    return [Span("d.md", (f"<{letter}>",)) for letter in letters]


def holding(letters: str) -> Chunk:
    return Chunk("d.md", " ".join(f"<{letter}>" for letter in letters))


def score(chunks: list[Chunk], spans: list[Span], corpus: list[Chunk], k: int = 5) -> float:
    return ndcg_at_k(chunks, spans, k, best_useful_results(corpus, spans, k))


def test_dcg_discounts_by_rank() -> None:
    assert dcg([1, 0, 1]) == pytest.approx(1.5)
    assert dcg([0, 1]) == pytest.approx(1 / math.log2(3))
    assert dcg([]) == 0


@pytest.mark.parametrize(("name", "expected"), [("Q1", 0.7039), ("Q2", 0.5), ("Q3", 0.0)])
def test_ndcg_of_the_hand_calculated_questions(name: str, expected: float) -> None:
    gains, needed, _ = HAND[name]
    chunks, spans = question(gains, needed)
    assert score(chunks, spans, one_fact_per_chunk(needed)) == pytest.approx(expected, abs=5e-5)


def test_ndcg_mean_of_the_hand_calculated_questions() -> None:
    values = []
    for gains, needed, _ in HAND.values():
        chunks, spans = question(gains, needed)
        values.append(score(chunks, spans, one_fact_per_chunk(needed)))
    assert sum(values) / len(values) == pytest.approx(0.4013, abs=5e-5)


def test_ndcg_at_k_1() -> None:
    chunks, spans = question([1, 0, 1, 0, 0], 3)
    assert score(chunks, spans, one_fact_per_chunk(3), k=1) == 1.0


def test_ndcg_counts_a_repeated_span_once() -> None:
    spans = facts("a")
    chunks = [holding("a"), holding("a")]
    assert score(chunks, spans, chunks) == 1.0


def test_with_more_spans_than_k_the_ideal_has_k_places() -> None:
    chunks, spans = question([1, 1], 8)
    corpus = one_fact_per_chunk(8)
    assert best_useful_results(corpus, spans, 5) == 5
    assert score(chunks, spans, corpus) == pytest.approx(dcg([1, 1]) / dcg([1] * 5))


def test_one_chunk_with_every_span_can_reach_1() -> None:
    spans = facts("a", "b", "c", "d")
    corpus = [holding("abcd"), holding("")]
    assert best_useful_results(corpus, spans, 5) == 1
    assert score([corpus[0]], spans, corpus) == 1.0
    assert score([corpus[1], corpus[0]], spans, corpus) == pytest.approx(1 / math.log2(3))


def test_overlapping_chunks_never_give_more_than_1() -> None:
    # taking the biggest chunk first would make the ideal 1 place, and this list score 1.63
    spans = facts("a", "b")
    corpus = [holding("ab"), holding("a"), holding("b")]
    assert best_useful_results(corpus, spans, 5) == 2
    assert score([corpus[1], corpus[2]], spans, corpus) == 1.0
    # the known limit: one chunk with both facts is below 1 here
    assert score([corpus[0]], spans, corpus) == pytest.approx(1 / dcg([1, 1]))


def test_the_order_matters_when_finding_the_best() -> None:
    # "a" and then "ab" are two useful results; "ab" first leaves nothing new
    assert best_useful_results([holding("ab"), holding("a")], facts("a", "b"), 5) == 2


def test_a_copy_of_a_chunk_adds_no_place() -> None:
    corpus = [holding("ab"), holding("ab"), holding("ab")]
    assert best_useful_results(corpus, facts("a", "b"), 5) == 1


def test_best_useful_agrees_with_trying_every_order() -> None:
    rng = random.Random(14)
    for _ in range(300):
        letters = "abcde"[: rng.randint(1, 5)]
        spans = facts(*letters)
        corpus = [
            holding("".join(rng.sample(letters, rng.randint(1, len(letters)))))
            for _ in range(rng.randint(1, 4))
        ] + [holding(letters)]
        k = rng.randint(1, 5)
        every_order = max(
            sum(count > 0 for count in new_spans(order, spans, k)) for order in permutations(corpus)
        )
        assert best_useful_results(corpus, spans, k) == every_order


@pytest.mark.parametrize("corpus", [[], [Chunk("d.md", "<a>")], [Chunk("x.md", "<a> <b>")]])
def test_a_span_that_is_not_in_the_corpus_stops_the_run(corpus: list[Chunk]) -> None:
    with pytest.raises(ValueError, match="not found in the corpus"):
        best_useful_results(corpus, facts("a", "b"), 5)


def test_best_useful_refuses_a_question_without_spans() -> None:
    with pytest.raises(ValueError, match="without spans"):
        best_useful_results([holding("a")], [], 5)


@pytest.mark.parametrize("k", [0, -1])
def test_best_useful_refuses_k_below_1(k: int) -> None:
    with pytest.raises(ValueError, match="k must be at least 1"):
        best_useful_results([holding("a")], facts("a"), k)


def test_ndcg_of_no_results_is_0() -> None:
    assert ndcg_at_k([], facts("a"), 5, 1) == 0.0


@pytest.mark.parametrize(("letters", "k", "best"), [("ab", 5, 0), ("ab", 5, 3), ("abc", 2, 3)])
def test_ndcg_refuses_an_impossible_best(letters: str, k: int, best: int) -> None:
    with pytest.raises(ValueError, match="best_useful must be"):
        ndcg_at_k([holding("a")], facts(*letters), k, best)


def test_ndcg_refuses_more_useful_results_than_the_corpus_allows() -> None:
    with pytest.raises(ValueError, match="same corpus"):
        ndcg_at_k([holding("a"), holding("b")], facts("a", "b"), 5, 1)
