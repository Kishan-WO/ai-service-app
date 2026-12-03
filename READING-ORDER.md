# Reading order: Day 14 (branch `day-14`)

This branch is the project at **Day 14**: the RAG system, plus the tools to **measure** it. Nothing in the app's requests changed. The new parts are a golden dataset, scoring code, a judge, and a small check for CI. The earlier days are in the other branches.

## What was done on Day 14
| Task | Result |
|---|---|
| 1. Golden dataset | 60 questions (51 answerable, 9 not, 8 exact-ID), 45 for development and 15 held out, each with an answer and source quotes |
| 2. Retrieval scores | hit, recall@k, precision@k, MRR and nDCG, matched on document and text, with unit tests |
| 3. Judge | correctness and faithfulness with a model, refusals by code; against my 30 labels it agreed on 28 and 29 |
| 4. Four setups | the scoring code is done; the retrieval runner ran on the real services for the 39 answerable development questions. The re-ranker raised recall@5 from 0.699 to 0.786 and nDCG@5 from 0.578 to 0.680, at +0.6 s median and +0.9 s p95; query rewriting did not help. The answers were judged too: correct 31, 31, 36 and 35 of 39 for the four setups (the re-ranker: 5 better, 0 worse). Development questions only; the held-out 15 were not run |
| 5. `decisions.md` | entries 64 to 71 written from my decisions in `notes/day-14/decisions-to-take.md` (hybrid default; re-ranker off, gain recorded; rewriting off; judge frozen). Entry 72 is the held-out run (12 answerable questions, baseline against hybrid: correct 9 to 11 of 12; a sanity check, not a score) |
| 6. Smoke check | test data, script, baseline and a one-command local runner (`scripts/run_smoke_eval.ps1`). It was stable and failed on three deliberate breaks of search. The GitHub workflow ran once (commit `c3abf1b`) and passed, in about 28 seconds |

The limits of each result are in `notes/day-14/testing-results.md`.

## Read in this order
1. **The concepts:** `ai-eng-learning/day-14/README.md`, then `learning/1.golden-dataset.md`, `learning/2.retrieval-metrics.md`, `Notes/01-retrieval-metrics-worked-example.md`, `learning/3.generation-metrics.md`, `learning/4.llm-as-judge.md` and `Notes/02-judge-failure-modes.md`. They were written before the build; where they describe the project, the log below is newer.
2. **The result:** `notes/day-14/feature-development.md` (what exists), then `notes/day-14/testing-results.md` (what was tested, the numbers, the conclusions).
3. **The log:** `notes/day-14/README.md`, from the top, in the order of the work. The tasks are not in number order.
4. **Explanations written for me:** `notes/day-14/metrics-base-terms.md` (`Span`, `Chunk`, `flat`, `covers`), `metrics-step2-explained.md`, `metrics-step3-ndcg-explained.md`.
5. **How the questions were reviewed:** `notes/day-14/review/batch-01.md` to `batch-05.md`. Each question was drafted and then approved or changed by me; the file shows my decision.

## Then the code
Paths are from the root of the project.
| Group | Files |
|---|---|
| **Data (tasks 1 and 6)** | `evals/golden.jsonl`; `evals/fixture/` (`NOTICE.md` first: it holds the licences of the FastAPI and Pydantic text) |
| **Matching and scores (task 2)** | `src/ai_service/evals/metrics.py`, then `tests/test_eval_metrics.py` |
| **The judge (task 3)** | `src/ai_service/prompts/judge_correctness/v1.md`, `judge_faithfulness/v1.md`, `src/ai_service/evals/judge.py`, then `tests/test_eval_judge.py` |
| **Scoring a run (task 4)** | `src/ai_service/evals/report.py`, then `tests/test_eval_report.py` |
| **Scripts** | see the table below |

| Script (`scripts/`) | For | Results (`scripts/results/`) |
|---|---|---|
| `day14_calibrate_judge.py` | task 3: the judge against my labels | `day14_calibration_round1.json`; my labels: `notes/day-14/calibration/labels.json` |
| `day14_retrieval_eval.py` | task 4: the four setups through the real search | `day14_retrieval_dev.json` |
| `day14_build_fixture.py` | task 6: builds `evals/fixture/` from my database | |
| `run_smoke_eval.ps1` | task 6: runs the check below on a throw-away database in Docker, with one command | |
| `ci_smoke_eval.py` | task 6: the smoke check itself | compares with `evals/fixture/baseline.json` |
| `day14_generation_eval.py` | task 4: answers and judge verdicts for the four setups | `day14_generation_dev.json` |
| (made-up trials of the judge) | task 3 | `day14_judge_trial.json`, `day14_judge_trial2.json`, `day14_judge_trial3.json` |

## To run and check it
```
uv sync
uv run pytest -q                    # the last full run: 1169 passed
```
- **Nothing here changes how the API behaves**, so the API needs no new setting.
- **`day14_retrieval_eval.py` calls real services** with `--send` (Jina, Cohere and the model). Without `--send` it only prints what it would send. It reads `Day 11 Corpus` in my database (read only) and keeps its replies in `.eval-cache/`, which is not in git. A second run sends only what is missing. It **stops** when the app quietly leaves out a stage.
- **`day14_calibrate_judge.py` needs files that are not in git** (`.eval-cache/day14/calibration_key.json`: the answers and sources behind my labels), so on a fresh clone it cannot run again. Its saved result is committed.
- **`day14_build_fixture.py`** needs my database and `.eval-cache/day12/`.
- **The smoke check:** run `powershell -NoProfile -File scripts/run_smoke_eval.ps1` (Docker must be running; the image `pgvector/pgvector:pg16` is the one of `docker-compose.yml`). It starts its own database on port 5441, runs the check and removes the container. `scripts/ci_smoke_eval.py` itself needs an **empty** PostgreSQL with pgvector, whose name ends in `_smoke`, after `alembic upgrade head`; it refuses anything else.
- **Do not use `docker compose down -v`** on a database you care about: it deletes the data.

## Not done or not proved
- "Did the re-ranker help?" is answered in `testing-results.md`, section F, for the development questions only, in one run. The held-out 15 questions were not run.
- The held-out run was done once, on the 12 answerable questions only, for the baseline and hybrid; its limits are in `decisions.md` entry 72. The answer times in the table are dominated by a few stalled free-tier calls.
- The GitHub workflow (`.github/workflows/smoke-eval.yml`) ran once and passed. It now runs on every push to a branch that has the file. Its numbers equal the baseline. I did not check that it fails on GitHub when search is broken (that was done locally).
- The judge was checked on 30 answers, in one run, with my labels. I changed my label C21 (correct) from fail to pass because it broke my own written rule; agreement is now 29 of 30 on both checks. Whether anything helped me while labelling is not settled; if it did, the calibration must be repeated on fresh items.
- The judge's supporting quotes often do not match the sources exactly; the check for this is too strict.
- Some FastAPI pages in the corpus have no code examples, and `pydantic_settings.md` is a stub; the corpus was not changed.

## Other days
`day-3`, `day-5`, `day-6`, `day-7`, `day-8`, `day-10`, `day-11`, `day-12`, `day-13`, and `main`. Day 9 (embeddings) is in `ai-eng-learning/day-9`.
