"""Turning search results into numbered sources for /ask (Day 12, task 1)."""

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass

from ai_service.schemas.ask import Citation
from ai_service.schemas.search import SearchResultItem

# a document must not be able to close its own <source> block, or open a fake one
_SOURCE_TAG = re.compile(r"<(/?)source\b", re.IGNORECASE)


@dataclass(frozen=True)
class AskContext:
    text: str  # the <source> blocks that go to the model
    citations: list[Citation]  # citations[0] belongs to [1]


def build_context(results: Sequence[SearchResultItem]) -> AskContext:
    blocks: list[str] = []
    citations: list[Citation] = []
    for number, result in enumerate(results, start=1):
        title = str(result.metadata.get("title") or result.heading or "Untitled")
        body = _SOURCE_TAG.sub(r"&lt;\1source", result.text)
        blocks.append(f'<source id="{number}" title="{html.escape(title)}">\n{body}\n</source>')
        citations.append(
            Citation(
                number=number,
                chunk_id=result.id,
                document_id=result.document_id,
                title=title,
                page_start=result.metadata.get("page_start"),
                page_end=result.metadata.get("page_end"),
            )
        )
    return AskContext("\n\n".join(blocks), citations)


def user_message(question: str, context: AskContext) -> str:
    """The sources first and the question last. The rules are in the system prompt."""
    sources = context.text or "No sources were found."
    return f"{sources}\n\nQuestion: {question}"
