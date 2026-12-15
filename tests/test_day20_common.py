"""The pure parts of the Day 20 experiment runner. No database and no model."""

import importlib.util
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

from ai_service.schemas.search import SearchResultItem

PATH = Path(__file__).resolve().parents[1] / "scripts" / "day20_common.py"


@pytest.fixture(scope="module")
def runner() -> Any:
    """The script, loaded as a module."""
    spec = importlib.util.spec_from_file_location("day20_common", PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["day20_common"] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


def chunk(text: str) -> SearchResultItem:
    return SearchResultItem(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        chunk_index=0,
        heading="h",
        text=text,
        score=1.0,
        metadata={},
    )


def test_only_development_questions_are_used(runner: Any) -> None:
    items = runner.questions()

    assert len(items) > 30
    assert {(i.split, i.answerable, bool(i.history)) for i in items} == {("dev", True, False)}


def test_the_earlier_turns_never_hold_the_current_question(runner: Any) -> None:
    items = runner.questions()

    history = runner.pressure_history(items, items[0].id, 10)

    assert len(history) == 20
    assert [m.role for m in history[:2]] == ["user", "assistant"]
    assert items[0].question not in [m.content for m in history]
    assert history == runner.pressure_history(items, items[0].id, 10)  # the same every time


def test_without_a_ceiling_everything_is_sent(runner: Any) -> None:
    results = [chunk("first"), chunk("second")]

    built = runner.assemble("why?", results, runner.Variant("all"), history=(), count=len)

    assert (built.chunks, built.history_messages) == (2, 0)
    assert not built.dropped
    assert "first" in built.messages[-1].content and "why?" in built.messages[-1].content
    assert built.tools == ()


def test_a_ceiling_leaves_things_out_and_says_what(runner: Any) -> None:
    items = runner.questions()
    history = runner.pressure_history(items, items[0].id, 10)
    results = [chunk("x " * 600) for _ in range(20)]
    variant = runner.Variant("tight", ceiling=9000, memory=True, tools=True)

    built = runner.assemble("why?", results, variant, history=history, count=len)

    assert built.tokens <= 9000
    assert built.chunks < 20
    assert built.dropped
    assert built.tools  # the schemas always go
    assert "<memories>" in built.messages[0].content


def test_a_failed_row_is_sent_again_and_a_done_one_is_not(runner: Any) -> None:
    items = runner.questions()[:2]
    variants = [runner.Variant("a")]
    rows = {f"{items[0].id}:a": {"verdict": "pass"}, f"{items[1].id}:a": {"status": "error"}}

    todo = runner.missing(items, variants, rows)

    assert [(item.id, variant.name) for item, variant in todo] == [(items[1].id, "a")]


def test_the_summary_counts_only_judged_rows(runner: Any) -> None:
    row = {"context_tokens": 10, "tokens_in": 12, "cost_usd": "0.001", "ms": 2000}
    rows = [
        row | {"verdict": "pass", "dropped": [["chunk:3", "over_share"]]},
        row | {"verdict": "fail", "dropped": []},
        {"status": "error"},
    ]

    line = runner.summary(rows)

    assert "correct 1/2" in line
    assert "dropped: chunk 1" in line