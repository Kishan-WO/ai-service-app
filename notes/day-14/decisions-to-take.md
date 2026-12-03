# Day 14, task 5: the results, and the decisions I have to take

The plan asks me to **record what stays in the pipeline in `decisions.md`**. I write those entries **after** I decide here. This file holds everything in one place: the results first, then each decision with its options, the evidence, the cost and my suggestion.

**How to fill it in:** write `approve`, `option B`, or your own words after **My decision**. Then the entries 64 onward are written into `decisions.md` from your choices.

**What the results are based on (read this first)**
- 39 answerable questions of the **development** part of the golden dataset (60 questions in all; 45 development, 15 held out). The 15 held-out questions have **not** been used.
- Each setup was run **once**. Each setup adds to the one before it.
- A judge (`gemini-3.5-flash-lite`) scored the answers. On 30 answers that I labelled myself it agreed with me on 28 (correctness) and 29 (faithfulness).
- 39 questions is small. One question is 2.6 points of a percentage.

---

## 1. The results

### 1.1 Did the right text reach the model? (search)
| Setup | recall@5 | nDCG@5 | MRR@5 | recall@10 |
|---|---|---|---|---|
| 1. vector search (the baseline) | 0.628 | 0.486 | 0.459 | 0.733 |
| 2. + hybrid search | 0.699 | 0.578 | 0.583 | 0.763 |
| 3. + Cohere re-ranker | 0.786 | 0.680 | 0.677 | 0.868 |
| 4. + query rewriting | 0.760 | 0.670 | 0.672 | 0.842 |

- recall@5: how much of the needed text is in the first 5 results. nDCG@5 and MRR@5: how high the useful results are.
- Questions that got better or worse, by nDCG@5: hybrid **14 better, 4 worse**; re-ranker **16 better, 5 worse**; rewriting 0 better, 1 worse.
- Questions where **no** needed text was in the first 5: baseline 13, hybrid 9, re-ranker 6, rewriting 7. **L1, L16 and L8 are missed in every setup.**
- The re-ranker helped most on the 5 **table** questions (recall@5 0.45 to 0.93).

### 1.2 Were the answers good? (answers and the judge)
| Setup | Correct answers (of 39) | Refused although there was an answer | Faithful (of those answered) | Answer cost per query |
|---|---|---|---|---|
| 1. vector | 31 | 7 | 32 of 32 | $0.00054 |
| 2. + hybrid | 31 | 2 | 36 of 37 | $0.00058 |
| 3. + re-ranker | **36** | **0** | 39 of 39 | $0.00060 |
| 4. + query rewriting | 35 | 0 | 39 of 39 | $0.00060 |

- A refusal of a question that has an answer counts as **not correct**.
- Hybrid to re-ranker, correct answers: **5 better, 0 worse**. The sign test gives p about **0.06**: close to the usual 0.05, but not past it.
- Baseline to re-ranker: 6 better, 1 worse (p about 0.13).
- The cost per query is the **answer model only**. Embedding, re-ranking and the rewrite call are not in it.

### 1.3 How much time does each step cost? (search, one measurement)
| Setup | Median | p95 | Added at the median |
|---|---|---|---|
| 1. vector | 536 ms | 919 ms | |
| 2. + hybrid | 842 ms | 1,494 ms | +306 ms |
| 3. + re-ranker | 1,419 ms | 2,387 ms | +577 ms |
| 4. + query rewriting | 2,392 ms | 17,272 ms | +973 ms |

- This is the time of the search part only (rewrite, embedding, search, re-ranking), from the real calls that I saved. It is **one measurement on a free tier**, which is noisy.
- **Rewriting is the slow one:** 5 of its 39 model calls took more than the app's own limit of 5 seconds, up to 26 s. In the live app those questions would be searched without the rewrite, with no error. I gave the step 30 s for the measurement.
- **Do not use the p95 of the answers:** 6 of 119 answer calls stalled for over 20 s (up to 65 s). That says nothing about the setups.

### 1.4 What the re-ranker is allowed to do (the Cohere trial key)
- Not for production or commercial use; inputs and outputs may be used for research and development; **10 requests a minute; 1,000 a month**. About **77** requests have been used so far (26 on Day 13 and 51 on Day 14).
- My own budget from Day 13: the re-ranker may add **at most 300 ms at p95**. It adds about 0.6 to 0.9 s.
- The local BGE re-ranker is not usable here: 13.7 s for 10 passages on my PC.

