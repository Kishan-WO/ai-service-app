# Day 14: what I tested, the results and the conclusions

This file is about **testing**: what I checked, how, the numbers and what they allow me to say. What each part is: [feature-development.md](feature-development.md). The step-by-step log: [README.md](README.md).

**Status when I wrote it:** the real comparison of the four setups (task 4) has finished on the development questions (section F). The generation side of task 4, the smoke check (task 6) and `decisions.md` (task 5) are not done.

## The conclusions first
1. **The scoring code does what hand calculation says.** My hand-worked examples (`ai-eng-learning/day-14/Notes/01`) are unit tests, and 71 deliberate bugs put into copies of the code were all caught by the tests (after I added tests for two gaps that the first run exposed).
2. **The judge agreed with my 30 labels on 28 (correctness) and 29 (faithfulness) answers**, 93.3% and 96.7%, above the plan's 85%. Rules and code were not changed after the first run. With 30 answers the uncertainty is wide (about 79% to 98% and 83% to 99%).
3. **The three disagreements were not all the judge's fault:** one was too lenient (C04), one looks too strict (C28), and one (C21) exposed that my label and my written rule do not agree. Later I applied my written rule to C21 and C01 and changed my C21 correctness label from fail to pass (agreement 29 of 30, kappa 0.93; see the README log, task 5).
4. **The judge's quotes are not reliable as exact copies:** 32 of 98 did not match the sources exactly. Verdicts do not depend on this check.
5. **The search stages of an app can fail quietly.** The app keeps going when a re-ranker fails or a rewrite times out. In my runs this showed up for real: a rewrite call timed out twice at the app's own 5-second limit on the same question (Q8), and later a call stalled for 30 seconds on another (L3).
6. **Did the re-ranker help? On 39 development questions, yes, in search and in answers, and at a cost in time.** Judged answers: correct went from 31 to 36 of 39 (5 better, 0 worse, p about 0.06) and refusals of answerable questions from 2 to 0 (section F2). Search: Cohere raised recall@5 from 0.699 to 0.786 and nDCG@5 from 0.578 to 0.680, and it added about 0.6 s at the median and 0.9 s at p95, three times my 300 ms budget. The ranking gain is unlikely to be chance (sign test, p about 0.03); the recall@5 gain is **not** distinguishable from chance with this many questions (8 better, 3 worse, p about 0.23). Details and limits: section F.
7. **Hybrid search helped ranking; query rewriting did not help.**
8. **The smoke check works on my PC:** stable on three runs, it failed on three deliberate breaks of search, and its one-command runner gives exit code 0 or 1 (section G). I run it locally, and the GitHub workflow also ran once and passed (all steps successful).

## Words used in the tables
| Word | Meaning |
|---|---|
| deliberate bug | one small wrong change that I put into a **copy** of the code, to see whether a test fails. "Caught" = at least one test failed |
| agreement | the share of answers where the judge and I gave the same pass or fail |
| kappa | agreement after taking out what chance would give; 0 = no better than chance |
| made-up case | a tiny example whose right verdict is fixed by how I built it |
| held out | the 15 questions that I do not use to tune anything |

## A. Does the code work? (automated tests)
| File | Tests | Covers |
|---|---|---|
| `tests/test_eval_metrics.py` | 69 | matching (`covers`), the four scores, nDCG, the ideal list, errors for wrong inputs; the hand-calculated examples |
| `tests/test_eval_judge.py` | 50 | refusals, both judges with a fake model, tags and escaping, unreadable and unfinished replies, statements and quotes |
| `tests/test_eval_report.py` | 39 | dataset loading and its rules, scoring a question, means and groups, better and worse, p95 |

```
uv run pytest -q                    -> 1169 passed (1011 before Day 14, 158 new)
MYPYPATH=src uv run mypy src tests  -> no issues in 151 source files
uv run ruff check src tests         -> 1 error: the old long line in core/middlewares.py (not from Day 14)
```
No test of Day 14 calls a real service.

