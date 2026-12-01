# Day 13: what I tested, the results and the conclusions

What was built is in [feature-development.md](feature-development.md). The full commands and outputs are in [README.md](README.md).

## The conclusions first
| Question | Answer | What I did about it |
|---|---|---|
| Is hybrid better than vector on exact names? | **Yes, but only slightly** (5 questions) | built it; `vector` stays the default |
| Is hybrid better in general? | **Not shown.** On 25 questions with the flags off, each mode was ahead on a different number | no change |
| Does query rewriting help? | **No gain seen** | stays off |
| Does multi-query help? | **No. In hybrid it made results worse** | stays off |
| Does the re-ranker fit in 300 ms? | **No** (Cohere about 726 ms added; BGE far slower) | stays off |
| Does re-ranking improve the order on my questions? | **Not measured** | open |
| Do the code checks pass? | **Yes:** 1011 tests passed | |

All results are from **small question sets, mostly one run**. They guide my defaults; they do not prove how it works on other data.

## Words used in the tables
| Word | Meaning |
|---|---|
| first 5 / first 10 | on how many questions a right result is among the first 5 or 10. More is better |
| hit@5, hit@50 | the same idea, for the first 5 or 50 |
| MRR | how high the first right result is, on average. From 0 to 1; higher is better |
| median | the middle time |
| p95 | 95 of 100 timings are at or below it |

## A. Does the code work? (automated tests)
These use **fake** services. They check the logic, not the quality of search.

| Feature tested | Test file (`tests/`) | New tests | Bugs I added on purpose, all caught in the end |
|---|---|---|---|
| RRF merge | `test_fusion.py` | 11 | 1 |
| Keyword search | `test_keyword_search.py` | 4 | 2 |
| Combining the two lists | `test_hybrid_search.py` | 9 | 3 |
| Running both searches | `test_hybrid_run.py` | 6 | 2 |
| `mode` in `/search` | `test_search_modes.py` | 15 | 2 |
| `mode` in `/ask` | `test_ask_modes.py` | 12 | 2 |
| Re-ranker stage and its failures | `test_rerank.py` | 13 | 4 |
| Cohere client | `test_cohere_rerank.py` | 13 | 2 |
| Finding chunks with a re-ranker | `test_retrieval.py` | 9 | 2 |
| Re-ranker setting in the routes | `test_rerank_routes.py` | 12 | 2 |
| Query rewriting | `test_query_rewrite.py` | 28 | 2 |
| Other wordings | `test_query_variants.py` | 20 | 3 |
| Searching several wordings | `test_retrieval_wordings.py` | 7 | 2 |
| Query flags in the routes | `test_query_routes.py` | 19 | 3 |
| BGE re-ranker | `test_bge_rerank.py`, and 1 more route test | 14 | 8 |
| "Found by" log line | `test_retrieval_log.py` | 13 | 11 |
| **Total** | | **205** | **51** |

**Adding a bug on purpose** shows that a test can fail: I broke the code, saw the tests fail, and restored it. Two tests turned out to be too weak this way or on reading them again, and were fixed:
- a tie rule in RRF: the first test would have passed without the rule;
- the log line: keeping the last keyword position instead of the best one passed at first.

**Last full run:** **1011 passed** (806 before Day 13, plus 205). `mypy src tests`: no issues in 144 files. `ruff check`: one old long line in `core/middlewares.py`. The timing script was added after this run.

**Safety checked by tests:** results and re-ranker input hold only the asker's own organisation's text; no login gives 401; errors, keys and text stay out of the re-ranker logs; the log line has no question or chunk text.

## B. Checks on the real database (read only)
On my PostgreSQL data. These show that it runs and keeps organisations apart.

