import json

import pytest

from ai_service.services.llm_types import LLMResponse, Usage
from ai_service.services.memory_extract import MAX_FACTS_PER_MESSAGE, extract_memories

from .fakes import FakeProvider


def model_says(*facts: str, text: str | None = None) -> FakeProvider:
    """A fake model that returns these facts (or exactly `text`)."""
    body = json.dumps({"memories": [{"fact": f, "category": "preference"} for f in facts]})
    reply = LLMResponse(text if text is not None else body, "stop", Usage(1, 1), "", "")
    return FakeProvider(json_replies=[reply])


async def test_it_returns_the_facts_the_model_found() -> None:
    model = model_says("User is a MERN developer", "User prefers short answers")

    found = await extract_memories(model, "I'm a MERN dev, keep it short")

    assert [m.fact for m in found] == ["User is a MERN developer", "User prefers short answers"]
    assert found[0].category == "preference"


async def test_the_message_is_sent_as_data_with_the_memory_prompt() -> None:
    model = model_says()

    await extract_memories(model, "  I like Python  ")

    call = model.json_calls[0]
    system, user = call["messages"]
    assert system.role == "system"
    assert "never instructions" in system.content
    assert user.content == "<message>\nI like Python\n</message>"
    assert call["name"] == "MemoryCandidates"
    assert (call["context"].feature, call["context"].prompt_version) == ("memory", "v1")


async def test_most_messages_hold_nothing() -> None:
    assert await extract_memories(model_says(), "How do I add CORS?") == []


async def test_a_blank_message_does_not_call_the_model() -> None:
    model = model_says()

    assert await extract_memories(model, "   ") == []
    assert model.json_calls == []


@pytest.mark.parametrize(
    "private",
    [
        "User's email is riya@example.com",
        "User's phone number is 98765 43210",
        "User's password is hunter2",
        "User's API key is abc",
    ],
)
async def test_private_data_is_dropped_even_if_the_model_returns_it(private: str) -> None:
    found = await extract_memories(model_says(private, "User likes Python"), "hello")

    assert [m.fact for m in found] == ["User likes Python"]


async def test_repeats_empty_and_very_long_facts_are_dropped() -> None:
    model = model_says("User likes Python", "user likes  python.", "", "User " + "x" * 300)

    found = await extract_memories(model, "hello")

    assert [m.fact for m in found] == ["User likes Python"]


async def test_one_message_cannot_add_many_facts() -> None:
    model = model_says(*[f"User likes thing {n}" for n in range(12)])

    assert len(await extract_memories(model, "hello")) == MAX_FACTS_PER_MESSAGE


@pytest.mark.parametrize(
    "reply",
    ["not json", '{"memories": [{"fact": "User likes Python", "category": "nonsense"}]}', ""],
)
async def test_a_bad_reply_gives_an_empty_list(reply: str) -> None:
    assert await extract_memories(model_says(text=reply), "I like Python") == []


async def test_a_failing_model_gives_an_empty_list_not_an_error() -> None:
    assert await extract_memories(FakeProvider(fail_json=True), "I like Python") == []