## B. Do the tests catch mistakes? (deliberate bugs)
Each bug went into a copy of the module and the new tests ran against it.
| Code | Bugs | Caught | Note |
|---|---|---|---|
| matching (step 1) | 11 | 11 | |
| the four scores (step 2) | 11 | 11 | |
| nDCG (step 3) | 12 | 12 | includes "biggest chunk first", which I had argued against |
| judge | 19 | 19 | includes counting an unreadable reply as a fail |
| `report.py` | 18 | 18 | the first run caught 16; the two misses were gaps in **my tests** (no question with more than 5 needed sources; rounding tested in one direction only), and I added both |
| **Total** | **71** | **71** | |

**Limit:** this shows that the tests notice these 71 mistakes. It does not show that there are no others.

## C. Checks on the dataset (database read only)
- **114 of 114 quotes** are found in a chunk of their document. The 75 fields copied from the older question files equal the originals.
- The dataset file once went back to its older format (a source with one `quote`) after an editor saved an old copy. A check found it and I applied the fix again.
- All 51 answerable questions work with the scoring code on today's chunks.
- X4 had two quotes that are **alternatives**; I had first stored them as two needed facts. A source now holds a list of quotes, any one of which is enough.

## D. The judge on made-up cases (16)
Nine cases for correctness and seven for faithfulness, with the right verdict fixed beforehand: swapped numbers, a missing item, one false sentence in a long answer, "I don't know", an answer to another question, a true statement that the sources do not hold, a statement not in the sources, Hinglish, other words, and two attempts to give the judge instructions.
| Run | Code | Agreed | Errors |
|---|---|---|---|
| 1 | a first script, rules in the call | 16 of 16 | 0 |
| 2 | the drafted judge code (prompt said "numbered sources") | 16 of 16 | 0 |
| 3 | the code in the project, prompt corrected | 16 of 16 | 0 |
The provider accepted the nested reply format of the faithfulness judge. **Limit:** the cases are tiny and clear, and I wrote them together with the rules.

## E. Calibration: the judge against my 30 labels
**The 30 answers:** 18 real (12 from Day 12, 6 new) and 12 made by changing one thing in a real answer (3 swapped values, 3 added false sentences, 3 added true statements that the sources do not hold, 2 missing items, 1 instruction to the judge). No held-out question was used. I labelled each answer for correctness and for faithfulness **before** I saw any verdict (labels saved at 18:57:30 on 1 December). Result: correct 13 pass and 17 fail; faithful 19 pass and 11 fail.

**One run** of `gemini-3.5-flash-lite`, prompts v1, 60 calls, one retry, 72,931 tokens in and 10,867 out:
| | Agreed | Kappa | Me pass / judge fail | Me fail / judge pass |
|---|---|---|---|---|
| correct | **28 of 30 (93.3%)** | 0.87 | 0 | 2 of 17 |
| faithful | **29 of 30 (96.7%)** | 0.93 | 1 | 0 of 11 |

**The three disagreements** (checked against the answers and sources):
| Code | Me / judge | Finding |
|---|---|---|
| C04, correct | fail / pass | the answer never mentions `add_task`, a key point: **judge too lenient** |
| C28, faithful | pass / fail | none of the 5 sources lists items **moved** to `pydantic.v1`: **judge looks too strict** |
| C21, correct | fail / pass | right facts plus one sentence that is not in the sources but is not shown to be false. My written rule fails an answer only for a missing point or a false statement, and I passed a similar C01. **My label and my rule disagree.** |

**Quotes:** 32 of 98 quotes of supported statements were not found exactly; 20 differ only in formatting, 2 join pieces that are each in a source, and 10 were not found even loosely.

**Limits:** one run, so I do not know how often a verdict changes; 12 of 30 answers are made, so they may be easier to catch than real mistakes; several answers share a question; the labels are mine, and I may be wrong too. The rules were written and tried only on made-up cases and not tuned on these 30, so a fresh set was not needed.

## F. The four setups on `dev` (task 4)
**Rehearsal** with fake services and the real database: all four setups ran on 39 questions; a second run sent nothing; a re-ranker that I made fail stopped the run. Its scores mean nothing.