---

## 2. The decisions

### D1. Hybrid search: default, or only when asked?
| | Option A (my suggestion) | Option B |
|---|---|---|
| What | `SEARCH_MODE=hybrid` is the default; vector stays available in a request | `SEARCH_MODE=vector` stays the default |
| For | better ranking (nDCG@5 0.486 to 0.578, 14 better / 4 worse, p about 0.03); refusals of answerable questions 7 to 2; local, no key, no provider | the fastest path; nothing changes |
| Against | about +0.3 s at the median (the keyword search is the slow part); correct answers stay at 31 of 39 (4 better, 4 worse); on exact names Day 13 showed only a small advantage on 5 questions | the baseline keeps 7 refusals of answerable questions |
| What changes in the code | the default value of one setting in `core/config.py` (a change that I would ask you to make) | nothing |

**My decision:** D1: approve (Option A). Hybrid is the default; vector stays per request. The entry says the gain is in ranking and fewer refusals (7 to 2), not in correct answers (31 of 39, 4 better, 4 worse).

### D2. The Cohere re-ranker: on by default, or off?
| | Option A (my suggestion) | Option B | Option C |
|---|---|---|---|
| What | keep `RERANKER=none`; record the gain; try a faster or licensed re-ranker on the same questions later | `RERANKER=cohere` by default | keep it **off by default**, but use it for tests and for questions where it matters (for example tables) when a request asks |
| For | respects the 300 ms budget; no dependence on a trial key that is not for production | the best answers measured: correct 36 of 39, refusals 0 | the gain where it is largest, no cost for the rest |
| Against | gives up 5 correct answers out of 39 on this set | +0.6 s at the median (p95 about +0.9 s); a trial key with 10 requests a minute and 1,000 a month; not for production; my 300 ms budget has to be replaced by a larger one, which I write down | a per-request choice needs a change in the code, and a rule for when to ask; not built |
| Needs | nothing | a new budget and, for real use, a licensed key | a small code change |

**Evidence for the quality gain:** section 1.2. **Evidence for the cost:** section 1.3 and 1.4.

**My decision:** D2: option A. Keep RERANKER=none; record the gain and cost; retry with a faster or licensed re-ranker later; option C only after there is a rule for when to ask.

### D3. Query rewriting and multi-query: stay off?
- **Evidence against:** Day 13 (25 questions, none of the settings helped) and Day 14 (correct answers 36 to 35; no question got better; 5 of 39 rewrite calls took over 5 s).
- **Cost:** one extra model call per question (and one more embedding).
- **My suggestion:** keep both **off** by default, keep the code, and look at them again only with a set of messy and short questions (Day 14 has few) and a faster model.

**My decision:** D3: approve. Rewriting and multi-query off, code kept.

### D4. The judge: freeze it?
- **What:** model `gemini-3.5-flash-lite`, prompts `judge_correctness@v1` and `judge_faithfulness@v1`. It agreed with my labels on 28 of 30 and 29 of 30 answers (kappa 0.87 and 0.93).
- **Known weaknesses:** it passed two answers that I failed (C04 for correctness was too lenient); it failed one that I passed (C28 for faithfulness, too strict); the code check of its quotes does not match 37% of them exactly.
- **My suggestion:** keep this judge **frozen** (model and prompt versions written next to each result). Any change of the judge's model or prompt means labelling again and comparing again, and two setups are never compared with two different judges.

**My decision:** D4: approve. Judge frozen (gemini-3.5-flash-lite, judge_correctness@v1, judge_faithfulness@v1); weaknesses recorded.

### D5. The held-out questions: run them once now?
- **What:** run the 15 held-out questions (12 answerable) **once**, for the baseline and for the setup chosen in D1 to D3, and report the result separately.
- **Why:** it is the only number that was not used to decide anything.
- **Cost:** a few dozen answer and judge calls, and about 25 search calls (Jina, and Cohere if D2 turns it on). The held-out part holds more Hinglish and follow-up questions than the development part, so it is **not directly comparable**; with 12 questions one question is 8 points of a percentage.
- **After it:** no tuning on these questions. If I change anything because of the result, they are no longer held out, and I say so.
- **My suggestion:** run it once, after D1 to D3.

