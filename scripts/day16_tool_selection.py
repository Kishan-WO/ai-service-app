"""Day 16, task 5: does the model choose the right tool?

20 prompts whose correct tools are known (evals/tool_selection.jsonl). Only the model's FIRST
reply is looked at, and no tool is run. A prompt is correct when the set of tools asked for is
exactly the expected set (for "no tool": none at all). The system prompt is the one of /chat.

    uv run python scripts/day16_tool_selection.py --label before            what it would send
    uv run python scripts/day16_tool_selection.py --label before --send     REAL model
    ... --cases evals/tool_selection_heldout.jsonl      prompts not used to write descriptions

The results, with the descriptions that were used, are saved under scripts/results/.
"""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from openai import AsyncOpenAI

from ai_service.core.config import get_settings
from ai_service.services.chat_service import chat_prompt
from ai_service.services.llm import (
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRequest,
    LLMResponse,
    OpenAICompatProvider,
)
from ai_service.services.tools.builtin import registry

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "tool_selection.jsonl"
RESULTS = ROOT / "scripts" / "results"
PAUSE_SECONDS = 4.0  # gentle with the free request limit
ATTEMPTS = 4


async def ask(client: LLMClient, request: LLMRequest) -> LLMResponse:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return await client.generate(request)
        except LLMError as exc:
            if not exc.retryable or attempt == ATTEMPTS:
                raise
            await asyncio.sleep(min(exc.retry_after or 15.0 * attempt, 90.0))
    raise AssertionError("unreachable")


async def run(label: str, repeats: int, send: bool, path: Path) -> None:
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    print(f"{len(cases)} prompts x {repeats} = {len(cases) * repeats} model calls")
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
            max_retries=0,
        ),
        settings.LLM_MODEL,
        500,
    )
    system = ChatMessage("system", chat_prompt(settings).render())
    schemas = tuple(registry.schemas())

    rows: list[dict[str, Any]] = []
    for repeat in range(1, repeats + 1):
        for case in cases:
            request = LLMRequest([system, ChatMessage("user", case["prompt"])], tools=schemas)
            try:
                response = await ask(client, request)
                chosen: list[str] | None = sorted({c.name for c in response.tool_calls})
            except LLMError as exc:
                print(f"  {case['id']}: no answer ({exc.kind})")
                chosen = None  # not a wrong choice: counted apart
            correct = chosen is not None and chosen == sorted(case["expected"])
            rows.append({**case, "repeat": repeat, "chosen": chosen, "correct": correct})
            if chosen is not None and not correct:
                print(f"  {case['id']} run {repeat}: expected {case['expected']}, got {chosen}")
            await asyncio.sleep(PAUSE_SECONDS)

    answered = [row for row in rows if row["chosen"] is not None]
    right = sum(row["correct"] for row in answered)
    summary = {
        "label": label,
        "model": settings.LLM_MODEL,
        "calls": len(rows),
        "answered": len(answered),
        "correct": right,
        "accuracy": round(right / len(answered), 3) if answered else None,
    }
    RESULTS.mkdir(exist_ok=True)
    target = RESULTS / f"day16_tool_selection_{label}.json"
    target.write_text(
        json.dumps({"summary": summary, "schemas": schemas, "rows": rows}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--label", required=True, help="name of this run, for example before")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--send", action="store_true", help="really call the model")
    parser.add_argument("--cases", type=Path, default=CASES, help="another file of prompts")
    arguments = parser.parse_args()
    asyncio.run(run(arguments.label, arguments.repeats, arguments.send, arguments.cases))


if __name__ == "__main__":
    main()
