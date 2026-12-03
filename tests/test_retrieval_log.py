"""The line each search logs: which search found the final top chunk (Day 13, task 6)."""

import json
import logging
import uuid
from collections.abc import Sequence
from typing import Any, cast

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from ai_service.core.logging import JSONFormatter
from ai_service.services import retrieval as module
from ai_service.services.hybrid_search import HybridHit
from ai_service.services.rerank import Ranked, Reranker
from ai_service.services.retrieval import FoundBy, Wording
from ai_service.services.vector_store import VectorStore

from .fakes import FakeProvider
from .test_ask_api import Sessions, events_of, model  # noqa: F401 (model is a fixture)
from .test_rerank_routes import (  # noqa: F401 (network and server are fixtures)
    ASK,
    SEARCH,
    FakeNetwork,
    add_facts,
    network,
    server,
)
from .test_retrieval import TENANT, result, settings

LOGGER = "ai_service.retrieval"
SEARCH_FIELDS = {
    "search_mode",
    "wordings_searched",
    "reranked",
    "found_by",
}
CHUNK_FIELDS = {
    "chunk_id",
    "vector_rank",
    "keyword_rank",
    "wordings_with_chunk",
    "rank_before_rerank",
}
ALWAYS = {"timestamp", "level", "logger", "message"}


class Searches:
    """What each wording finds, chosen by the first number of its vector.

    vector: chunk numbers, best first. hybrid: (chunk number, vector rank, keyword rank).
    """

    def __init__(self) -> None:
        self.vector: dict[float, list[int]] = {}
        self.hybrid: dict[float, list[tuple[int, int | None, int | None]]] = {}
        self.rerank_fails = False

    async def commit(self) -> None:
        pass

    async def search(self, **arguments: Any) -> list[Any]:
        return [result(n) for n in self.vector.get(arguments["query_vector"][0], [])]

    async def hybrid_search(self, session: Any, store: Any, **arguments: Any) -> list[HybridHit]:
        found = self.hybrid.get(arguments["query_vector"][0], [])
        return [HybridHit(result(n), vector, keyword) for n, vector, keyword in found]

    async def rank(self, question: str, texts: Sequence[str], *, top_n: int) -> list[Ranked]:
        """The last candidate first."""
        if self.rerank_fails:
            raise RuntimeError("down")
        return [Ranked(len(texts) - 1 - n, 0.9 - n / 100) for n in range(top_n)]


@pytest.fixture
def searches(monkeypatch: pytest.MonkeyPatch) -> Searches:
    made = Searches()
    monkeypatch.setattr(module, "hybrid_search", made.hybrid_search)
    return made


@pytest.fixture
def lines(caplog: pytest.LogCaptureFixture) -> Any:
    """lines() gives the retrieval lines as they are printed: parsed JSON."""
    caplog.set_level(logging.INFO, logger=LOGGER)

    def read() -> list[dict[str, Any]]:
        return [json.loads(JSONFormatter().format(r)) for r in caplog.records if r.name == LOGGER]

    return read


async def find(
    searches: Searches,
    *,
    hybrid: bool,
    wordings: int = 1,
    reranking: bool = False,
    limit: int = 5,
    **more: Any,
) -> list[Any]:
    return await module.find_chunks(
        cast(AsyncSession, searches),
        cast(VectorStore, searches),
        cast(Reranker, searches) if reranking else None,
        settings(),
        tenant_id=TENANT,
        question="SECRET-QUESTION",
        query_vector=[1.0],
        limit=limit,
        hybrid=hybrid,
        other_wordings=[Wording(f"SECRET-{n}", [float(n)]) for n in range(2, wordings + 1)],
        **more,
    )


def test_found_by_keeps_the_best_position_of_each_search() -> None:
    found = FoundBy()
    found.note(0, 7, None)
    found.note(1, 3, 9)
    found.note(2, 5, 2)
    found.note(2, 6, 8)  # later and worse: the best ones stay
    found.note(2, None, None)

    assert (found.vector_rank, found.keyword_rank, found.wordings) == (3, 2, {0, 1, 2})
    assert found.stage == "both"


@pytest.mark.parametrize(
    ("vector_rank", "keyword_rank", "stage"),
    [(4, None, "vector"), (None, 4, "keyword"), (1, 1, "both")],
)
async def test_hybrid_says_which_search_found_the_top_chunk(
    searches: Searches,
    lines: Any,
    vector_rank: int | None,
    keyword_rank: int | None,
    stage: str,
) -> None:
    searches.hybrid[1.0] = [(5, vector_rank, keyword_rank), (6, 1, 1)]

    await find(searches, hybrid=True)

    [line] = lines()
    assert line["found_by"] == stage
    assert (line["vector_rank"], line["keyword_rank"]) == (vector_rank, keyword_rank)
    assert line["chunk_id"] == str(uuid.UUID(int=5))
    assert (line["search_mode"], line["wordings_searched"]) == ("hybrid", 1)
    assert (line["reranked"], line["rank_before_rerank"], line["wordings_with_chunk"]) == (
        False,
        1,
        1,
    )