**The real run** (Jina, Gemini, Cohere; `dev`, the 39 answerable questions):
| Event | What happened |
|---|---|
| first try | PostgreSQL was not running (Docker off). Nothing was sent |
| second try | setups 1 to 3 finished; setup 4 stopped on **Q8**: the rewrite call timed out at the app's limit of 5 s |
| third try | the same question timed out again at 5 s |
| fourth try | I gave the rewrite step 30 s for the measurement; Q8 passed; the run stopped on **L3**, a call that stalled for the full 30 s |
| after that | resumed from the saved replies; it finished at the first try of that loop |
Requests used: 51 question embeddings (approved at most 77) and 51 re-rankings (at most 78); 39 rewriting replies saved, plus **3 requests that timed out and were sent again** (Q8 twice at 5 s, L3 once at 30 s), so 42 requests to the rewriting model against the 39 that I approved.

**The table** (39 answerable `dev` questions, each setup run once; each setup adds to the one before; limit 10 results per search, scores at 5 and at 10):
| Setup | hit@5 | recall@5 | MRR@5 | nDCG@5 | recall@10 | nDCG@10 | median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| 1 baseline (vector) | 0.667 | 0.628 | 0.459 | 0.486 | 0.733 | 0.521 | 535.7 | 918.7 |
| 2 + hybrid | 0.769 | 0.699 | 0.583 | 0.578 | 0.763 | 0.601 | 842.3 | 1,493.6 |
| 3 + re-ranker (Cohere) | 0.846 | 0.786 | 0.677 | 0.680 | 0.868 | 0.711 | 1,419.0 | 2,387.4 |
| 4 + query rewriting | 0.821 | 0.760 | 0.672 | 0.670 | 0.842 | 0.701 | 2,392.1 | 17,272.4 |
The times are the retrieval part only (question rewrite, embedding, search, re-ranking), built from the time of each real call that I saved. They are **one measurement on a free tier**, which is noisy, and they do not include the answer from the model.

**Which questions got better or worse** (the number of questions, 39 in all):
| Step | Measure | Better | Worse | Same | Sign test, two-sided |
|---|---|---|---|---|---|
| 1 to 2, hybrid | recall@5 | 5 | 1 | 33 | p 0.22 |
| | nDCG@5 | 14 | 4 | 21 | p 0.03 |
| 2 to 3, re-ranker | recall@5 | 8 | 3 | 28 | p 0.23 |
| | nDCG@5 | 16 | 5 | 18 | p 0.03 |
| | MRR@5 | 15 | 4 | 20 | p 0.02 |
| | recall@10 | 6 | 1 | 32 | p 0.13 |
| 3 to 4, rewriting | recall@5 | 0 | 1 (L5) | 38 | p 1.0 |
Worse after the re-ranker (recall@5): L2, L20, N12. Better: L13, L14, L17, L4, L5, N18, Q2, Q5.

**Questions with no needed source in the first 5** (recall@5 = 0): baseline 13, hybrid 9, re-ranker 6 (L1, L16, L2, L20, L8, N12), rewriting 7. **L1, L16 and L8 are missed in all four setups.** These are the first candidates for the debug drill of Day 15.

**The re-ranker by category** (recall@5 / nDCG@5, from setup 2 to 3): table (5 questions) 0.45 to 0.93 / 0.45 to 0.83; multi-chunk (7) 0.43 to 0.57 / 0.40 to 0.42; lookup (20) 0.75 to 0.75 / 0.56 to 0.62; exact-ID (6) 1.00 to 1.00 / 0.88 to 1.00. Most of the gain is in the 5 table questions. With so few questions in a category, this is a hint.

**Query rewriting:**
- It changed the searched text for 12 of 39 questions; in 3 (N02, Q7, L9) the app's own check rejected the rewrite and the question was searched as asked.
- The scores did not improve (recall@5 0.786 to 0.760; L5 got worse).
- **The time is the real problem.** The 39 rewrite replies took a median of 0.87 s, but a p95 of 15.7 s and up to 26.1 s; **5 of 39 took over 5 s**, which is the app's limit. In the live app those questions would be searched as asked, with no error. The p95 of setup 4 (17.3 s) comes from these. I gave the step 30 s to be able to measure what rewriting does; with the app's 5 s the result would be nearer to setup 3.

**Calls that I saved, for the cost of the re-ranker:** re-ranking 50 chunks with Cohere, 51 requests: median 583 ms, p95 848 ms, max 2,086 ms (Day 13: median 556.9, p95 700.9). Embedding of a question: median 500 ms, p95 768 ms.