**My decision:** D5: approve. Run the 15 held-out questions once, for the baseline and for hybrid without re-ranker, as a sanity check and not a score. No tuning after. (Not run yet.)

### D6. Rules for how I work from now on (I suggest writing them down)
1. Search and prompts are tuned on the **development** questions only.
2. Every number is shown with its **count**, for example "36 of 39".
3. A failure found in real use becomes a new **development** item, with an expected answer and a source quote that I write by hand.
4. Two setups are compared only on the same questions, the same judge and the same sources.
5. The time of the search is the median and p95 of a measurement with the count; free-tier stalls are reported, not hidden.

**My decision:** D6: approve, all five rules.

### D7. The smoke check
- It passes locally (`scripts/run_smoke_eval.ps1`) and on GitHub (a workflow ran once; its output equals the baseline). The threshold is one question out of 15.
- **My suggestion:** keep both. Change `evals/fixture/baseline.json` only on purpose, with `--write-baseline`, after reading why a score changed.

**My decision:** D7: approve. Keep the local and GitHub smoke checks; change baseline.json only with --write-baseline.

---

## 3. Other things from Day 14 that wait for me
| # | Thing | What it is | What I decide |
|---|---|---|---|
| 1 | **C21** | my correctness label for C21 (fail) does not agree with my own written rule, and I passed a similar answer, C01 | keep my label and change the rule, or change the label |
| 2 | **How the 30 labels were made** | the calibration is meant to compare the judge with **my own** judgment | write down whether anything helped me; if something did, the calibration is repeated |
| 3 | **The scoring sheets are on GitHub** | the three sheets in `notes/day-14/calibration/` hold long passages of the chemistry book (CC BY-NC-SA 4.0) and of research papers (CC BY 4.0, CC0), and they are in the public repository | keep them and add the attributions, or remove them (the removal from the history takes more work) |
| 4 | **Commit** | the comparison scripts and results, the Day 14 notes and the reading order are not committed | say when; I commit nothing before |
| 5 | **Day 15 branch** | a new branch would carry the uncommitted Day 14 files | commit Day 14 first, then the branch |

**My decision on 1 to 5:**
1. C21: apply the written rule to C21 and C01 and relabel the one that breaks it. **Done:** C21 (correct) changed from fail to pass; C01 already pass. Agreement is now 29 of 30 (kappa 0.93) for correctness; faithfulness is unchanged, 29 of 30 (kappa 0.93).
2. Labelling: write down honestly whether anything helped me. **Open:** only I know this; the calibration is repeated on fresh items if something helped.
3. Scoring sheets: keep, add attributions, check the licence. **Done:** `notes/day-14/calibration/NOTICE.md` and a line in each sheet. The repository has no licence file; the textbook passages keep CC BY-NC-SA 4.0 (non-commercial, share-alike). Not legal advice.
4. Commit Day 14 now, with decisions.md entries 64 to 71. **Done** after this file was updated (see the log in README.md).
5. Day 15 branch after the commit. **Done** after the commit.

---

## 4. What I will write in `decisions.md` after this
A section **"Day 14: evaluation, and what stays in the pipeline"**, entries 64 onward, in the style of the earlier ones:
- **64.** the golden dataset and its rules (60 questions, development and held out, spans and not chunk ids);
- **65.** the metrics that I report and how nDCG's best list is defined;
- **66.** the judge, frozen, with its calibration numbers and its weaknesses (D4);
- **67.** hybrid search (D1);
- **68.** the re-ranker (D2), with the evidence and the cost;
- **69.** query rewriting and multi-query (D3);
- **70.** the questions that no setup finds (L1, L16, L8) and what comes next;
- **71.** the smoke check (D7) and the working rules (D6);
- **72.** the held-out result (D5), when it exists.
Each entry says what was measured, on how many questions, in how many runs, and what it **cannot** show.

## 5. Where the numbers come from
`scripts/results/day14_retrieval_dev.json` (search), `scripts/results/day14_generation_dev.json` (answers and judge), `scripts/results/day14_calibration_round1.json` (the judge against my labels). The full tables and limits: `notes/day-14/testing-results.md`, sections E, F, F2 and G.