async def test_one_wording_can_find_it_by_meaning_and_another_by_words(
    searches: Searches, lines: Any
) -> None:
    searches.hybrid[1.0] = [(5, 2, None)]
    searches.hybrid[2.0] = [(5, None, 3)]
    searches.hybrid[3.0] = [(6, 1, None)]

    await find(searches, hybrid=True, wordings=3)

    [line] = lines()
    assert line["chunk_id"] == str(uuid.UUID(int=5))  # in two lists, so RRF puts it first
    assert (line["found_by"], line["vector_rank"], line["keyword_rank"]) == ("both", 2, 3)
    assert (line["wordings_searched"], line["wordings_with_chunk"]) == (3, 2)


async def test_vector_search_logs_the_best_place_over_the_wordings(
    searches: Searches, lines: Any
) -> None:
    searches.vector[1.0] = [8, 7, 5]  # 5 is third here
    searches.vector[2.0] = [5, 9]  # and first here
    searches.vector[3.0] = [4, 5]

    await find(searches, hybrid=False, wordings=3)

    [line] = lines()
    assert line["chunk_id"] == str(uuid.UUID(int=5))
    assert (line["search_mode"], line["found_by"]) == ("vector", "vector")
    assert (line["vector_rank"], line["keyword_rank"], line["wordings_with_chunk"]) == (1, None, 3)


@pytest.mark.parametrize(
    ("fails", "top", "reranked", "before"), [(False, 3, True, 3), (True, 1, False, 1)]
)
async def test_the_line_is_about_the_top_chunk_after_reranking(
    searches: Searches, lines: Any, fails: bool, top: int, reranked: bool, before: int
) -> None:
    searches.vector[1.0] = [1, 2, 3]
    searches.rerank_fails = fails

    found = await find(searches, hybrid=False, reranking=True, limit=2)

    [line] = lines()
    assert found[0].chunk_index == top
    assert line["chunk_id"] == str(uuid.UUID(int=top))
    assert (line["reranked"], line["rank_before_rerank"], line["vector_rank"]) == (
        reranked,
        before,
        before,
    )


@pytest.mark.parametrize("hybrid", [False, True])
async def test_a_search_that_finds_nothing_is_logged_as_none(
    searches: Searches, lines: Any, hybrid: bool
) -> None:
    assert await find(searches, hybrid=hybrid, wordings=2) == []

    [line] = lines()
    assert set(line) == ALWAYS | SEARCH_FIELDS
    assert (line["found_by"], line["wordings_searched"]) == ("none", 2)


async def test_the_printed_line_has_exactly_these_fields_and_no_text(
    searches: Searches, lines: Any
) -> None:
    searches.hybrid[1.0] = [(5, 1, 2)]
    who = {"request_id": "r", "tenant_id": "t", "user_id": "u", "feature": "search"}

    await find(searches, hybrid=True, log_context=who)

    [line] = lines()
    assert set(line) == ALWAYS | SEARCH_FIELDS | CHUNK_FIELDS | set(who)
    assert {name: line[name] for name in who} == who
    printed = json.dumps(line)
    assert "SECRET" not in printed and "text 5" not in printed


@pytest.mark.parametrize(("url", "feature"), [(SEARCH, "search"), (ASK, "ask")])
async def test_each_route_logs_one_line_that_says_who_asked(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    model: FakeProvider,  # noqa: F811
    network: FakeNetwork,  # noqa: F811
    server: Any,  # noqa: F811
    session_factory: Sessions,
    caplog: pytest.LogCaptureFixture,
    lines: Any,
    url: str,
    feature: str,
) -> None:
    await add_facts(client, auth_headers, session_factory)
    model.texts = ("Yes [1].",)
    caplog.set_level(logging.INFO, logger="ai_service.request")
    caplog.clear()
    field = "query" if url == SEARCH else "question"

    response = await client.post(url, headers=auth_headers, json={field: "SECRET-QUESTION"})

    assert response.status_code == 200, response.text
    if url == ASK:
        assert events_of(response)[-1][0] == "done"
    [line] = lines()
    # the same ids as the line the app writes for the request itself
    [request] = [r for r in caplog.records if r.name == "ai_service.request"]
    for name in ("request_id", "tenant_id", "user_id"):
        assert line[name] == getattr(request, name), name
        assert line[name], name
    assert line["feature"] == feature
    assert line["found_by"] == "vector"
    printed = json.dumps(line)
    assert "SECRET" not in printed and "fact " not in printed
