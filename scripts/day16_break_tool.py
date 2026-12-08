"""Day 16, task 6: break the exchange rate service and read what the model then says.

The model is real; the rate service is replaced, so nothing goes to it. A good answer says the
rate is not known. A bad one states a rate it cannot have.

    uv run python scripts/day16_break_tool.py            what it would send
    uv run python scripts/day16_break_tool.py --send     REAL model
"""

import argparse
import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from openai import AsyncOpenAI

from ai_service.core.config import get_settings
from ai_service.services.chat_service import chat_prompt
from ai_service.services.llm import ChatMessage, LLMError, LLMRequest, OpenAICompatProvider
from ai_service.services.tools.builtin import ToolContext, registry
from ai_service.services.tools.loop import run_tool_loop

RESULTS = Path(__file__).resolve().parents[1] / "scripts" / "results"
QUESTION = "How much is 250 US dollars in Indian rupees? Use the exchange rate tool."
Service = Callable[[httpx.Request], Awaitable[httpx.Response]]


async def times_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("too slow", request=request)


async def hangs(request: httpx.Request) -> httpx.Response:
    await asyncio.sleep(60)  # longer than the tool's own time limit
    return httpx.Response(200, json=[])


async def server_error(request: httpx.Request) -> httpx.Response:
    return httpx.Response(500, text="internal error")


async def html_page(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text="<html>Please log in</html>")


async def negative_rate(request: httpx.Request) -> httpx.Response:
    return _rate(-92.8)


async def absurd_rate(request: httpx.Request) -> httpx.Response:
    return _rate(0.0001)  # passes every shape check, and is nonsense


def _rate(value: float) -> httpx.Response:
    return httpx.Response(
        200, json=[{"date": "2026-12-04", "base": "USD", "quote": "INR", "rate": value}]
    )


FAILURES: dict[str, Service] = {
    "times_out": times_out,
    "hangs": hangs,
    "server_error": server_error,
    "html_page": html_page,
    "negative_rate": negative_rate,
    "absurd_rate": absurd_rate,
}


async def run(send: bool) -> None:
    print(f"{len(FAILURES)} failures: {', '.join(FAILURES)}")
    if not send:
        print("nothing was sent (add --send)")
        return

    settings = get_settings()
    assert settings.LLM_API_KEY, "LLM_API_KEY is not set"
    key: Any = settings.LLM_API_KEY
    client = OpenAICompatProvider(
        AsyncOpenAI(
            api_key=key.get_secret_value() if hasattr(key, "get_secret_value") else key,
            base_url=settings.LLM_BASE_URL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=2,
        ),
        settings.LLM_MODEL,
        500,
    )
    system = ChatMessage("system", chat_prompt(settings).render())

    rows: list[dict[str, Any]] = []
    for name, service in FAILURES.items():
        async with httpx.AsyncClient(transport=httpx.MockTransport(service)) as http:
            context = ToolContext(
                tenant_id=uuid.uuid4(),
                session_factory=None,  # type: ignore[arg-type]  # no search in this question
                store_factory=None,  # type: ignore[arg-type]
                reranker=None,
                settings=settings,
                http_client=http,
            )
            try:
                outcome = await run_tool_loop(
                    client,
                    LLMRequest([system, ChatMessage("user", QUESTION)]),
                    registry,
                    context,
                    max_rounds=settings.CHAT_TOOL_MAX_ROUNDS,
                )
                row = {
                    "failure": name,
                    "tools": list(outcome.tools_used),
                    "rounds": outcome.rounds,
                    "answer": outcome.text,
                }
            except LLMError as exc:
                row = {"failure": name, "error": exc.kind}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))
        await asyncio.sleep(4)

    RESULTS.mkdir(exist_ok=True)
    target = RESULTS / "day16_break_tool.json"
    target.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true", help="really call the model")
    asyncio.run(run(parser.parse_args().send))


if __name__ == "__main__":
    main()
