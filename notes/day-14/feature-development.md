# Day 14: what I built

This file is about **what exists**: each part, where its code is and how to use it. What testing showed is in [testing-results.md](testing-results.md). The step-by-step log is in [README.md](README.md).

**The goal:** measure the RAG system instead of judging it by feel, so that a question such as "did the re-ranker help?" can be answered with a number.

**Status when I wrote this:** tasks 1, 2 and 3 are done. Task 4 has its scoring code and the retrieval runner, and the real retrieval run on the development questions is finished (numbers in `testing-results.md`, section F); the answers and the judge for each setup are done too (`scripts/day14_generation_eval.py`; table in `testing-results.md`, section F2). Task 6 is done: test data, script, baseline, a one-command local runner, and a workflow that ran once on GitHub and passed. Task 5 is not started.

## At a glance
| Part | What it adds | Where | Task |
|---|---|---|---|
| Golden dataset | 60 questions with expected answers and source quotes | `evals/golden.jsonl` | 1 |
| Retrieval scores | hit, recall@k, precision@k, reciprocal rank (MRR), nDCG | `src/ai_service/evals/metrics.py` | 2 |
| Judge | pass / fail for correctness and for faithfulness; refusals checked by code | `src/ai_service/evals/judge.py`, `prompts/judge_correctness`, `prompts/judge_faithfulness` | 3 |
| Calibration script | runs the judge on 30 labelled answers and compares | `scripts/day14_calibrate_judge.py` | 3 |
| Run scoring | loads and checks the dataset; scores a run; compares two runs; p95 | `src/ai_service/evals/report.py` | 4 |
| Retrieval runner | the four setups through the real search | `scripts/day14_retrieval_eval.py` | 4 |
| Smoke test data | 15 questions and a small corpus, with licences | `evals/fixture/` | 6 |
| Smoke check | fails when search scores fall; run locally with one command | `scripts/run_smoke_eval.ps1`, `scripts/ci_smoke_eval.py`; the GitHub workflow `.github/workflows/smoke-eval.yml` | 6 |

None of this runs inside the app's requests. It is all tooling around it.

## 1. The golden dataset (task 1)
One JSON object on each line of `evals/golden.jsonl`.

| Field | Meaning |
|---|---|
| `id`, `category`, `language` | which question; its kind; `en`, `hi` or `hinglish` |
| `question`, `history` | what is asked; earlier messages for a follow-up (5 questions have them) |
| `answerable` | `false`: the right behaviour is the refusal sentence |
| `expected_answer`, `key_points` | what a correct answer says, and the facts to check one by one |
| `sources` | a list of `{document, quotes[]}`. **Any one** quote of a source is enough; two **different** needed facts are two sources |
| `why_unanswerable` | only for a question with no answer |
| `split` | `dev` (45) or `holdout` (15) |

**Why quotes and not chunk ids:** a chunk id belongs to one way of cutting the text. The quote does not change when I change the chunker.

**What it holds:** 60 questions; 51 answerable and 9 not; categories `lookup` 25, `unanswerable` 9, `multi_chunk` 8, `exact_id` 8, `table` 6, `follow_up` 4; languages English 45, Hinglish 11, Hindi 4; 114 quotes in 110 needed sources.

**How it was made:** the questions of Days 9, 12 and 13 existed. The 20 new questions, and the missing answers, key points, quotes and categories, were drafted from the documents and then reviewed by me in batches (`notes/day-14/review/`). **The held-out 15** are chosen from the 20 new ones with a fixed seed (14). They are not used to tune anything.

## 2. Retrieval scores (task 2)
`src/ai_service/evals/metrics.py`, plain Python:
| Function | What it does |
|---|---|
| `Span`, `Chunk` | what a question needs; what search returned |
| `flat`, `covers` | a chunk covers a span when it is from the right document and holds one of its quotes, after spaces and line breaks are made equal |
| `new_spans` | for each result, how many needed spans it brings that no higher result did (so a repeat counts once) |
| `hit_at_k`, `recall_at_k`, `precision_at_k`, `reciprocal_rank` | the four scores for one question; MRR is the mean of `reciprocal_rank` |
| `best_useful_results`, `dcg`, `ndcg_at_k` | nDCG, with the ideal list being **the best that my chunks allow** |

