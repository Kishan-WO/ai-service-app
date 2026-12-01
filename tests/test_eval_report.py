"""Day 14, task 4: scoring a retrieval run. No search and no model call."""

import json
from pathlib import Path
from typing import Any

import pytest

from ai_service.evals.metrics import Chunk
from ai_service.evals.report import (
    GoldenItem,
    QuestionScore,
    check_corpus,
    compare,
    load_golden,
    p95,
    score_question,
    summarise,
)

ROOT = Path.cwd()


def row(ident: str = "A1", **changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "id": ident,
        "category": "lookup",
        "language": "en",
        "question": "Which fruit is yellow?",
        "answerable": True,
        "expected_answer": "The banana.",
        "key_points": ["banana"],
        "sources": [{"document": "fruit.md", "quotes": ["fact-1."]}],
        "split": "dev",
    }
    return values | changes


def no_answer(ident: str = "U1", **changes: Any) -> dict[str, Any]:
    empty: dict[str, Any] = {
        "answerable": False,
        "expected_answer": None,
        "key_points": [],
        "sources": [],
        "why_unanswerable": "not in the documents",
    }
    return row(ident, **(empty | changes))


def write(tmp_path: Path, *rows: object) -> Path:
    path = tmp_path / "golden.jsonl"
    lines = [r if isinstance(r, str) else json.dumps(r) for r in rows]
    path.write_text("\n".join(lines) + "\n\n", encoding="utf-8")
    return path


def item(**changes: Any) -> GoldenItem:
    return GoldenItem.model_validate(row(**changes))


def chunk(text: str, document: str = "fruit.md") -> Chunk:
    return Chunk(document, text)


CORPUS = [chunk("fact-1."), chunk("fact-2."), chunk("noise"), chunk("more noise")]


# The dataset.
def test_the_real_dataset_loads_and_has_what_the_plan_asks() -> None:
    items = load_golden(ROOT / "evals" / "golden.jsonl")
    assert len(items) >= 60
    assert sum(not i.answerable for i in items) >= 8
    assert sum(i.category == "exact_id" for i in items) >= 8
    assert {i.split for i in items} == {"dev", "holdout"}


def test_blank_lines_are_skipped(tmp_path: Path) -> None:
    items = load_golden(write(tmp_path, row("A1"), "", no_answer("U1")))
    assert [i.id for i in items] == ["A1", "U1"]


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        row(split="test"),
        row(extra="field"),
        row(sources=[]),
        row(expected_answer=None),
        row(key_points=[]),
        row(sources=[{"document": "a.md", "quotes": []}]),
        row(history=[{"role": "system", "content": "x"}]),
        no_answer(why_unanswerable=None),
        no_answer(sources=[{"document": "a.md", "quotes": ["q"]}]),
        no_answer(expected_answer="x"),
    ],
)
def test_a_bad_line_stops_the_run_and_names_the_line(tmp_path: Path, bad: object) -> None:
    with pytest.raises(ValueError, match="line 2 of the dataset"):
        load_golden(write(tmp_path, row("A0"), bad))


def test_a_repeated_id_stops_the_run(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="repeated ids.*A1"):
        load_golden(write(tmp_path, row("A1"), row("A1", question="other?")))


