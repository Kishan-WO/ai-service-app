"""The context budget: what goes into one model call, and what is left out (Day 20).

Everything that wants a place in the request is an `Item`. `pack` keeps what fits under a
token ceiling:

    1. the system prompt, the question and the tool schemas are always kept
    2. the room left is split between the other kinds by the strategy's shares
    3. room one kind did not use is offered to the others
    4. a tool output that does not fit is shortened before it is dropped

Every item that is dropped or shortened is reported and logged, never its text.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

logger = logging.getLogger("ai_service.context")

Kind = Literal["system", "question", "tools", "memory", "history", "chunk", "tool_output"]
Reason = Literal["over_share", "over_ceiling", "shortened"]
Count = Callable[[str], int]

ALWAYS_KEPT: tuple[Kind, ...] = ("system", "question", "tools")
# who is offered the unused room first
REUSE_ORDER: tuple[Kind, ...] = ("memory", "chunk", "tool_output", "history")
MIN_SHORTENED_CHARACTERS = 100  # a shorter piece of a tool output says nothing

STRATEGIES: dict[str, dict[Kind, float]] = {
    "retrieval_heavy": {"chunk": 0.70, "history": 0.15, "memory": 0.05, "tool_output": 0.10},
    "history_heavy": {"chunk": 0.25, "history": 0.60, "memory": 0.05, "tool_output": 0.10},
    "balanced": {"chunk": 0.45, "history": 0.35, "memory": 0.10, "tool_output": 0.10},
}


class ContextBudgetError(Exception):
    """What must always be sent is already bigger than the ceiling."""


@dataclass(frozen=True)
class Item:
    key: str  # a name for the log, such as "chunk:3"; never text of a user or a document
    kind: Kind
    text: str
    rank: int = 0  # lower is kept first inside its kind (best chunk, newest history = 0)


@dataclass(frozen=True)
class Dropped:
    key: str
    kind: Kind
    tokens: int  # how many tokens were left out
    reason: Reason  # over_ceiling: it could never fit; over_share: there was no room for it


@dataclass(frozen=True)
class Packed:
    items: list[Item]  # what is kept, in the order it was given
    dropped: list[Dropped]
    tokens: int
    ceiling: int


def pack(
    items: Sequence[Item],
    *,
    ceiling: int,
    shares: Mapping[Kind, float],
    count: Count,
) -> Packed:
    """Choose what goes into the request. `count` gives the tokens of a text."""
    if sum(shares.values()) > 1.000001:
        raise ValueError("the shares add up to more than 1")
    sizes = [count(item.text) for item in items]
    kept: dict[int, Item] = {i: item for i, item in enumerate(items) if item.kind in ALWAYS_KEPT}
    used = sum(sizes[i] for i in kept)
    if used > ceiling:
        raise ContextBudgetError(f"{used} tokens must be sent, the ceiling is {ceiling}")
    available = ceiling - used
    waiting: dict[Kind, list[int]] = {
        kind: sorted(
            (i for i, item in enumerate(items) if item.kind == kind), key=lambda i: items[i].rank
        )
        for kind in REUSE_ORDER
    }
    cut: list[Dropped] = []

    # first round: each kind fills its own share
    for kind in REUSE_ORDER:
        room = int(available * shares.get(kind, 0.0))
        for i in list(waiting[kind]):
            if sizes[i] <= room:
                kept[i] = items[i]
                room -= sizes[i]
                used += sizes[i]
                waiting[kind].remove(i)
            elif kind == "history":
                break  # no holes: an older turn never stays when a newer one is gone

    # second round: what was not used goes to whoever still waits
    for kind in REUSE_ORDER:
        for i in list(waiting[kind]):
            room = ceiling - used
            if sizes[i] <= room:
                kept[i] = items[i]
                used += sizes[i]
                waiting[kind].remove(i)
            elif kind == "tool_output" and (short := _shorten(items[i].text, room, count)):
                kept[i] = replace(items[i], text=short)
                size = count(short)
                used += size
                waiting[kind].remove(i)
                cut.append(Dropped(items[i].key, kind, sizes[i] - size, "shortened"))
            elif kind == "history":
                break

    for kind in REUSE_ORDER:
        for i in waiting[kind]:
            reason: Reason = "over_ceiling" if sizes[i] > available else "over_share"
            cut.append(Dropped(items[i].key, kind, sizes[i], reason))

    for gone in cut:
        logger.info("context: %s (%s) %s, %d tokens", gone.key, gone.kind, gone.reason, gone.tokens)
    return Packed([kept[i] for i in sorted(kept)], cut, used, ceiling)


def _shorten(text: str, room: int, count: Count) -> str | None:
    """The longest start of `text` that fits `room` tokens with a note, or None."""

    def cut_at(length: int) -> str:
        return f"{text[:length]} [cut: {len(text) - length} more characters]"

    low, high = 0, len(text)
    while low < high:  # binary search for the longest start that fits
        middle = (low + high + 1) // 2
        if count(cut_at(middle)) <= room:
            low = middle
        else:
            high = middle - 1
    return cut_at(low) if low >= MIN_SHORTENED_CHARACTERS else None