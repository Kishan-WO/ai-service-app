"""Day 20: how close is my local token count to what the model really counts?

The budget manager counts with the BGE-M3 tokenizer, which is not the model's own. This sends
prompts of different sizes and kinds and compares my count with the count in the reply.

    uv run python scripts/day20_token_check.py          shows what it would send
    uv run python scripts/day20_token_check.py --send   REAL model, one call for each prompt

The texts come from this project and from the development questions. Never the holdout.
"""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from ai_service.core.config import get_settings
from ai_service.evals.report import load_golden
from ai_service.services.llm import ChatMessage, LLMError, LLMRequest, SettingsLLMRegistry
from ai_service.services.tokenizer import find_tokenizer_file, load_token_counter

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden.jsonl"
CODE = ROOT / "src" / "ai_service" / "services" / "context_budget.py"
OUT = ROOT / "scripts" / "results" / "day20_token_check.json"
PAUSE_SECONDS = 9.0  # the free limit is 15 calls a minute
SYSTEM = "Reply with the single word OK."


def prompts() -> dict[str, str]:
    """Ten texts: small to large, English, Hindi, Hinglish, code and JSON."""
    items = [i for i in load_golden(GOLDEN) if i.split == "dev" and i.answerable]
    answers = [i.expected_answer for i in items]

    def question(language: str) -> str:
        return " ".join(i.question for i in items if i.language == language)

    code = CODE.read_text(encoding="utf-8")
    result = {
        "ok": True,
        "results": [{"title": i.category, "text": i.expected_answer} for i in items[:8]],
    }
    return {
        "tiny": "Hello there.",
        "one question": items[0].question,
        "hindi": question("hi"),
        "hinglish": question("hinglish"),
        "a paragraph": " ".join(answers[:3]),
        "tool result (JSON)": json.dumps(result, ensure_ascii=False),
        "code": code,
        "all answers": "\n".join(answers),
        "code twice": f"{code}\n{code}",
        "large": "\n".join(answers) * 4,
    }


def table(rows: list[dict[str, Any]]) -> None:
    print(f"{'prompt':20} {'my count':>9} {'model':>7} {'difference':>11}")
    for r in rows:
        difference = r["model"] - r["mine"]
        print(
            f"{r['name']:20} {r['mine']:>9} {r['model']:>7} "
            f"{difference:>+6} ({difference / r['model']:+.0%})"
        )
    if not rows:
        return
    over = max(rows, key=lambda r: r["model"] / r["mine"])
    print(f"\nlargest under-count: the model counted {over['model'] / over['mine']:.2f} times")
    print(f"my number ({over['name']}). A ceiling should leave at least that much room.")


async def run(send: bool) -> None:
    settings = get_settings()
    counter = load_token_counter(find_tokenizer_file(settings.TOKENIZER_PATH))
    todo = prompts()
    if not send:
        print(f"{'prompt':20} {'my count':>9}")
        for name, text in todo.items():
            print(f"{name:20} {counter.count(SYSTEM) + counter.count(text):>9}")
        print(f"\n{len(todo)} calls would be made. Nothing was sent (add --send).")
        return

    llm = SettingsLLMRegistry(settings)
    rows: list[dict[str, Any]] = []
    try:
        client = llm.get("hosted")
        for name, text in todo.items():
            messages = [ChatMessage("system", SYSTEM), ChatMessage("user", text)]
            try:
                response = await client.generate(LLMRequest(messages, max_tokens=10))
            except LLMError as exc:
                print(f"{name}: failed ({exc.kind}), left out")
                response = None
            if response and response.usage:
                mine = counter.count(SYSTEM) + counter.count(text)
                rows.append({"name": name, "mine": mine, "model": response.usage.prompt_tokens})
                OUT.parent.mkdir(exist_ok=True)
                OUT.write_text(
                    json.dumps({"model": response.model, "rows": rows}, indent=1), "utf-8"
                )
            await asyncio.sleep(PAUSE_SECONDS)
    finally:
        await llm.aclose()
    table(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare my token count with the model's.")
    parser.add_argument("--send", action="store_true", help="really call the model")
    asyncio.run(run(parser.parse_args().send))


if __name__ == "__main__":
    main()