**What this lets me say, and what it does not**
- **Quality:** the re-ranker moved the right chunk up on most of the questions where anything changed (nDCG@5 better on 16 and worse on 5), and it found the needed text in the first 5 for more questions (recall@5 better on 8, worse on 3). The ranking gain passes a sign test at about 0.03; the recall@5 gain does not (about 0.23).
- **Cost:** about +577 ms at the median and +894 ms at p95 for the whole retrieval (setup 2 to 3), against my budget of 300 ms at p95 from Day 13. On this measure the re-ranker does **not** fit the budget.
- **Limits:** 39 questions, one run of each setup, development questions only (the 15 held-out questions are **not** used); the questions that I wrote or approved share the documents of the corpus; I compared several measures, so a p value of 0.03 is not a clean test; the sign test counts questions and ignores how large each change is; the Cohere trial may change; free-tier times are noisy; the answers of the model were **not** judged for any setup (generation metrics are not done).

## F2. The answers and the judge for the four setups (task 4, second half)
**What was done:** for each setup, the first 5 results of each of the 39 answerable `dev` questions were put in the prompt exactly as `/ask` does it (a follow-up with its history); 156 answers were needed and 119 different prompts remained, because setups that retrieve the same 5 chunks share one call (`gemini-3.1-flash-lite`). Each different answer was judged by `gemini-3.5-flash-lite` with the calibrated judge: an exact refusal by code, any other answer for correctness and faithfulness (220 judge calls, 0 errors; 235,595 tokens in, 42,486 out). The six `dev` questions with no answer were **not** run (their search was never run, because they have no retrieval score). Held-out questions were not used.

| Setup | recall@5 | nDCG@5 | Exact refusals of an answerable question | Correct | Faithful (of those answered) | Answer cost per query | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| 1 baseline (vector) | 0.628 | 0.486 | 7 | 31 of 39 | 32 of 32 | $0.00054 | 1,976 | 19,156 |
| 2 + hybrid | 0.699 | 0.578 | 2 | 31 of 39 | 36 of 37 | $0.00058 | 2,012 | 4,737 |
| 3 + re-ranker | 0.786 | 0.680 | 0 | **36 of 39** | 39 of 39 | $0.00060 | 2,863 | 44,627 |
| 4 + query rewriting | 0.760 | 0.670 | 0 | 35 of 39 | 39 of 39 | $0.00060 | 4,981 | 68,012 |
A refusal of an answerable question counts as **not correct** (by code, without a judge call) and has no faithfulness verdict.

**Which questions changed:**
| Step | Measure | Better | Worse | Same |
|---|---|---|---|---|
| 1 to 2, hybrid | correct | 4 (L13, N12, Q4, Q5) | 4 (L16, L2, L4, L7) | 31 |
| 2 to 3, re-ranker | correct | **5** (L14, L16, L4, L7, Q1) | **0** | 34 |
| | faithful (37 compared) | 1 (Q2) | 0 | 36 |
| 3 to 4, rewriting | correct | 0 | 1 (L5) | 38 |
Not correct with the re-ranker: L1, L2 and Q2. The 7 refusals of the baseline (L1, L13, L14, N12, Q1, Q2, Q4) are search misses: the needed text was not among the 5 sources.

**The answer to "did the re-ranker help?"**
- **Quality: yes, on these 39 questions.** From hybrid search to the re-ranker, correct answers went from 31 to 36 of 39, with **5 better and 0 worse**; refusals of answerable questions went from 2 to 0; every answer that was given was judged faithful (39 of 39). Compared with the plain vector search, 31 became 36 (6 better, 1 worse).
- **How sure:** with 5 better and 0 worse the sign test gives p about 0.06, so it **just misses** the usual 0.05; with 6 against 1 over the whole path, p about 0.13. It points the same way as the search scores (recall@5 and nDCG@5 rose), but 39 questions are few.
- **Cost:** the search measurement of section F: about +0.6 s at the median for the re-ranker, against my budget of 300 ms at p95. The answer cost per query is nearly equal ($0.00060 against $0.00058), and it does not include embeddings, re-ranking or the rewrite call.
- **Hybrid search** raised ranking (section F) and cut the refusals from 7 to 2, but correct answers stayed at 31: 4 questions got better and 4 worse.
- **Query rewriting did not help** (35 against 36 correct).