| What | Result |
|---|---|
| New index added | all 6,780 chunks unchanged; PostgreSQL used the index for a `model_validate` search |
| Keyword search | `model_validate` 109 chunks, `response_model` 41, a code not in my documents 0; no other organisation's chunks |
| Search with injection text | no error, in a read-only transaction |
| Hybrid on 20 questions, two organisations | 200 results: none of another organisation, none repeated, right order |
| `/search` route, both modes | HTTP 200; threshold in hybrid gave 422 |
| `/search` with a **fake** re-ranker | 50 texts sent to it, 0 database connections held while it ran |

**Seen:** in that hybrid run **all 200 results were found by both searches**. With these settings, any chunk found by both ranks above any chunk found by only one (`2/110 > 1/61`). So a chunk that only the keyword search finds has little chance to reach the top. I did not try other settings.

## C. How should keyword search match words? (20 questions)
A hit is a right **document**.

| Way | hit@5 | hit@50 | MRR |
|---|---|---|---|
| `english`, **all** words must match | 4 | 6 | 0.215 |
| `english`, **any** word | 14 | 19 | 0.613 |
| `english`, any word, dots read as spaces (**chosen**) | 15 | 19 | 0.623 |

**Conclusion:** requiring all words fails for normal questions. The chosen way is a little better than keeping dots, but some questions moved up and others down, and I chose it after looking at these results.

## D. Vector against hybrid on exact names (5 questions)
The questions had an error code, a setting name, a class name, a model name and an equation name. The winning rule was written **before** the run. The numbers are the position of the first chunk with the answer (1 is best).

| Question | Exact term | Vector | Hybrid |
|---|---|---|---|
| X1 | `class-not-fully-defined` | 1 | 1 |
| X2 | `validate_by_name` | 1 | 1 |
| X3 | `OAuth2PasswordRequestForm` | 2 | **1** |
| X4 | `granite-encoder-small-multilingual` | 3 | **2** |
| X5 | `Henderson-Hasselbalch` | 2 | 2 |

Hybrid: **better on 2, the same on 3, worse on 0**. Both had the answer in the first 5 on all 5.

**Conclusion:** hybrid passed my rule, by one position on two questions. Vector search was already good here, so this does **not** show a case where vector search misses an exact name.

## E. Query rewriting and multi-query (25 questions, real model)
20 questions where a right document counts, and the 5 above where a chunk with the answer counts. The rule, written before the run: a setting **helps** only if more questions move up than down **and** the first 5 does not drop.

| Mode | Setting | first 5 | first 10 | MRR | moved up / down | Helps? |
|---|---|---|---|---|---|---|
| vector | off | 22/25 | 23/25 | 0.727 | | |
| vector | rewrite | 22/25 | 23/25 | 0.707 | 0 / 1 | no |
| vector | multi | 22/25 | 22/25 | 0.711 | 1 / 2 | no |
| vector | both | 22/25 | 22/25 | 0.691 | 1 / 3 | no |
| hybrid | off | 21/25 | 23/25 | 0.792 | | |
| hybrid | rewrite | 21/25 | 23/25 | 0.785 | 0 / 1 | no |
| hybrid | multi | 19/25 | 23/25 | 0.720 | 0 / 4 | no |
| hybrid | both | 19/25 | 23/25 | 0.713 | 0 / 5 | no |

**Time added before the search**
| Setting | median | max |
|---|---|---|
| rewrite | 1,231 ms | 5,017 ms |
| multi | 3,411 ms | 14,060 ms |
| both | 5,986 ms | 19,544 ms |

These are single timings, not a p95. Where an embedding failed, its waiting time is missing, so those are too low.

**What happened in the run:** 53 model and 64 embedding requests. **14 model calls ran past the 5 s limit** and 3 embeddings failed. Rewriting changed only 3 of the 25 questions. Multi-query searched other wordings on 18.

**Vector against hybrid with the flags off:** hybrid had a higher MRR (0.792 against 0.727) but a right result in the first 5 on **fewer** questions (21 against 22). So this does not say that one mode is better in general.

