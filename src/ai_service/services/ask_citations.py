"""Checking the [n] markers of an answer against the sources that were sent (Day 12, task 2)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ai_service.schemas.ask import Citation

# code is not searched for citations: "items[0]" in a code sample is not one
_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.DOTALL)
# [1], and also [1, 2]. At most 3 digits, so a year such as [2024] is not a citation
_MARKER = re.compile(r"\[\s*(\d{1,3}(?:\s*,\s*\d{1,3})*)\s*\]")


@dataclass(frozen=True)
class CitationCheck:
    cited: list[Citation]  # the sources the answer really cites, by number
    invalid: list[int]  # cited numbers that no source has


def cited_numbers(answer: str) -> list[int]:
    """Every number cited outside code: each once, smallest first."""
    text = _CODE.sub(" ", answer)
    return sorted({int(n) for group in _MARKER.findall(text) for n in group.split(",")})


def check_citations(answer: str, citations: Sequence[Citation]) -> CitationCheck:
    by_number = {citation.number: citation for citation in citations}
    numbers = cited_numbers(answer)
    return CitationCheck(
        cited=[by_number[n] for n in numbers if n in by_number],
        invalid=[n for n in numbers if n not in by_number],
    )