**One decision of mine:** if all the facts are in one chunk, the best possible list has one useful result. With "one useful place for each fact", 8 of 18 answerable questions at that time could not reach 1.00. A greedy ideal ("take the biggest chunk first") gave an nDCG of 1.63 in an overlap test, so I use a search over the orders. The cost: nDCG values from two different chunkings are not comparable. Explained in `metrics-step3-ndcg-explained.md`.

## 3. The judge (task 3)
| Check | How | Result |
|---|---|---|
| refusal | **code**: is the answer exactly `I don't know based on the provided documents.`, and is the question answerable? | right / wrong |
| correctness | a model call: question, expected answer, key points, answer | `pass` / `fail` |
| faithfulness | a model call: the sources that were sent and the answer; it lists each statement and gives a quote for the supported ones | `pass` / `fail` |

- Two separate prompts (`judge_correctness@v1`, `judge_faithfulness@v1`), the reason before the verdict, structured output.
- A reply that is cut off, not in the format, lists no statements, or whose verdict contradicts its own statements is **`error`**, never pass or fail.
- Question, answer and sources are put in tags with `&`, `<` and `>` escaped, and the prompt says that they are material to judge, not instructions.
- The code checks that each supported statement's quote is in a source. A quote that is not found is **reported**, and it does not change the verdict (32 of 98 quotes were not found exactly in the calibration run; see the test results).
- The judge model for calibration was `gemini-3.5-flash-lite`. The settings of the app are not changed: the scripts choose the model.

## 4. Scoring a run, and the four setups (task 4)
`report.py`: loads and validates the dataset (it stops on a bad line, a repeated id, or a needed source that is not in the corpus), scores an answerable question at 5 and 10, makes means **with their counts** by category and language, lists which questions got better or worse between two runs, and computes p95 the way Day 13 did.

`scripts/day14_retrieval_eval.py` runs the four setups, each adding to the one before:
| | Setup |
|---|---|
| 1 | vector search |
| 2 | + hybrid search |
| 3 | + the Cohere re-ranker |
| 4 | + query rewriting |

- It goes through `find_chunks`, the function of `/search` and `/ask`; the database connection is read only.
- A follow-up question is first rewritten into one that stands alone, as `/ask` does.
- Every vector, model reply and re-ranking is **saved with the time it took**, so a second run sends nothing and the time of a stage is the time of the real call.
- **It stops** when the app quietly leaves out a stage (a failed re-ranker, a model call that timed out). A rewrite that the app's own checks reject is recorded for the question instead.
- It waits between calls **outside** the app's own time limits, so waiting is not mistaken for a failure.
- For the rewrite step I gave 30 seconds instead of the app's 5. The reason is in the test results.

## 5. The smoke check (task 6)
**How I run it: locally, with one command.** `powershell -NoProfile -File scripts/run_smoke_eval.ps1` starts a throw-away PostgreSQL in Docker (port 5441), applies the migrations, runs the check, removes the container and restores my environment variables. The exit code is 0 when it passed and 1 when it failed. I decided that running it on my PC is enough.
- `evals/fixture/`: 15 development questions with saved question vectors; 19 FastAPI and Pydantic documents (13 needed, 6 others) as 390 chunks with their vectors; about 2.6 MB; `NOTICE.md` with the licences (MIT) and what I changed.
- `scripts/ci_smoke_eval.py`: loads the fixture into an **empty database whose name ends in `_smoke`**, runs the questions in vector and hybrid mode through `find_chunks`, scores them, and checks the answer step with a fake model (sources in the prompt, numbering, citation check, refusal sentence). It fails if a mean score is more than one question (1/15) below `evals/fixture/baseline.json`.
- `.github/workflows/smoke-eval.yml`: runs the check on every push and pull request with a throw-away `pgvector/pgvector:pg16` service, with no secret. **It ran once on GitHub** (2 December, commit `c3abf1b`): all steps passed in about 28 seconds. Its output has the same numbers as the baseline (see `testing-results.md`, section G).
- **Baseline:** `evals/fixture/baseline.json` (vector and hybrid means over the 15 questions), measured on a throw-away database. The script was run there and failed on three deliberate breaks of search.

## Not part of the app
Nothing here changes how `/ask`, `/chat` or `/search` behave. The new files in `src/` are the `evals` package and two judge prompts.