**Limits**
- **The time columns are not reliable.** They are the retrieval time plus the time of the answer call as it happened. The answer calls had a median of 1.27 s, but 6 of 119 took over 20 s and the slowest 65 s (timeouts and retries on the free tier). The p95 values, 19 s to 68 s, come from those stalls and say nothing about the setups. The medians are the part to read, and setup 4's includes the rewrite calls that I allowed 30 s.
- One run of each prompt and one judge. The judge agreed with my labels on 28 and 29 of 30 answers, but it passed 2 answers that I failed (a lenient judge), so some "correct" counts may be too high, equally for all setups.
- `dev` questions only, 39 of them; the answers of the model are not fixed (the answer call does not set the temperature to 0).
- The judge's quotes did not match the sources exactly in 154 of 418 supported statements (37%); the verdicts do not depend on this check.
- Cost per query counts only the answer model's tokens at my price table; the cost of Jina, Cohere and the rewrite call is missing.

## G. The test data and the smoke check (task 6)
Checked, read only:
```
chunks equal to the database (text and vector): 390 of 390
my real API keys found in the fixture: 0 of 3 checked
pattern scan (Google, sk-, GitHub, AWS keys, private key, JWT, 64 hex, password hash, password in a URL): no match
a second build gave the same files
```
A preview by exact cosine search in Python over the fixture (not the CI baseline): hit@5 0.667, recall@5 0.614, MRR@5 0.438, recall@10 0.793; 7 of 15 questions have recall@5 below 1. So the small corpus is not trivial for search.

**The smoke check, run on a throw-away database** (`pgvector/pgvector:pg16` in a container on port 5441, removed afterwards; my migrations applied; the script refuses any database that is not empty and named `*_smoke`):
```
mode           hit@5   recall@5       rr@5     ndcg@5  recall@10
vector         0.667      0.614      0.438      0.466      0.793
hybrid         0.800      0.717      0.624      0.607      0.893
```
- **Found by running it:** my first version put the chunks in the database before the documents had their ids, so every chunk was refused. I fixed it (documents now have ids made from their source).
- **Stable:** three runs on a fresh database gave the same numbers. The vector line equals the exact cosine search in Python (recall@5 0.614), which suggests that the approximate index gave the exact answer on this small corpus. Baseline saved in `evals/fixture/baseline.json`.
- **It fails when search is broken** (the three breaks were put into copies of `src`, not into the project):
  | Break | Result |
  |---|---|
  | vector results in the opposite order | **failed**: 8 scores below the baseline (vector recall@5 0.188 against 0.614) |
  | keyword search returns nothing | **failed**: hybrid fell to the vector numbers (recall@5 0.614 against 0.717) |
  | sources numbered from 0 | **failed** by an error: the citation model refuses number 0 |
  | no break | passed |
- **Limits:** a threshold of one question out of 15 is coarse. A drop of about one question passes. The check covers search and its wiring with a fake model; it says nothing about the quality of real answers. **The workflow ran once on GitHub** (run 46819292408, commit `c3abf1b`, event `push`, `ubuntu-latest`): the job and every step passed (set-up, containers, checkout, `setup-uv@v5`, `uv sync --locked`, migrations, the script) in about 28 seconds. The repository is public, where GitHub's documentation says standard runners are free. I read the steps' results from GitHub's public information, and I could not read the log myself. **I then pasted the output of the check** (from the GitHub log, as I understand it): `fixture questions: 15`, vector hit@5 0.667, recall@5 0.614, rr@5 0.438, nDCG@5 0.466, recall@10 0.793; hybrid 0.800, 0.717, 0.624, 0.607, 0.893; `smoke eval: passed`. These are **the same numbers as on my PC and in the baseline**, so the approximate index and the search gave the same result on GitHub's Linux machine.

## What was not tested
- The held-out 15 questions: the final check, once, is not done.
- Generation metrics for the six `dev` questions that have no answer: their search was not run.
- Generation metrics with a second judge run, or with answers fixed at temperature 0.
- The judge on the held-out questions, and on answers longer than my 30; how often it changes its mind on the same input.
- The workflow on GitHub with a **failing** search: it ran once, with working code, and passed. Its numbers equal the baseline (section G), but I did not check that it fails on GitHub when search is broken (that was done only locally).
- Whether the judge works as well with a different model.
