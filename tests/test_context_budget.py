"""The budget is tested with `count = len`: one character is one token."""

import logging

import pytest

from ai_service.services.context_budget import (
    STRATEGIES,
    ContextBudgetError,
    Item,
    Kind,
    Packed,
    pack,
)

ONLY_CHUNKS: dict[Kind, float] = {"chunk": 1.0}
HALF_AND_HALF: dict[Kind, float] = {"chunk": 0.5, "history": 0.5}


def item(key: str, kind: Kind, size: int, rank: int = 0) -> Item:
    return Item(key, kind, "x" * size, rank)


def fit(items: list[Item], ceiling: int, shares: dict[Kind, float]) -> Packed:
    return pack(items, ceiling=ceiling, shares=shares, count=len)


def keys(packed: Packed) -> list[str]:
    return [i.key for i in packed.items]


def test_the_required_items_are_always_kept() -> None:
    items = [item("system", "system", 40), item("q", "question", 10), item("c", "chunk", 10)]

    packed = fit(items, 50, {})

    assert keys(packed) == ["system", "q"]


def test_required_items_over_the_ceiling_are_an_error() -> None:
    with pytest.raises(ContextBudgetError):
        fit([item("system", "system", 40), item("tools", "tools", 40)], 50, {})


def test_the_order_given_is_kept() -> None:
    items = [item("h", "history", 5), item("c2", "chunk", 5, rank=1), item("c1", "chunk", 5)]

    assert keys(fit(items, 100, HALF_AND_HALF)) == ["h", "c2", "c1"]


def test_when_everything_competes_each_kind_gets_its_share() -> None:
    chunks = [item(f"c{n}", "chunk", 25, rank=n) for n in range(4)]
    history = [item(f"h{n}", "history", 25, rank=n) for n in range(4)]

    packed = fit(chunks + history, 100, HALF_AND_HALF)

    assert keys(packed) == ["c0", "c1", "h0", "h1"]
    assert packed.tokens == 100


def test_room_one_kind_does_not_use_goes_to_another() -> None:
    chunks = [item(f"c{n}", "chunk", 25, rank=n) for n in range(4)]

    assert keys(fit(chunks, 100, HALF_AND_HALF)) == ["c0", "c1", "c2", "c3"]


def test_the_best_ranked_items_are_kept() -> None:
    items = [item("worst", "chunk", 30, rank=2), item("best", "chunk", 30, rank=0)]

    assert keys(fit(items, 30, ONLY_CHUNKS)) == ["best"]


def test_history_has_no_holes() -> None:
    # the second newest turn is too big, so the older small one goes too
    history = [
        item("newest", "history", 10, rank=0),
        item("big", "history", 90, rank=1),
        item("old", "history", 10, rank=2),
    ]

    packed = fit(history, 50, {"history": 1.0})

    assert keys(packed) == ["newest"]
    assert [d.key for d in packed.dropped] == ["big", "old"]


def test_a_long_tool_output_is_shortened() -> None:
    packed = fit([item("t", "tool_output", 1000)], 300, {"tool_output": 1.0})

    [kept] = packed.items
    assert "[cut: " in kept.text
    assert packed.tokens == len(kept.text) <= 300
    assert [(d.key, d.reason) for d in packed.dropped] == [("t", "shortened")]
    assert packed.dropped[0].tokens == 1000 - len(kept.text)


def test_a_tool_output_with_too_little_room_is_dropped() -> None:
    packed = fit([item("t", "tool_output", 1000)], 50, {"tool_output": 1.0})

    assert packed.items == []
    assert [d.reason for d in packed.dropped] == ["over_ceiling"]


def test_every_dropped_item_is_reported_with_a_reason() -> None:
    items = [item("a", "chunk", 60, rank=0), item("b", "chunk", 60, rank=1)]

    packed = fit(items, 100, ONLY_CHUNKS)

    assert [(d.key, d.tokens, d.reason) for d in packed.dropped] == [("b", 60, "over_share")]


@pytest.mark.parametrize("name", list(STRATEGIES))
@pytest.mark.parametrize("ceiling", [120, 500, 2000])
def test_the_total_is_never_above_the_ceiling(name: str, ceiling: int) -> None:
    kinds: list[Kind] = ["memory", "history", "chunk", "tool_output"]
    items = [item("system", "system", 100)]
    items += [item(f"{kind}{n}", kind, 70 + n * 30, rank=n) for kind in kinds for n in range(5)]

    packed = fit(items, ceiling, STRATEGIES[name])

    assert packed.tokens == sum(len(i.text) for i in packed.items) <= ceiling
    assert len(packed.items) + sum(d.reason != "shortened" for d in packed.dropped) == len(items)


def test_no_items_is_fine() -> None:
    assert fit([], 100, ONLY_CHUNKS) == Packed([], [], 0, 100)


def test_shares_over_one_are_refused() -> None:
    with pytest.raises(ValueError):
        fit([], 100, {"chunk": 0.8, "history": 0.8})


def test_the_strategies_use_the_whole_room() -> None:
    for shares in STRATEGIES.values():
        assert sum(shares.values()) == pytest.approx(1.0)


def test_the_log_names_the_item_and_never_its_text(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="ai_service.context")

    fit([Item("chunk:7", "chunk", "a secret sentence")], 5, ONLY_CHUNKS)

    assert "chunk:7" in caplog.text
    assert "secret" not in caplog.text