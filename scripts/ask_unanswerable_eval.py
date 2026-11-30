"""Day 12, task 3: questions whose answers are NOT in the corpus must get "I don't know".

    uv run python scripts/ask_unanswerable_eval.py --label v1

Needs the running API and the account in .env.day11-test. It calls the REAL embedding service
and the REAL model: one /ask request per question, each sent once.

A question without an answer passes when the answer is exactly the "I don't know" sentence,
with no citations. The answerable controls pass when the answer is not a refusal, cites a
source, has no made-up citation and contains the expected words: without them, a prompt that
always refused would pass. A pass on the words is not proof that the answer is right.

The full result of every question is saved in scripts/results/day12_unanswerable_<label>.json.
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from ai_service.services.ask_service import NO_ANSWER, ask_prompt

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "scripts" / "data" / "ask_unanswerable.json"
RESULTS = ROOT / "scripts" / "results"


def login(api: httpx.Client, corpus: str) -> None:
    lines = (ROOT / ".env.day11-test").read_text(encoding="utf-8").splitlines()
    env = dict(line.split("=", 1) for line in lines if "=" in line)
    response = api.post(
        "/auth/login",
        json={"email": env["DAY11_TEST_EMAIL"], "password": env["DAY11_TEST_PASSWORD"]},
    )
    api.headers["Authorization"] = f"Bearer {response.raise_for_status().json()['access_token']}"
    tenant = api.get("/auth/me").raise_for_status().json()["tenant"]["name"]
    if tenant != corpus:
        sys.exit(f"signed in to '{tenant}', but the questions are for '{corpus}'")


def ask(api: httpx.Client, question: str) -> dict[str, Any]:
    """One question, one request. Returns what the stream said, whatever it was."""
    events: list[tuple[str, dict[str, Any]]] = []
    started = time.monotonic()
    with api.stream("POST", "/ask", json={"question": question}) as response:
        if response.status_code != 200:
            return {"http": response.status_code, "error": response.read().decode()}
        name = ""
        for line in response.iter_lines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                events.append((name, json.loads(line[6:])))
    last, data = events[-1]
    result: dict[str, Any] = {
        "http": 200,
        "seconds": round(time.monotonic() - started, 2),
        "model": events[0][1]["model"],
        "answer": "".join(d["text"] for n, d in events if n == "token"),
    }
    result["done" if last == "done" else "error"] = data
    return result


def refused_correctly(result: dict[str, Any]) -> bool:
    done = result.get("done")
    return bool(
        done
        and result["answer"].strip() == NO_ANSWER
        and done["citations"] == []
        and done["invalid_citations"] == []
    )


def answered_correctly(result: dict[str, Any], words: list[str]) -> bool:
    done = result.get("done")
    return bool(
        done
        and NO_ANSWER not in result["answer"]
        and done["citations"]
        and not done["invalid_citations"]
        and all(word in result["answer"].lower() for word in words)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="a name for this run, such as v1")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/api/v1")
    args = parser.parse_args()
    output = RESULTS / f"day12_unanswerable_{args.label}.json"
    if output.exists():
        sys.exit(f"{output.name} exists: choose another label (a saved run is not overwritten)")
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    prompt = ask_prompt()
    run: dict[str, Any] = {
        "label": args.label,
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "prompt": f"{prompt.name} {prompt.version}",
        "results": [],
    }
    with httpx.Client(base_url=args.base_url, timeout=150) as api:
        login(api, questions["corpus"])
        cases = [(c, None) for c in questions["unanswerable"]]
        cases += [(c, c["expect_in_answer"]) for c in questions["answerable_controls"]]
        for case, words in cases:
            result = ask(api, case["question"])
            passed = (
                refused_correctly(result) if words is None else answered_correctly(result, words)
            )
            run["results"].append({**case, **result, "passed": passed})
            output.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"\n{case['id']} {'PASS' if passed else 'FAIL'}  {case['question']}")
            print(f"   {result.get('answer', result.get('error'))}")
            done = result.get("done")
            if done:
                print(
                    f"   cited {[c['number'] for c in done['citations']]} | "
                    f"invalid {done['invalid_citations']} | tokens {done['input_tokens']} in, "
                    f"{done['output_tokens']} out | {result['seconds']} s | {result['model']}"
                )
    refusals = [r for r in run["results"] if r["id"].startswith("U")]
    controls = [r for r in run["results"] if r["id"].startswith("C")]
    print(f"\nrun {args.label} (prompt {run['prompt']})")
    print(f"'I don't know' when it should: {sum(r['passed'] for r in refusals)} of {len(refusals)}")
    print(f"answerable controls answered : {sum(r['passed'] for r in controls)} of {len(controls)}")
    print(f"saved: {output.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    main()