**Conclusion:** neither flag helped, and both cost seconds. **Both stay off.** My questions were mostly clear, well-spelled English, where rewriting has little to fix. Messy or very short questions were not tried.

## F. Cohere: one first request (made-up text)
HTTP 200 in 659 ms. The sentence about the banana ranked first for "Which fruit is yellow?" (score 0.7854).
**Conclusion:** the key, the model name and my client work. One request says nothing about speed in general or about quality.

## G. BGE on my PC (made-up text)
**Speed** (median of 3 runs, passages of 324 to 325 tokens)
| Passages | Time |
|---|---|
| 10 | 13.7 s |
| 20 | 26.8 s |
| 50 | 66.8 s |

Loading took 15.9 s. The test process used up to 3.20 GB of RAM. Three short sentences took 374 ms. Docker was running too.

**Ordering:** for "Which fruit is yellow?" the banana sentence was first (0.9779). Asked in Hindi it was still first, with a low score (0.1823). This is one example, not a quality test.

**The real model through `/search`** (temporary database, fake embeddings)
| Case | Result |
|---|---|
| first search, model not loaded | search order kept after the 3 s limit |
| second search | re-ranked in 0.33 s, banana first |
| 10 long passages | search order kept after 3.00 s |
| another question meanwhile | search order kept, in 0.002 s |
| after the time-out | stopped 9.0 s later, then worked again |

**Conclusion:** BGE **works** and fails safely, but on this PC it is **too slow** for chunks like mine. It stays an option, outside the project environment.

## H. Time of each stage, and the 300 ms budget
The budget was set **before** timing: the re-ranker may add at most 300 ms at p95. "Added" means its own request plus fetching 50 chunks instead of 5.

**Local stages** (25 questions, 5 rounds, 125 timings each; the run together with the real requests)
| Stage | median | p95 |
|---|---|---|
| vector search, 5 results | 41.8 ms | 58.3 ms |
| vector search, 50 results | 57.5 ms | 76.4 ms |
| keyword search, 50 results | 231.7 ms | 565.8 ms |
| RRF merge | 0.5 ms | 0.7 ms |
| extra to fetch 50 instead of 5 | 16.3 ms | 25.1 ms |

An earlier local run gave close numbers (keyword p95 534.1 ms, extra 23.7 ms).

**Outside services** (25 requests each, no failures)
| Stage | median | p95 | max |
|---|---|---|---|
| question to vector (Jina) | 547.9 ms | 786.8 ms | 875.9 ms |
| Cohere re-rank of 50 chunks | 556.9 ms | 700.9 ms | 701.7 ms |

**Verdict:** 700.9 + 25.1 = **726.0 ms added. Over the budget.** 0 of 25 requests were within it; even the fastest Cohere request took 492 ms alone.

**Conclusions**
- **The re-ranker stays off.** I did not raise the budget after seeing the result.
- The slowest stages here are outside calls (embedding, re-ranking) and the **keyword search**. I have not looked into why the keyword search is slow.
- Merging costs almost nothing.

**Limits:** one run from my PC and network, with pauses, not under load. With 25 requests the p95 is the second slowest one. The 726 ms is the sum of two p95s. Fewer than 50 chunks were not timed.

## I. The "found by" log line
One `/search` and one `/ask` with fake services each wrote a line with all fields. A fake re-ranker moved the 4th chunk to the top, and the line showed `rank_before_rerank: 4`. Neither line had the question or chunk text.
**Conclusion:** it works in tests. It was **not seen on the running API**, and it shows who found the top chunk, not whether that chunk is right.

## What was not tested
- Whether Cohere or BGE gives a **better order** on my questions.
- The **quality of answers** from `/ask` with any Day 13 feature (that is Day 14).
- A hybrid `/ask` with the real model on PostgreSQL.
- The query flags, `bge` and the log line on the running API.
- Behaviour under many requests at once.
- Messy, very short, or many Hindi and Hinglish questions.