def test_an_empty_dataset_stops_the_run(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty"):
        load_golden(write(tmp_path, ""))


def test_alternative_quotes_become_one_span() -> None:
    spans = item(sources=[{"document": "a.md", "quotes": ["one", "two"]}]).spans
    assert [(s.document, s.quotes) for s in spans] == [("a.md", ("one", "two"))]


def test_check_corpus_names_every_question_whose_source_is_gone() -> None:
    items = [
        item(ident="A1"),
        item(ident="A2", sources=[{"document": "fruit.md", "quotes": ["gone"]}]),
        item(ident="A3", sources=[{"document": "other.md", "quotes": ["fact-1."]}]),
        GoldenItem.model_validate(no_answer()),
    ]
    with pytest.raises(ValueError, match=r"\['A2', 'A3'\]"):
        check_corpus(items, CORPUS)
    check_corpus([items[0], items[3]], CORPUS)


# One question.
def test_scores_at_5_and_10() -> None:
    needed = [
        {"document": "fruit.md", "quotes": ["fact-1."]},
        {"document": "fruit.md", "quotes": ["fact-2."]},
    ]
    retrieved = [chunk("noise"), chunk("fact-1.")] + [chunk("noise")] * 4 + [chunk("fact-2.")]
    score = score_question(item(sources=needed), retrieved, CORPUS, limit=10)
    assert (score.id, score.category, score.language) == ("A1", "lookup", "en")
    assert score.values["hit@5"] == 1.0
    assert score.values["recall@5"] == 0.5
    assert score.values["recall@10"] == 1.0
    assert score.values["precision@5"] == pytest.approx(0.2)
    assert score.values["precision@10"] == pytest.approx(0.2)
    assert score.values["rr@5"] == 0.5
    assert 0 < score.values["ndcg@5"] < score.values["ndcg@10"] < 1
    assert len(score.values) == 10


def test_the_ideal_list_at_10_has_more_places_than_at_5() -> None:
    needed = [{"document": "fruit.md", "quotes": [f"part-{n}."]} for n in range(7)]
    parts = [chunk(f"part-{n}.") for n in range(7)]
    score = score_question(item(sources=needed), parts, parts, limit=10)
    assert score.values["ndcg@5"] == 1.0
    assert score.values["ndcg@10"] == 1.0
    assert score.values["recall@5"] == pytest.approx(5 / 7)
    assert score.values["recall@10"] == 1.0


def test_no_score_at_10_when_only_5_were_asked_for() -> None:
    with pytest.raises(ValueError, match="no score at 10"):
        score_question(item(), [chunk("fact-1.")], CORPUS, limit=5)
    score = score_question(item(), [chunk("fact-1.")], CORPUS, limit=5, ks=(5,))
    assert set(score.values) == {"hit@5", "recall@5", "precision@5", "rr@5", "ndcg@5"}


def test_fewer_results_than_asked_for_are_scored() -> None:
    assert score_question(item(), [], CORPUS, limit=10).values["recall@10"] == 0.0


def test_more_results_than_asked_for_is_a_mistake() -> None:
    with pytest.raises(ValueError, match="more than the 10"):
        score_question(item(), [chunk("noise")] * 11, CORPUS, limit=10)


def test_a_question_without_an_answer_has_no_retrieval_score() -> None:
    with pytest.raises(ValueError, match="has no answer"):
        score_question(GoldenItem.model_validate(no_answer()), [], CORPUS, limit=10)


# Many questions.
def scored(ident: str, recall: float, category: str = "lookup", language: str = "en") -> Any:
    return QuestionScore(ident, category, language, {"recall@5": recall, "rr@5": recall / 2})


def test_summary_has_means_and_counts_for_each_group() -> None:
    groups = summarise(
        [scored("A", 1.0), scored("B", 0.0, "table"), scored("C", 0.5, "table", "hi")]
    )
    assert groups["all"].questions == 3
    assert groups["all"].means == pytest.approx({"recall@5": 0.5, "rr@5": 0.25})
    assert groups["category: table"].questions == 2
    assert groups["category: table"].means["recall@5"] == 0.25
    assert groups["category: lookup"].means["recall@5"] == 1.0
    assert groups["language: hi"].questions == 1
    assert list(groups) == [
        "all",
        "category: lookup",
        "category: table",
        "language: en",
        "language: hi",
    ]


def test_an_empty_run_is_not_summarised() -> None:
    with pytest.raises(ValueError, match="nothing to summarise"):
        summarise([])


def test_different_metrics_are_not_averaged() -> None:
    other = QuestionScore("B", "lookup", "en", {"recall@5": 1.0})
    with pytest.raises(ValueError, match="same metrics"):
        summarise([scored("A", 1.0), other])


def test_compare_lists_better_and_worse() -> None:
    base = [scored("A", 0.0), scored("B", 1.0), scored("C", 0.5), scored("D", 0.5)]
    other = [scored("D", 0.5), scored("C", 1.0), scored("B", 0.0), scored("A", 0.5)]
    result = compare(base, other, "recall@5")
    assert (result.better, result.worse, result.same) == (["A", "C"], ["B"], 1)


@pytest.mark.parametrize(("before", "after"), [(0.1 + 0.2, 0.3), (0.3, 0.1 + 0.2)])
def test_a_rounding_difference_is_not_a_change(before: float, after: float) -> None:
    result = compare([scored("A", before)], [scored("A", after)], "recall@5")
    assert (result.better, result.worse, result.same) == ([], [], 1)


@pytest.mark.parametrize(
    ("base", "other"),
    [
        (["A", "B"], ["A"]),
        (["A"], ["A", "B"]),
        (["A"], ["B"]),
        (["A", "A"], ["A"]),
        (["A"], ["A", "A"]),
    ],
)
def test_compare_needs_the_same_questions(base: list[str], other: list[str]) -> None:
    with pytest.raises(ValueError, match="same questions"):
        compare([scored(i, 1.0) for i in base], [scored(i, 1.0) for i in other], "recall@5")


@pytest.mark.parametrize(
    ("values", "expected"),
    [([7.0], 7.0), (list(range(100, 0, -1)), 95), (list(range(1, 46)), 43), ([1, 9], 9)],
)
def test_p95_is_the_nearest_rank(values: list[float], expected: float) -> None:
    assert p95(values) == expected


def test_p95_of_nothing_is_an_error() -> None:
    with pytest.raises(ValueError, match="no values"):
        p95([])
