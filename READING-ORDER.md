# Reading order: Day 13 (branch `day-13`)

This branch is the project at the end of **Day 13**: hybrid search, re-ranking and query transformation. It is the Day 12 service plus a keyword search beside the vector search, a re-ranker stage and two ways to change the question before searching. Each can be switched with a setting.

## What was done on Day 13
| Task | Result |
|---|---|
| 1. Keyword search + RRF | PostgreSQL full-text search and a merge by rank. `vector` stays the default; `hybrid` by `SEARCH_MODE` or by `mode` in a request |
| 2. Re-ranker `none \| cohere \| bge` | all three built. `none` is the default. `bge` runs on my PC; its packages are not in the project environment, and it is very slow there |
| 3. Query rewriting and multi-query | built and measured on 25 questions: no setting helped, so both stay off |
| 4. Five questions with exact names | by the rule set before the run, hybrid beat vector, by a small margin (better on 2, worse on 0) |
| 5. Time of each stage | budget: the re-ranker adds at most 300 ms at p95. Cohere added about 726 ms, so the re-ranker stays off |
| 6. Which search found the top chunk | one log line for each search: `vector`, `keyword`, `both` or `none` |

Each result is from a small set of questions and one run. The limits of each are in the log.

## Read in this order
1. **The concepts:** `ai-eng-learning/day-13/README.md`, then:
   - `learning/1.keyword-search.md`, `learning/2.fusion.md`, `Notes/01-rrf-worked-example.md`
   - `learning/3.bi-encoders-vs-cross-encoders.md`, `learning/4.re-rankers.md`, `Notes/02-two-stage-retrieval-and-latency-budget.md`, `Notes/03-what-a-re-ranker-ranks.md`, `Notes/04-re-ranker-rules.md`
   - `learning/5.query-transformation.md`

   Those notes were started before the build. Where they describe the project, the log below is the newer one.
2. **The result:** `notes/day-13/feature-development.md` (what was built), then `notes/day-13/testing-results.md` (what was tested, the numbers and the conclusions).
3. **The log:** the rest of `notes/day-13/README.md`, from the top. It is in the order of the work, so the tasks are **not** in number order:

| Part of the log | About |
|---|---|
| Step 0 to Step 6c | task 1: RRF, how words are matched, the index, the keyword search, hybrid mode |
| Task 2, steps 1 to 8 | the re-ranker stage and Cohere |
| Task 4, steps 1 and 2 | the five exact-name questions |
| Task 3, steps 1 to 8 | query rewriting, multi-query and their measurement ("Where I stopped" was a pause) |
| Task 2, `bge` (two sections) | the checks, the download, the speed test and the integration |
| Task 6, steps 1 to 6 | the log line and its tests |
| Task 5, steps 1 to 4 | the budget, the timings and the decision |

## Then the code
Paths are from the root of the project. `services`, `schemas`, `api`, `core` and `prompts` are in `src/ai_service/`. Read the groups in order; inside a group, read the files as listed.

4. **The keyword search and the merge (task 1)**
   - `alembic/versions/dc9c9cd03744_full_text_index_on_chunks.py`, and `include_object` in `alembic/env.py`
   - `services/keyword_search.py`, `services/fusion.py`, `services/hybrid_search.py`
   - tests: `tests/test_keyword_search.py`, `tests/test_fusion.py`, `tests/test_hybrid_search.py`, `tests/test_hybrid_run.py`
5. **The re-ranker (task 2)**
   - `services/rerank.py` first (what a re-ranker must do, and what happens when it fails), then `services/cohere_rerank.py`, then `services/bge_rerank.py`
   - tests: `tests/test_rerank.py`, `tests/test_cohere_rerank.py`, `tests/test_bge_rerank.py`
6. **Changing the question (task 3)**
   - `prompts/query_rewrite/v1.md`, `prompts/multi_query/v1.md`
   - `services/query_transform.py`, then `services/search_plan.py`
   - tests: `tests/test_query_rewrite.py`, `tests/test_query_variants.py`
