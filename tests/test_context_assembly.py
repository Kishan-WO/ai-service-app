"""The budget in /chat and /ask. `count = len` here: one character is one token."""

import uuid

import httpx
import pytest

from ai_service.core.config import Settings, get_settings
from ai_service.schemas.search import SearchResultItem
from ai_service.services import context_assembly
from ai_service.services.context_assembly import (
    LEFT_OUT,
    ContextTooLargeError,
    fit_ask,
    fit_chat,
    fit_tool_results,
)
from ai_service.services.context_budget import Count
from ai_service.services.llm_types import (
    ChatMessage,
    LLMRequest,
    LLMResponse,
    ToolCall,
    Usage,
)
from ai_service.services.tools.builtin import registry
from ai_service.services.tools.loop import run_tool_loop

from .fakes import FakeProvider, FakeRegistry
from .test_chat import send

OLD = [ChatMessage("user", "a" * 100), ChatMessage("assistant", "b" * 100)]
NEW = [ChatMessage("user", "c" * 20), ChatMessage("assistant", "d" * 20)]


@pytest.fixture(autouse=True)
def count_characters(monkeypatch: pytest.MonkeyPatch) -> None:

    def characters(settings: Settings) -> Count:
        return len

    monkeypatch.setattr(context_assembly, "token_count", characters)


def ceiling(tokens: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "CONTEXT_MAX_TOKENS", tokens)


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


def test_with_no_ceiling_nothing_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(0, monkeypatch)
    results = [chunk("x" * 9000)]

    assert fit_chat(get_settings(), base="B", system="B\n\nM", history=OLD, question="q") == (
        "B\n\nM",
        OLD,
    )
    assert fit_ask(get_settings(), system="S", history=OLD, results=results, question="q") == (
        results,
        OLD,
    )


def test_old_turns_are_dropped_and_the_new_ones_stay(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(100, monkeypatch)

    system, history = fit_chat(
        get_settings(), base="B", system="B", history=OLD + NEW, question="q"
    )

    assert (system, history) == ("B", NEW)


def test_history_never_starts_with_an_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(150, monkeypatch)  # the old answer fits, its question does not

    _, history = fit_chat(get_settings(), base="B", system="B", history=OLD + NEW, question="q")

    assert history == NEW


def test_the_memory_block_is_left_out_when_it_does_not_fit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ceiling(50, monkeypatch)
    with_memory = "BASE\n\n" + "m" * 200

    system, _ = fit_chat(get_settings(), base="BASE", system=with_memory, history=[], question="q")

    assert system == "BASE"


def test_a_question_that_cannot_fit_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(10, monkeypatch)

    with pytest.raises(ContextTooLargeError):
        fit_chat(get_settings(), base="B", system="B", history=[], question="q" * 50)


def test_ask_keeps_the_best_chunks_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(260, monkeypatch)
    results = [chunk("first " * 10), chunk("second " * 10), chunk("third " * 10)]

    kept, _ = fit_ask(get_settings(), system="S", history=[], results=results, question="q")

    assert kept == results[: len(kept)]
    assert 0 < len(kept) < 3


def test_ask_fails_when_no_chunk_fits(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(60, monkeypatch)

    with pytest.raises(ContextTooLargeError):
        fit_ask(get_settings(), system="S", history=[], results=[chunk("x" * 500)], question="q")


async def test_the_chat_route_sends_what_fits(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, events = await send(client, auth_headers, "a" * 3000)
    conversation = events[0][1]["conversation_id"]
    base = str(llm.hosted.requests[-1].messages[0].content)
    ceiling(len(base) + 200, monkeypatch)

    response, _ = await send(client, auth_headers, "again", conversation_id=conversation)

    assert response.status_code == 200
    sent = [m.content for m in llm.hosted.requests[-1].messages]
    assert sent == [base, "again"]  # the long old turn was left out


async def test_the_chat_route_says_when_a_message_is_too_long(
    client: httpx.AsyncClient,
    auth_headers: dict[str, str],
    llm: FakeRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ceiling(5, monkeypatch)

    response = await client.post(
        "/api/v1/chat", json={"message": "a long question"}, headers=auth_headers
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "CONTEXT_TOO_LARGE"
    assert llm.hosted.requests == []  # no model call


def with_results(*sizes: int) -> list[ChatMessage]:
    """A question, then one tool call and its result for each size."""
    messages = [ChatMessage("user", "q")]
    for n, size in enumerate(sizes):
        messages.append(ChatMessage("assistant", "", tool_calls=(ToolCall(f"c{n}", "t", {}),)))
        messages.append(ChatMessage("tool", str(n) * size, tool_call_id=f"c{n}"))
    return messages


def test_without_a_ceiling_tool_results_are_not_touched(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(0, monkeypatch)

    assert fit_tool_results(get_settings(), []) is None


def test_the_newest_tool_result_is_kept_first(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(900, monkeypatch)
    fit = fit_tool_results(get_settings(), [])
    assert fit

    fitted = fit(with_results(400, 400))

    old, new = (m for m in fitted if m.role == "tool")
    assert new.content == "1" * 400
    assert old.content != "0" * 400  # shortened, or replaced by the note
    assert [m.tool_call_id for m in fitted if m.role == "tool"] == ["c0", "c1"]


def test_a_long_tool_result_is_shortened(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(600, monkeypatch)
    fit = fit_tool_results(get_settings(), [])
    assert fit

    fitted = fit(with_results(5000))

    assert "[cut: " in fitted[-1].content
    assert sum(len(m.content) for m in fitted) < 600


def test_with_no_room_the_result_becomes_a_note(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(20, monkeypatch)
    fit = fit_tool_results(get_settings(), [])
    assert fit

    assert fit(with_results(5000))[-1].content == LEFT_OUT


async def test_the_tool_loop_sends_the_shortened_result(monkeypatch: pytest.MonkeyPatch) -> None:
    ceiling(900, monkeypatch)
    call = ToolCall("c1", "get_current_time", {})
    model = FakeProvider(
        tool_replies=[
            LLMResponse("", "tool_calls", Usage(1, 1), "m", "hosted", tool_calls=(call,)),
            LLMResponse("done", "stop", Usage(1, 1), "m", "hosted"),
        ]
    )
    seen: list[list[ChatMessage]] = []

    def fit(messages: list[ChatMessage]) -> list[ChatMessage]:
        seen.append(messages)
        return [ChatMessage("user", "fitted")]

    await run_tool_loop(
        model, LLMRequest([ChatMessage("user", "q")]), registry, None, max_rounds=2, fit=fit
    )

    assert [r.messages for r in model.generated] == [[ChatMessage("user", "fitted")]] * 2
    assert seen[1][-1].role == "tool"  # the full result is kept for the next round


def test_history_leaves_room_for_tool_results(monkeypatch: pytest.MonkeyPatch) -> None:
    # all the history fits under 300 by itself, but not beside the room kept for results
    ceiling(300, monkeypatch)

    _, without = fit_chat(get_settings(), base="B", system="B", history=OLD + NEW, question="q")
    _, with_tools = fit_chat(
        get_settings(), base="B", system="B", history=OLD + NEW, question="q", tools=[{"a": 1}]
    )

    assert without == OLD + NEW
    assert with_tools == NEW
