"""Day 20: the three budget strategies on the golden development questions.

    uv run python scripts/day20_strategies.py            shows what it would send
    uv run python scripts/day20_strategies.py --send     REAL model and REAL judge

The golden questions have almost no history, so the pressure is made, the same for all three:
a ceiling of 4000 tokens, 20 retrieved chunks, 30 earlier turns built from OTHER questions,
5 memory facts and the tool schemas. The earlier turns never help with the question, so this
measures what room given to them costs, not whether history is useful.
"""

import argparse
import asyncio

from day20_common import Variant, run_experiment

from ai_service.services.context_budget import STRATEGIES

CEILING = 4000
CHUNKS = 20
HISTORY_TURNS = 30

VARIANTS = [
    Variant(
        name,
        k=CHUNKS,
        ceiling=CEILING,
        strategy=name,
        history_turns=HISTORY_TURNS,
        memory=True,
        tools=True,
    )
    for name in STRATEGIES
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare the three budget strategies.")
    parser.add_argument("--send", action="store_true", help="really call the model and the judge")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    arguments = parser.parse_args()
    asyncio.run(run_experiment("strategies", VARIANTS, send=arguments.send, limit=arguments.limit))


if __name__ == "__main__":
    main()