7. **Where it all meets (tasks 1, 2, 3 and 6)**
   - `services/retrieval.py`: start at `find_chunks`, at the end of the file; then `merge_wordings`, `FoundBy` and `log_top_result` above it
   - tests: `tests/test_retrieval.py`, `tests/test_retrieval_wordings.py`, `tests/test_retrieval_log.py`
8. **The settings and the two routes**
   - `core/config.py` (the Day 13 settings), `core/exceptions.py` (the new errors), `core/logging.py` (the new log fields)
   - `api/deps.py` (`get_reranker`), `schemas/search.py`, `schemas/ask.py`, `api/v1/search.py`, `api/v1/ask.py`
   - tests: `tests/conftest.py` (the tests force the Day 13 settings off), `tests/test_search_modes.py`, `tests/test_ask_modes.py`, `tests/test_rerank_routes.py`, `tests/test_query_routes.py`
9. **The measurements:** each script says at its top what it reads and what it sends.

| Script (`scripts/`) | For | Results (`scripts/results/`) |
|---|---|---|
| `keyword_match_eval.py` | task 1: how to match words | `day13_keyword_matching.json` |
| `day13_hybrid_eval.py` (questions: `data/day13_exact_queries.json`) | task 4 | `day13_hybrid_eval.json`, `day13_exact_query_vectors.json` |
| `day13_query_transform_eval.py` | task 3 | `day13_query_transform.json`, `day13_transform_replies.json` |
| `day13_stage_timing.py` | task 5 | `day13_stage_timing.json` |

## To run and check it
Copy `.env.example` to `.env` and set `LLM_API_KEY` and `JINA_API_KEY`. `.env.example` does **not** list the Day 13 settings. Their names and defaults are in `core/config.py`:

| Setting | Default | Other values |
|---|---|---|
| `SEARCH_MODE` | `vector` | `hybrid` |
| `RERANKER` | `none` | `cohere` (needs `COHERE_API_KEY`), `bge` |
| `QUERY_REWRITE`, `MULTI_QUERY` | `false` | `true` |

```
uv sync
docker compose up -d --build     # the API applies the new migration when it starts
uv run pytest -q                 # the last full run: 1011 passed
```
> **Search and `/ask` call real services and use tokens.** With `RERANKER=cohere`, the text of the found chunks is also sent to Cohere. Read the terms of your key before sending your own documents.

- **`bge`** needs `torch`, `transformers` and the model files (`BAAI/bge-reranker-v2-m3`, about 2.3 GB). Without them, choosing it gives 503 `RERANKER_NOT_CONFIGURED`. I tested it from a separate environment outside the project. The app downloads nothing.
- **After this migration, do not start an API image built from `day-12` or older on the same database:** its `alembic upgrade head` does not know the new revision and fails.
- **Do not use `docker compose down -v`** on a database you care about: it deletes the data.

**The measurement scripts need my data:** `Day 11 Corpus` in my database. `day13_stage_timing.py` also needs saved vectors in `.eval-cache/`, which is not in git, so on a fresh clone it stops. With `--send`, a script calls real services. Without it, `day13_stage_timing.py` still times the local stages again and **rewrites** the local numbers in its results file.

## Not done or not proved
- Not checked on the running API: the two query flags in the routes, `bge` and the task 6 log line.
- Cohere was timed with 50 chunks only, in one run of 25 requests. Fewer chunks were not timed.
- The quality of Cohere or `bge` ranking on my questions was not measured.
- The keyword search was the slowest local stage (p95 about 0.5 s); I have not looked into why.
- `.dockerignore` does not list `.eval-cache/`.

## Other days
`day-3`, `day-5`, `day-6`, `day-7`, `day-8`, `day-10`, `day-11`, `day-12`, and `main`. Day 9 (embeddings) is in `ai-eng-learning/day-9`.
