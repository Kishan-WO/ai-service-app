"""Day 20: how many chunks? The golden development questions with k = 3, 5, 10, 20 and 40.

    uv run python scripts/day20_k_sweep.py            shows what it would send
    uv run python scripts/day20_k_sweep.py --send     REAL model and REAL judge

No ceiling, no history, no memory: only the number of retrieved chunks changes. If quality
never gets worse up to 40, that is the result; a turning point is not to be forced.
"""

import argparse
import asyncio

from day20_common import Variant, run_experiment

SIZES = (3, 5, 10, 20, 40)

VARIANTS = [Variant(f"k{k}", k=k) for k in SIZES]


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the number of retrieved chunks.")
    parser.add_argument("--send", action="store_true", help="really call the model and the judge")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    arguments = parser.parse_args()
    asyncio.run(run_experiment("k_sweep", VARIANTS, send=arguments.send, limit=arguments.limit))


if __name__ == "__main__":
    main()
