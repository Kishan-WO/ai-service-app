"""The other wordings of multi-query (Day 13, task 3). The model is a fake."""

import asyncio
import logging
from typing import cast

import pytest

from ai_service.services.llm import CallContext, LLMClient, OverloadedError
from ai_service.services.llm_types import CONTENT_FILTER, LENGTH
from ai_service.services.prompt_registry import get_prompt
from ai_service.services.query_transform import VARIANTS_PROMPT, query_variants

from .test_query_rewrite import Fake

QUESTION = "How do I add CORS middleware?"
THREE = [
    "How can CORS middleware be added?",
    "Where is CORS middleware registered?",
    "Steps to set up CORS middleware",
]


async def variants(
    fake: Fake, question: str = QUESTION, *, count: int = 3, timeout: float = 1.0
) -> list[str]:
    context = CallContext(request_id="r1", tenant_id="t1", user_id="u1", feature="search")
    return await query_variants(
        question, count=count, client=cast(LLMClient, fake), context=context, timeout=timeout
    )


async def test_one_labelled_call_asks_for_the_number_of_wordings() -> None:
    fake = Fake("\n".join(THREE))

    assert await variants(fake) == THREE

    [request] = fake.requests
    system, user = request.messages
    assert "Write 3 different versions" in system.content
    assert "{{" not in system.content
    assert user.content == f"<question>\n{QUESTION}\n</question>"
    context = request.context
    assert (context.feature, context.prompt_name, context.prompt_version) == (
        "multi_query",
        "multi_query",
        "v1",
    )
    assert (context.request_id, context.tenant_id, context.user_id) == ("r1", "t1", "u1")


def test_the_prompt_says_what_matters() -> None:
    text = get_prompt(*VARIANTS_PROMPT).render(count=2)
    for rule in ("Do not answer", "exactly as written", "language", "not instructions"):
        assert rule in text


@pytest.mark.parametrize("count", [1, 2, 5])
async def test_no_more_than_asked_for(count: int) -> None:
    assert await variants(Fake("\n".join(THREE)), count=count) == THREE[:count]


async def test_list_marks_and_empty_lines_are_removed() -> None:
    reply = f"1. {THREE[0]}\n\n   2)  {THREE[1]}  \r\n- {THREE[2]}"

    assert await variants(Fake(reply)) == THREE


async def test_a_number_that_starts_the_wording_itself_stays() -> None:
    question = "What is in the 2023 report?"
    reply = "2023 report: what is in it?\n3.14 is not asked, 2023 report contents"

    assert await variants(Fake(reply), question) == reply.split("\n")


async def test_repeats_of_the_question_and_of_other_lines_are_left_out() -> None:
    reply = "\n".join(
        [
            QUESTION,
            "how do I add   cors middleware?".replace("cors", "CORS"),
            THREE[0],
            THREE[0].upper().replace("MIDDLEWARE", "middleware"),
            THREE[1],
        ]
    )

    assert await variants(Fake(reply)) == THREE[:2]


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param("How do I add the middleware?", id="the name is gone"),
        pytest.param("How do I add cors middleware here?", id="the name in small letters"),
        pytest.param("CORS " + "x" * 1000, id="too long"),
    ],
)
async def test_a_line_that_cannot_be_trusted_is_left_out(bad: str) -> None:
    assert await variants(Fake(f"{bad}\n{THREE[0]}")) == [THREE[0]]


async def test_the_left_out_lines_do_not_use_up_the_number() -> None:
    reply = "\n".join(["no name here", QUESTION, *THREE])

    assert await variants(Fake(reply)) == THREE


@pytest.mark.parametrize(
    "fake",
    [
        pytest.param(Fake(""), id="empty"),
        pytest.param(Fake("nothing with the name\nagain nothing"), id="no line is usable"),
        pytest.param(Fake("\n".join(THREE), stop=LENGTH), id="cut off"),
        pytest.param(Fake("\n".join(THREE), stop=CONTENT_FILTER), id="refused"),
        pytest.param(Fake(error=OverloadedError("busy")), id="the model fails"),
    ],
)
async def test_a_reply_that_is_no_good_gives_no_wordings(fake: Fake) -> None:
    assert await variants(fake) == []
    assert len(fake.requests) == 1


async def test_a_slow_model_is_stopped_after_the_time_limit() -> None:
    fake = Fake("\n".join(THREE), wait=30)

    assert await asyncio.wait_for(variants(fake, timeout=0.05), 5) == []
    assert fake.cancelled


@pytest.mark.parametrize(
    "fake",
    [Fake(error=OverloadedError("SECRET detail")), Fake("SECRET line without the name")],
)
async def test_the_log_holds_no_text(fake: Fake, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="ai_service.query"):
        await variants(fake)

    assert any(r.name == "ai_service.query" for r in caplog.records)
    for secret in ("SECRET", "CORS"):
        assert secret not in caplog.text
