"""Day 14, task 3: run the judge on the 30 calibration answers and compare it with my labels.

    uv run python scripts/day14_calibrate_judge.py --round 1            what it would send
    uv run python scripts/day14_calibrate_judge.py --round 1 --send     REAL judge model

My labels are in notes/day-14/calibration/labels.json and must exist before a round is run.
The answers and the sources that were sent with them are in
.eval-cache/day14/calibration_key.json (not in git). Every verdict is saved as soon as it
arrives, so running a round again sends only what is still missing.
"""

import argparse
import asyncio
import hashlib
import json
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from ai_service.core.config import get_settings
from ai_service.evals.judge import Judgement, judge_correctness, judge_faithfulness
from ai_service.services.llm import SettingsLLMRegistry
from ai_service.services.llm_types import ChatMessage

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden.jsonl"
LABELS = ROOT / "notes" / "day-14" / "calibration" / "labels.json"
KEY = ROOT / ".eval-cache" / "day14" / "calibration_key.json"
MODEL = "gemini-3.5-flash-lite"
PER_MINUTE = 10
CHECKS = ("correct", "faithful")


def compare(mine: list[str], judge: list[str]) -> dict[str, Any]:
    """Agreement, the table and Cohen's kappa. A judge "error" never agrees."""
    pairs = Counter(zip(mine, judge, strict=True))
    total = len(mine)
    agree = pairs[("pass", "pass")] + pairs[("fail", "fail")]
    errors = sum(1 for verdict in judge if verdict == "error")
    # kappa is worked out on the answers that got a verdict
    judged = total - errors
    kappa = None
    if judged:
        observed = agree / judged
        chance = sum(
            (sum(pairs[(v, j)] for j in ("pass", "fail")) / judged)
            * (sum(pairs[(m, v)] for m in ("pass", "fail")) / judged)
            for v in ("pass", "fail")
        )
        kappa = None if chance >= 1 else round((observed - chance) / (1 - chance), 2)
    return {
        "answers": total,
        "agree": agree,
        "agreement": round(agree / total, 3),
        "judge_errors": errors,
        "kappa": kappa,
        "table": {
            f"me {m} / judge {j}": pairs[(m, j)] for m in ("pass", "fail") for j in ("pass", "fail")
        },
        "my_fails_the_judge_passed": pairs[("fail", "pass")],
        "my_passes_the_judge_failed": pairs[("pass", "fail")],
        "my_fails": sum(1 for m in mine if m == "fail"),
        "my_fails_the_judge_failed": pairs[("fail", "fail")],
    }


def saved_verdict(judgement: Judgement) -> dict[str, Any]:
    usage = judgement.response.usage
    return {
        "verdict": judgement.verdict,
        "reason": judgement.reason,
        "error": judgement.error,
        "statements": [s.model_dump() for s in judgement.statements],
        "unverified_quotes": list(judgement.unverified_quotes),
        "model": judgement.response.model,
        "prompt": f"{judgement.prompt.name}@{judgement.prompt.version}",
        "prompt_sha256": hashlib.sha256(judgement.prompt.template.encode()).hexdigest()[:16],
        "usage": asdict(usage) if usage else None,
        "at": datetime.now().isoformat(timespec="seconds"),
    }


async def main(round_number: int, send: bool) -> None:
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    items = {it["code"]: it for it in json.loads(KEY.read_text(encoding="utf-8"))["numbered"]}
    golden = {
        row["id"]: row
        for row in map(json.loads, filter(str.strip, GOLDEN.read_text("utf-8").splitlines()))
    }
    assert sorted(labels) == sorted(items), "labels and answers do not have the same codes"
    assert all(golden[it["id"]]["split"] == "dev" for it in items.values())
    out = ROOT / "scripts" / "results" / f"day14_calibration_round{round_number}.json"
    saved: dict[str, Any] = json.loads(out.read_text("utf-8")) if out.exists() else {}
    verdicts: dict[str, Any] = saved.get("verdicts", {})
    todo = [(c, k) for c in sorted(items) for k in CHECKS if f"{c} {k}" not in verdicts]
    print(
        f"round {round_number}: {len(todo)} judge calls to send to {MODEL}, {PER_MINUTE} a minute"
    )
    if not send:
        print("nothing sent (add --send)")
        return
    settings = get_settings().model_copy(
        update={
            "LLM_LARGE_MODEL": MODEL,
            "LLM_FALLBACK_BACKEND": None,
            "LLM_RETRY_ATTEMPTS": 3,
            "LLM_LARGE_REQUESTS_PER_MINUTE": PER_MINUTE,
        }
    )
    client = SettingsLLMRegistry(settings).get("hosted_large")
    labels_hash = hashlib.sha256(LABELS.read_bytes()).hexdigest()[:16]
    for code, check in todo:
        item, question = items[code], golden[items[code]["id"]]
        if check == "correct":
            judgement = await judge_correctness(
                client,
                question=question["question"],
                expected_answer=question["expected_answer"],
                key_points=question["key_points"],
                answer=item["answer"],
                history=[ChatMessage(m["role"], m["content"]) for m in question.get("history", [])],
            )
        else:
            judgement = await judge_faithfulness(
                client, sources=item["sources"], answer=item["answer"]
            )
        verdicts[f"{code} {check}"] = saved_verdict(judgement)
        out.write_text(
            json.dumps(
                {
                    "round": round_number,
                    "model": MODEL,
                    "labels_sha256": labels_hash,
                    "verdicts": verdicts,
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        print(f"  {code} {check:<8} saved ({len(verdicts)}/60)", flush=True)
    results = {}
    for check in CHECKS:
        codes = sorted(items)
        results[check] = compare(
            [labels[c][check] for c in codes], [verdicts[f"{c} {check}"]["verdict"] for c in codes]
        )
        r = results[check]
        print(
            f"\n{check}: agrees {r['agree']}/{r['answers']} = {r['agreement']:.1%} | kappa {r['kappa']}"  # noqa: E501
            f" | judge errors {r['judge_errors']}"
        )
        print(f"  {r['table']}")
        print(
            f"  of my {r['my_fails']} fails the judge failed {r['my_fails_the_judge_failed']} and"
            f" passed {r['my_fails_the_judge_passed']} | my passes it failed:"
            f" {r['my_passes_the_judge_failed']}"
        )
        for c in codes:
            v = verdicts[f"{c} {check}"]
            if v["verdict"] != labels[c][check]:
                print(
                    f"  DIFFERS {c}: me {labels[c][check]}, judge {v['verdict']} | {v['error'] or v['reason']}"  # noqa: E501
                )
    used = [v["usage"] for v in verdicts.values() if v["usage"]]
    unverified = sum(len(v["unverified_quotes"]) for v in verdicts.values())
    statements = sum(sum(s["supported"] for s in v["statements"]) for v in verdicts.values())
    print(
        f"\nunverified quotes: {unverified} of {statements} supported statements"
        f" | tokens in {sum(u['input_tokens'] + u['cache_read_tokens'] for u in used):,},"
        f" out {sum(u['output_tokens'] for u in used):,}"
    )
    saved = json.loads(out.read_text("utf-8")) | {"results": results}
    out.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.round, args.send))
