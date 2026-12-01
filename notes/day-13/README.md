# Day 13: hybrid search, re-ranking and query transformation

**Build target:** keyword search + vector search + RRF + an optional re-ranker, all behind config flags.

## The tasks
1. Add a keyword retriever next to vector search; fuse the two with RRF.
2. Add a re-ranker behind `RERANKER=none|cohere|bge`.
3. Add query rewriting and multi-query behind flags.
4. Write 5 queries with exact codes, IDs or names; confirm hybrid beats pure vector search on them.
5. Measure the latency cost of each stage; the re-ranker must stay within the latency budget.
6. Log, for each query, which stage found the final top chunk (vector, keyword, both).

## How I work
I type the app code, one small step at a time. Branches, empty files, tests and checks are run for me, and I read the output.

## Step log

### Step 0. A branch for the day
```
git switch -c day-13        # from day-12 (2ad7cd9)
```
It starts from `day-12`, because `/ask` and its search are there. **Day 12 is not finished:** task 4 still needs the answers and my scores, and task 5 is only planned. Until task 4 is done, Day 13 does not change the chunkers, the query embedding or how `/ask` builds its sources and prompt, because the Day 12 comparison uses that code.

### Task 1, the order of steps
| Step | What |
|---|---|
| 1 | RRF: a function that merges ranked lists |
| 2 | choose how the keyword query matches words, by measuring |
| 3 | a full-text index in the database |
| 4 | the keyword search, filtered by tenant |
| 5 | hybrid search behind a setting, off by default |
| 6 | use it in `/search` and `/ask` |

### Step 1. RRF: merge ranked lists (nothing sent, no database)
I typed `src/ai_service/services/fusion.py`:
- `reciprocal_rank_fusion({"vector": [...], "keyword": [...]})` gives each chunk `1 / (60 + rank)` from every list that has it, and sorts the highest total first.
- Only **positions** are used, never the search scores, because a cosine score and a keyword score are not on the same scale.
- Each result keeps `ranks` (which list, which position). Task 6 needs this.
- Equal totals: the better single rank first, then the smaller id, so the order is always the same.

**One fix, not made by me:** the file had no newline at the end; it was added. Nothing else changed.

**Tests** (new file `tests/test_fusion.py`): the worked example calculated by hand (order A, C, B, E, D, F), which list found each chunk, empty and identical lists, both tie rules, a repeated id, and the effect of `k`.
- The first version of the better-rank tie test was wrong: the chunk that should win also had the smaller id, so it would pass without that rule. After the fix, I checked it by removing the rule from the code for one run:
```
--- with the better-rank rule removed
FAILED tests/test_fusion.py::test_equal_scores_are_ordered_by_the_better_single_rank
1 failed, 10 passed
your file restored, identical
11 passed
```
**Checks:** `ruff check` and `ruff format --check` passed on both files; `mypy src tests`: `Success: no issues found in 121 source files`; full test suite: `817 passed`.

Nothing in the app calls this function yet.

### Step 2. How should the keyword query match words? (read only, nothing sent)
New: `scripts/keyword_match_eval.py`. The 20 labelled queries of Day 9 on `Day 11 Corpus` (4,683 chunks), first 50 results. A hit means a chunk of a labelled document. The 4 arXiv labels have no `.pdf`; the script adds it and leaves the labels file as it is. There is no index yet, so no time is measured.

**First run (finished), 12 ways.** `norm 1` divides `ts_rank` by 1 + log(chunk length).
```
config   words  norm | any result  hit@5  hit@50  MRR    | matching chunks (median)
simple   all       0 |          1      1       1  0.050  |        0.0
simple   all       1 |          1      1       1  0.050  |        0.0
simple   any       0 |         20     11      18  0.424  |    4,105.0
simple   any       1 |         20     15      18  0.553  |    4,105.0
english  all       0 |         11      4       6  0.215  |        1.0
english  all       1 |         11      4       6  0.212  |        1.0
english  any       0 |         20     14      19  0.613  |    1,086.5
english  any       1 |         20     16      19  0.507  |    1,086.5
hindi    all       0 |         11      4       6  0.215  |        1.0
hindi    all       1 |         11      4       6  0.212  |        1.0
hindi    any       0 |         20     14      19  0.613  |    1,086.5
hindi    any       1 |         20     16      19  0.507  |    1,086.5
```
- **"All words" does not work for questions:** at best 6 of 20 in the first 50.
- **`english` any word** finds a labelled document in the first 50 for **19 of 20**. The one miss in the four `any` ways I looked at question by question is query 14 (enthalpy of water), whose labelled document is a table appendix.
- `norm 1` against `norm 0` (english, any): 2 more queries in the top 5 (16 against 14), but a lower MRR (0.507 against 0.613). With 20 queries this does not decide it.
- By language (hit@5 / hit@50 / queries), english any, norm 0: en 11/14/15, Hinglish 3/4/4, Hindi 0/1/1.
- `english` and `hindi` gave **identical** results for every query. Only one query is in Hindi, and the corpus is English. They do differ on Hindi words: `hindi` turns `किताबें` into `किताब`, `english` leaves it.

**A weakness the totals do not show:** the "any" query is built from `plainto_tsquery`, which **splits a code name**:
```
response_model  | simple: 'response' & 'model'  | english: 'respons' & 'model'
ERR_4021        | english: 'err' & '4021'
```
With `&` changed to `|`, a chunk that only says "model" matches `response_model`.

**Added after seeing that: `any-kept`.** One `phraseto_tsquery` for each word between spaces, joined with `|`, so the parts of a code name must stand next to each other. (The first run with it was stopped by accident; I ran it again.)

**Second run (finished), 18 ways.** The 12 rows above came out the same. The 6 new ones:
```
config   words     norm | any result  hit@5  hit@50  MRR    | matching chunks (median)
simple   any-kept     0 |         20     11      18  0.424  |    4,105.0
simple   any-kept     1 |         20     15      18  0.553  |    4,105.0
english  any-kept     0 |         20     14      19  0.613  |    1,050.0
english  any-kept     1 |         20     16      19  0.507  |    1,050.0
hindi    any-kept     0 |         20     14      19  0.613  |    1,050.0
hindi    any-kept     1 |         20     16      19  0.507  |    1,050.0
```
With `english`, `any-kept` changed the rank of the first right result for **none** of the 20 queries, norm 0 or 1.

**Code names** (counts of chunks, one read-only query; "exact text" ignores case):
| Name | split, any word | kept together | exact text |
|---|---|---|---|
| `response_model` | 1,475 | 41 | 30 |
| `model_validate` | 1,615 | 50 | 83 |
| `pydantic.deprecated` | 0 | 0 | 2 |
| `ERR_4021` (not in the corpus) | 10 | 0 | 0 |

**Second weakness: dots.** PostgreSQL keeps dotted text as one term, so a search for the shorter name misses it:
```
BaseModel.model_validate            ->  'basemodel.model':1 'valid':2
pydantic.deprecated.tools.schema_of ->  'pydantic.deprecated.tools.schema':1
```
**Tried: read every dot as a space**, in the chunk text and in the query (`replace(text, '.', ' ')`), with `any-kept`:
| Name | kept together | dots as spaces | chunks with the exact text that it misses |
|---|---|---|---|
| `response_model` | 41 | 41 | 0 |
| `model_validate` | 50 | 109 | 0 |
| `pydantic.deprecated` | 0 | 2 | 0 |

It finds every chunk that has the exact text for these names. It also matches chunks without that exact text (109 against 83); I did not read them.

On the 20 queries (a temporary script with the same queries and labels; `english` only):
```
norm 0 dots kept     : hit@5 14 | hit@50 19 | MRR 0.613
norm 0 dots as spaces: hit@5 15 | hit@50 19 | MRR 0.623
       ranks that changed: q1: 9 -> 10, q2: 4 -> 6, q7: 21 -> 23, q8: 1 -> 2, q9: 2 -> 1, q16: 6 -> 4, q19: 9 -> 3
norm 1 dots kept     : hit@5 16 | hit@50 19 | MRR 0.507
norm 1 dots as spaces: hit@5 16 | hit@50 19 | MRR 0.575
       ranks that changed: q7: 5 -> 4, q9: 5 -> 1, q19: 2 -> 1
```
With norm 0, some queries moved up and some down.

**Proposed for the next steps (not decided yet):** `english`, any word, code names kept together, dots read as spaces, `ts_rank` with norm 0.
- `english` or `hindi` made no difference here. `hindi` would help with Hindi **documents**, which I do not have. Changing it later means building the index again.
- Norm 0 or 1 is not decided by 20 queries (hit@5 15 against 16, MRR 0.623 against 0.575). Norm 0 is the simpler one.
- These choices were made on these queries and four names, two of the changes **after** seeing results. They may fit these better than new queries.

**Limits:** 20 queries, mostly English, written for the vector search of Day 9; none of them is an exact-code query (task 4 writes those). A hit is a right document, not a right chunk. The vector search was not run here, so this does not say whether adding keyword search helps.

### Step 3. The full-text index (migration `dc9c9cd03744`)
`day-13` was first moved forward to `cc4674d` (a fast-forward), so it has all of Day 12. I went on with the matching method proposed in step 2.

The empty file was made with `alembic revision -m "full text index on chunks"`; I typed `upgrade` and `downgrade`. It is an index on an **expression**, so it adds no column and changes no row:
```
alembic upgrade 3951de4daf53:dc9c9cd03744 --sql          (printed, not run)
CREATE INDEX ix_chunks_text_fts ON chunks USING gin (to_tsvector('english', replace(text, '.', ' ')));

alembic downgrade dc9c9cd03744:3951de4daf53 --sql        (printed, not run)
DROP INDEX ix_chunks_text_fts;
```
(A lint warning about the `typing` import is on a line that Alembic generated.)

**Tried on a throwaway database** (new and empty, on the same server, dropped afterwards; a temporary script):
```
upgrade head      -> exit 0   index there
    query with the same expression uses the index: True
    query without replace()        uses the index: False
downgrade -1      -> exit 0   index: not there
upgrade head      -> exit 0   index there again
alembic check     -> FAILED: Detected removed index 'ix_chunks_text_fts' on 'chunks'
```
(The two index checks switch sequential scans off, because the table was empty. They show that the index **can** be used, not that PostgreSQL will choose it for my data.)

- **The search must write the expression exactly as the index does**, or PostgreSQL does not use the index.
- **Problem found:** the index is not in the SQLAlchemy models, so `alembic check` takes it for an index to remove. The next autogenerated migration would drop it. I do not declare it in the model, because the unit tests build the tables on SQLite, which has no `to_tsvector`. **Fix:** tell Alembic in `alembic/env.py` to leave this index alone (next step).

**My database is unchanged:** `alembic current` is still `3951de4daf53`.
**Careful:** the `api` container runs `alembic upgrade head` when it starts. Rebuilding its image would apply this migration.

#### The fix in `alembic/env.py`
I added `include_object`: autogenerate now skips the indexes listed in `INDEXES_ONLY_IN_MIGRATIONS` (only `ix_chunks_text_fts`). Only the spacing between the blocks was corrected after I typed it.

**The throwaway database again:** upgrade, downgrade and upgrade worked as before, and `alembic check` now **passes** (exit 0). The function was also called by itself: it skips only the index `ix_chunks_text_fts`; `ix_chunks_embedding_hnsw`, `ix_chunks_tenant_id` and the table are still compared.

**Tests:** `817 passed in 54.70s`. The tests do not run the migrations. `mypy src tests` passed.

**My database is still at `3951de4daf53`:** the index is not applied yet.

#### Applied to my database (after my approval)
The queue was empty. Order: **build the new api image first**, then the migration, then restart the api. The api container runs `alembic upgrade head` when it starts, so an old image against a newer database would probably fail to start.
```
select count(*), md5(...) from chunks;  (every tenant, before)   -> 6780 rows, md5 121f0eda02aa059715f91f2046e690fe
docker compose build api                -> exit 0; dependencies and tokenizer layers CACHED
uv run alembic upgrade head             -> Running upgrade 3951de4daf53 -> dc9c9cd03744, full text index on chunks
docker compose up -d --wait api         -> api Healthy; /health {"status":"ok"}; 0 warning or error lines
```
**Afterwards**
```
all chunks (every tenant)   6780 rows, md5 121f0eda02aa059715f91f2046e690fe   (the same as before)
old corpus                  THE OLD CORPUS IS UNCHANGED
alembic current             dc9c9cd03744 (head)
alembic check               No new upgrade operations detected.
index                       valid: true, 3336 kB
chunks matching model_validate in Day 11 Corpus: 109   (the same count as in step 2, without an index)
```
I ran `analyze chunks` (it refreshes PostgreSQL's statistics), then `explain` for a `model_validate` search, with no setting changed:
```
Bitmap Heap Scan on chunks
  ->  Bitmap Index Scan on ix_chunks_text_fts
        Index Cond: (to_tsvector('english'::regconfig, replace(text, '.', ' ')) @@ '''model'' <-> ''valid'''::tsquery)
```
So PostgreSQL chose the index for this query. I did not measure speed, and a query that matches many chunks may be planned differently.

- **From now on:** `day-12` and older branches do not have this migration. Building the api from one of them against this database would probably fail at start.
- **Noticed:** the new image also contains `.eval-cache/` (the local vectors and answers of Day 12), because `.dockerignore` does not list it. It holds no keys, and the image is only on my machine. Fix: add `.eval-cache/` to `.dockerignore` (not done).
- Nothing was sent to Jina or a model. The worker and the frontend containers were not rebuilt.

### Step 4. The keyword search (read only checks, nothing sent)
I typed `src/ai_service/services/keyword_search.py`: `keyword_search(session, tenant_id=..., question=..., limit=...)`.
- One phrase for each word of the question, joined with `|` (any of them). Inside a word a dot is read as a space.
- The tenant filter is in the query. The question, tenant and limit are sent as values, not put into the SQL text.
- The chunk expression is written like the index, with its values in the SQL.
- `score` is `ts_rank`, not a cosine similarity. It returns the same result shape as the vector search. **Nothing calls it yet.**

Before I typed it, the same code was run from a temporary file. **One fix, not made by me:** the missing newline at the end of the file.

**Different from the dots test of step 2:** there the question was split at dots **before** it was cut into words, so a dotted name became two separate words. Here a dotted name stays one phrase.

**On PostgreSQL, read only** (temporary scripts):
```
20 labelled queries: hit@5 15 | hit@50 19 | MRR 0.623      (the same totals as step 2)
response_model          41 chunks
model_validate         109 chunks
pydantic.deprecated      2 chunks
ERR_4021                 0 chunks
unknown tenant / only common words           0 results, no error
search symbols                               0 results, no error
injection text                               5 results, no error (read-only transaction)
the app's own SQL for 'model_validate' uses ix_chunks_text_fts: True
Day 11 Corpus      109 results | only its own chunks: True | best first: True
old Corpus Tenant   78 results | only its own chunks: True | best first: True
THE OLD CORPUS IS UNCHANGED
```
**Tests** (new file `tests/test_keyword_search.py`, 4 tests). SQLite cannot run this query, so they check what is sent, how rows become results, and that the search expression is the same as in the migration. They use a fake session and **do not show what the SQL finds**; that is the live check above.
```
if the search drifts from the index:  1 failed (test_the_search_uses_the_same_expression_as_the_index)
if the tenant filter is removed:      1 failed (test_the_sql_filters_by_tenant_and_limits)
your file restored, identical
full suite: 821 passed | mypy src tests: no issues in 123 source files
```

### Step 5a. The setting for hybrid search
I added two settings to `core/config.py`:
| Setting | Default | Allowed |
|---|---|---|
| `SEARCH_MODE` | `vector` (search as before) | `vector`, `hybrid` |
| `HYBRID_CANDIDATES`: results each search gives to the merge | 50 | 1 to 100 |

**No fix was needed.** Checked: the app reads `vector` and 50 with my `.env`; `hybrid`, 1 and 100 are accepted; `keyword`, `Hybrid`, 0 and 101 are refused. `ruff` and `mypy` passed; full suite: `821 passed in 54.07s`. **Nothing reads these settings yet.**

### Step 5b. The two result lists as one (no database, nothing sent)
I typed `src/ai_service/services/hybrid_search.py`: `combine(vector_results, keyword_results, limit=...)`.
- The order comes from my RRF function, so only **positions** count. Each chunk appears once.
- In a result, `score` is now the RRF score. It only gives the order. It is not a cosine similarity (`SearchResultItem` still describes `score` as one: to fix when `/search` uses this).
- Each hit keeps `vector_rank`, `keyword_rank` and `found_by` (`vector`, `keyword`, `both`) for task 6.
- The given results are not changed; a copy gets the new score.

Before I typed it, the same code was tried from a temporary file on the worked example: order A, C, B, E. **One fix, not made by me:** the missing newline at the end of the file.

**Tests** (new file `tests/test_hybrid_search.py`, 9 tests). To see that they catch mistakes, the file was broken on purpose three times and then restored:
```
found_by wrong for a keyword-only hit  -> 2 failed
limit ignored                          -> 3 failed
old score kept                         -> 1 failed
your file restored, identical
full suite: 830 passed | mypy src tests: no issues in 125 source files
```
**Nothing calls `combine` yet.** These tests do not show that hybrid search finds better results than vector search; that is task 4.

### Step 6a. One function that runs both searches
I added `hybrid_search(...)` to `services/hybrid_search.py`: the vector store, then the keyword search, both with the same `tenant_id`, then `combine`. Each search is asked for `candidates` results, or `limit` if that is more. They run one after the other: one database session cannot run two queries at the same time.

**One fix, not made by me:** the missing newline at the end of the file.

**Tests** (new file `tests/test_hybrid_run.py`, 6 tests; both searches are fakes). Broken on purpose twice, then restored:
```
keyword search given another tenant  -> 1 failed
candidates ignored                   -> 2 failed
your file restored, identical
full suite: 836 passed | mypy src tests: no issues in 126 source files
```
**On PostgreSQL, read only** (a temporary script): the 20 questions with their vectors saved on Day 10, top 5, 50 candidates. Nothing sent.
```
Day 11 Corpus      20 questions | 100 results | of another tenant: 0 | repeated: 0 | wrong order: 0 | found by {'both': 100}
old Corpus Tenant  20 questions | 100 results | of another tenant: 0 | repeated: 0 | wrong order: 0 | found by {'both': 100}
THE OLD CORPUS IS UNCHANGED
```
It shows that the function runs and keeps tenants apart. It does **not** compare the quality with vector search.

**Noticed: all 200 results were found by both searches.** With k = 60 and 50 candidates, the arithmetic says why this can happen:
```
worst chunk found by both (50th and 50th):  2/110 = 0.01818
best chunk found by only one search (1st):  1/61  = 0.01639
```
So **any** chunk in both lists ranks above **any** chunk in only one. A chunk that only the keyword search finds (for example an exact code that is not in the vector top 50) can reach the top 5 only when fewer than 5 chunks are in both lists. This matters for task 4. Possible changes (fewer candidates, a smaller k, weights) are **not tested**; I leave the settings as they are and measure on task 4's queries.

### Step 6b. `/search` with a `mode` per request
**Two decisions**
- **Threshold in hybrid mode: refused.** `threshold` is a cosine similarity (added on Day 10, commit `5a57a7c`; the plan's Day 10 section does not ask for it, and I found no recorded reason). Keyword results have none. Refusing is better than ignoring it without telling the caller.
- **Both searches stay usable at the same time:** one endpoint with an optional `mode` in the request (`vector` or `hybrid`). Left out, `SEARCH_MODE` decides. The other choices were a second endpoint, or renaming `/search` (which would change the frontend and tests).

**Changes:** `core/exceptions.py` (`ThresholdNotSupportedError`, 422 `THRESHOLD_NOT_SUPPORTED`), `api/v1/search.py` (chooses the mode; refuses the threshold **before** the question is embedded), `schemas/search.py` (`mode`; the description of `score`). I had typed the new error class; I asked for the rest of this step to be written for me. The same code was first tried on a temporary copy of the app.

**Tests** (new file `tests/test_search_modes.py`, 15 tests; the embedding, vector store and keyword search are fakes): which mode is used in the four combinations, the threshold in vector mode, its refusal in hybrid mode before anything is sent, unknown modes, the signed-in tenant and the candidate setting in both searches, no access without a login.
```
threshold refusal removed   -> 4 failed
the request's mode ignored  -> 5 failed
route restored, identical
full suite: 851 passed | mypy src tests: no issues in 127 source files
```
**The real route on PostgreSQL** (a temporary script; the signed-in user replaced by a stand-in, the question vectors saved on Day 10, any outgoing request set to fail; nothing was sent):
```
server SEARCH_MODE: vector
Day 11 Corpus      mode (left out)  [200] | 100 results | of another tenant: 0 | scores 0.3009 to 0.9070
Day 11 Corpus      mode vector      [200] | 100 results | of another tenant: 0 | scores 0.3009 to 0.9070
Day 11 Corpus      mode hybrid      [200] | 100 results | of another tenant: 0 | scores 0.0230 to 0.0328
old Corpus Tenant  mode (left out)  [200] | 100 results | of another tenant: 0 | scores 0.2819 to 0.8595
old Corpus Tenant  mode vector      [200] | 100 results | of another tenant: 0 | scores 0.2819 to 0.8595
old Corpus Tenant  mode hybrid      [200] | 100 results | of another tenant: 0 | scores 0.0223 to 0.0328
mode hybrid + threshold 0.4 -> HTTP 422 THRESHOLD_NOT_SUPPORTED
mode vector + threshold 0.4 -> HTTP 200, 5 results
THE OLD CORPUS IS UNCHANGED
```
The running `api` container reloaded the code: healthy, and its API description has `mode`. **Not tried:** a request with a real login to the running container, which would send the question to Jina. This check does **not** compare the quality of the two modes.

- A client that reads `score` must know the mode: in hybrid it is a small number that only gives the order. The response does not say which mode was used.
- The frontend Search page sends no `mode`, so it follows `SEARCH_MODE`. In hybrid mode, a value in its threshold field would now get the 422 error.

### Step 6c. `/ask` with the same `mode`
I asked for this step to be written for me. `schemas/ask.py` has the optional `mode`; `api/v1/ask.py` uses `hybrid_search` when the mode (else `SEARCH_MODE`) is `hybrid`. Both searches use `search_query`, the question after the follow-up rewrite. The mode belongs to one request; the conversation does not remember it. The same edits were first tried on a temporary copy of the app.

**Tests** (new file `tests/test_ask_modes.py`, 12 tests; fake model, embeddings and keyword search; SQLite): which mode is used in the four combinations, the rewritten question in a follow-up, the mode not kept for the next question, the signed-in tenant and the candidate setting, sources in the combined order and cut to the limit, an answer from a chunk only the keyword search found, unknown modes.
```
keyword search given the user's words, not the rewrite  -> 1 failed
the request's mode ignored                              -> 5 failed
route restored, identical
full suite: 863 passed | mypy src tests: no issues in 128 source files
running api: healthy, AskRequest has mode
THE OLD CORPUS IS UNCHANGED
```
**Not run:** a hybrid `/ask` on PostgreSQL with the real model. `hybrid_search` itself was checked on PostgreSQL in step 6a. The answers' quality in hybrid mode is not measured.

**Task 1 is built:** keyword search and vector search, merged with RRF, behind a setting, in `/search` and `/ask`. Whether hybrid is **better** is task 4.

## Task 2: a re-ranker behind `RERANKER=none|cohere|bge`

### Task 2, step 1. What each way needs (nothing installed, downloaded or sent)
A re-ranker reads the question together with each candidate chunk and puts the candidates in a new order. My note's plan: about 50 candidates in, 5 out, with a timeout, and **if it fails, keep the hybrid order**.

**My computer**
| | |
|---|---|
| RAM | 15.9 GB, 2.8 GB free when checked |
| CPU | Intel i5-11400F, 6 cores, 12 threads |
| graphics card | GeForce GT 730 (I do not count on it for this) |
| free disk C: | 15.8 GB |
| Docker | 12 CPUs, about 7.7 GB memory |
| installed | `tokenizers`, `huggingface-hub`, `numpy`; **no** `torch`, `transformers`, `onnxruntime` or `cohere` |
| keys in `.env` (names only looked at) | a Jina key; **no** Cohere key |

**From the web (searched 2026-11-30; limits and prices change, so check again before use)**
| | Cohere (hosted) | BGE `bge-reranker-v2-m3` (on my PC) | Jina (hosted) |
|---|---|---|---|
| In the config of the task | yes | yes | **no** (the plan names it under hosted re-rankers) |
| Needs | a new account and a trial key | a download: the model file is listed at 2.27 GB, plus the libraries to run it (size not checked); Apache-2.0 | nothing new |
| Free limits | trial key: 1,000 calls a month, Rerank 10 a minute ([Cohere docs](https://docs.cohere.com/docs/rate-limits)); not for production or commercial use | none | free key: 100 requests and 100,000 tokens a minute; the tokens come from the same balance as my embeddings ([Jina](https://jina.ai/reranker/)) |
| Text that leaves my machine | the question and the candidate chunks | nothing | the question and the candidate chunks |

**Estimates, not measured**
- 50 candidates of up to 400 tokens are up to about 20,000 tokens for **one** re-ranking. With Jina's token limit that is about 5 re-rankings a minute.
- BGE on this CPU with the memory that is free now may be slow or run short of memory. **I have not run it**, so I do not know its speed or whether it fits the plan's example budget of +300 ms at p95.
- With Cohere's 10 calls a minute, 200 timings for a p95 take at least 20 minutes.

**Not checked:** which Cohere model to use (and its languages), what Cohere does with the text sent on a trial key, and Jina's current re-ranker model name.

### Task 2: how many Jina tokens will the plan need? (added before choosing)
**Recorded so far** (passage embeddings, from my notes):
| Run | Tokens billed |
|---|---|
| Day 9 corpus, and its trial run | 1,270,018 + 18,257 |
| Day 11, two uploads of `cors.md` | 3,538 |
| Day 11, loading `Day 11 Corpus` | 1,403,236 |
| Day 12, task 4 | 1,903,008 |
| **Total** | **4,598,057** |

Not in it: the tokens of search questions (not logged; each is short) and any run that is not in my notes. The free grant of a new key is 10M tokens (my Day 9 note), so **at most about 5.4M** can be left, if one key was used for everything. The real balance is only on Jina's dashboard.

**Re-ranking with Jina, an estimate.** Assumed: 50 candidates of about 300 tokens (the average chunk of `Day 11 Corpus`) = about **15,000 tokens for one re-ranking**, and that Jina counts the candidate text (its exact counting rule not checked). The numbers of runs are my reading of the plan:
| Use | Re-rankings | Tokens |
|---|---|---|
| Day 13: 25 questions once | 25 | 375,000 |
| Day 13: 200 timings for a p95 | 200 | 3,000,000 |
| Day 14: 60 questions, 2 setups with the re-ranker | 120 | 1,800,000 |
| Day 20: 60 questions, 3 strategies | 180 | 2,700,000 |
| Day 22: 30 questions | 30 | 450,000 |
| **Sum, each once, nothing reused** | **555** | **about 8.3M** |

So with these assumptions, **the free tokens left would not be enough** for Jina re-ranking, before any new embeddings (a Day 22 corpus as big as mine now would be about 1.4M more). Saving re-ranker results and fewer timing runs would lower it. The same 555 re-rankings are under Cohere's 1,000 calls a month, if repeats and retries stay low. Chat model tokens are not part of this estimate.

### Task 2: Cohere's pages, checked again (2026-11-30)
I looked at a Cohere blog page about a free developer tier and compared it with the current pages.
| Page | What it said |
|---|---|
| [blog: free developer tier](https://cohere.com/blog/free-developer-tier-announcement) | dated **18 October 2022**; the article text could not be read by the tool, so I take no limits from it |
| [docs: rate limits](https://docs.cohere.com/docs/rate-limits) (no date shown) | trial keys: **Rerank 10 requests a minute**; it states a limit of 1,000 API calls a month |
| [pricing](https://cohere.com/pricing) (no date shown) | trial calls are free and rate limited, **not for production or commercial use**; for Rerank pricing, one "search" is one question with up to 100 documents, and a document over 500 tokens is split. No price per search was in the text that was read |

- My chunks are at most 400 tokens without headers, so 50 candidates fit in one search of that definition. The question's own tokens and the model's limits are not checked.
- **Still unknown:** how Cohere uses or keeps the text sent with a trial key; none of these three pages says. The privacy policy was not read.

### Task 2: chosen, Cohere first
I created a Cohere key and added it to `.env` myself as `COHERE_API_KEY`. Checked without showing the value: the line has a value; `.env` is ignored by git and not tracked; the app settings load with it. **No request was sent to Cohere.** The key is not tested.
BGE is not decided yet (the plan's skills list also names an open re-ranker).

### Task 2, step 2. The re-ranker settings (nothing sent)
I asked for these two edits of `core/config.py` to be made for me.
| Setting | Default | Allowed |
|---|---|---|
| `RERANKER` | `none` (keep the order) | `none`, `cohere`, `bge` (not built) |
| `COHERE_API_KEY` | not set | a secret; an empty value counts as not set |
| `RERANK_CANDIDATES`: how many candidates are re-ranked | 50 | 1 to 100 |

**Checked** (the key's value was never printed):
```
with my .env: RERANKER = none | RERANK_CANDIDATES = 50
COHERE_API_KEY: set: True | is a SecretStr: True
the value appears in str() or repr() of the settings: False
the value appears in a JSON dump of the settings: False
accepted: cohere, bge, 1, 100 | refused: jina, Cohere, 0, 101
an empty or blank key becomes: None
ruff and mypy passed | full suite: 863 passed
```
**Nothing reads these settings yet**, and the key has not been tried against Cohere.

### Task 2, step 3. The re-ranker stage, and what happens when it fails (fakes only, nothing sent)
I typed `src/ai_service/services/rerank.py`:
- `Reranker`: what a re-ranker must do (`rank(question, texts, top_n)` gives positions and scores, best first). Cohere will be one.
- `rerank(...)` returns the best `limit` candidates and `reranked`. With no re-ranker, or after **any failure** (an error, too slow, an answer that does not fit the candidates), it returns the first `limit` in the search's order, with `reranked=False`, so a test can tell the two apart.
- The log line has only the **kind** of error, because an error's text could hold the question, a document or a key.
- A cancelled request is not caught: when the client leaves, the work stops.

Tried from a temporary file before I typed it. **One fix, not made by me:** the missing newline at the end of the file.

**Tests** (new file `tests/test_rerank.py`, 13 tests). To see that they catch mistakes, the file was broken on purpose four times and restored:
```
failures are not caught     -> 8 failed
the error's text is logged  -> 1 failed
positions not checked       -> 1 failed
a cancel is swallowed       -> 1 failed
your file restored, identical
full suite: 876 passed | mypy src tests: no issues in 130 source files
```
**Nothing calls it yet.** There is no Cohere connection, and no time limit setting yet.

### Task 2, step 4. Cohere's documentation, read before writing the client (2026-11-30; nothing of mine sent)
**The API** ([reference](https://docs.cohere.com/reference/rerank)): `POST https://api.cohere.com/v2/rerank`, header `Authorization: Bearer <key>`, body `model`, `query`, `documents` (a list of texts), optional `top_n`; `max_tokens_per_doc` defaults to 4,096. The answer has `results`, each with `index` (the position in the texts sent) and `relevance_score` (0 to 1), most relevant first. 429 means too many requests.

**Models** ([overview](https://docs.cohere.com/docs/rerank), [models](https://docs.cohere.com/docs/models)): `rerank-v5.0-pro` and `rerank-v5.0-fast` are the current generation, multilingual, 32k context, and Hindi is named in their language list. `v4.0` is marked previous generation. I will start with **`rerank-v5.0-fast`** (described as the lower-latency one, and the task has a latency budget). I have not compared the two. The name is from the pages; only a real request shows that my key can use it.

**What happens to the text I send with a trial key** (this was unchecked before):
- [Privacy policy](https://cohere.com/privacy) (updated 1 May 2026): for trial users (no payment method on file) Cohere collects the content they submit and **may use inputs and outputs for research and development**, saying it takes steps to de-identify them first. It asks trial users **not to submit personal information**.
- [Enterprise data commitments](https://cohere.com/enterprise-data-commitments) (updated 5 December 2025): trial-key data falls under the Terms of Use and the Privacy Policy. It describes a dashboard setting to opt out of training (Settings, Data Controls) and deletion after 30 days with exceptions, but **does not say clearly that either applies to a trial account**.
- [Terms of use](https://cohere.com/terms-of-use) (updated 2022) give Cohere broad rights to use submitted data.

**So:** with a trial key I send only text I am willing to share this way. My corpus is public documentation, papers and a textbook. My search questions would be sent too, so no personal or private data in them. These pages were read with a page-reading tool; long pages were partly summarised, so the exact wording on the page is what counts.

### Task 2, step 5. The Cohere client (fake network only, nothing sent)
I typed `src/ai_service/services/cohere_rerank.py` (`CohereReranker`: one request, no retry; on a refusal it logs only the HTTP number) and three settings: `COHERE_RERANK_MODEL` = `rerank-v5.0-fast`, `COHERE_RERANK_URL`, `RERANK_TIMEOUT_SECONDS` = 3.0 (a starting value for how long the search waits; it is **not** the latency budget, and neither is measured). **One fix, not made by me:** the missing newline at the end of the client file.

**Tests** (new file `tests/test_cohere_rerank.py`, 13 tests; the fake refuses any other address): the request as documented, refusals 401/429/500/503 (one try, only the number logged, no key or text in the log), answers that cannot be used, a network error, reordering through `rerank()`, the settings.
```
the answer body is logged on a refusal  -> 4 failed
top_n is not sent                       -> 2 failed
your file restored, identical
full suite: 889 passed | mypy src tests: no issues in 132 source files
```
**Not shown:** that Cohere accepts this request, my key or the model name. That needs a real request. **Search does not use the re-ranker yet.**

### Task 2, step 6. One real request to Cohere, made-up text (after my approval)
A temporary script used my client and settings: the question "Which fruit is yellow?" and three made-up sentences (a car, a banana, the sky), `top_n` 2. **One request, no retry.** None of my documents or questions was sent.
```
model asked for: rerank-v5.0-fast
requests sent: 1 to https://api.cohere.com/v2/rerank
HTTP 200 in 659 ms (one request, new connection)
usage Cohere reported: {'input_tokens': 41}
warnings: none
x-trial-endpoint-call-limit: 10
x-trial-endpoint-call-remaining: 9
x-endpoint-monthly-call-limit: 1000
1. score 0.7854  sent as number 1: A ripe banana is a yellow fruit.
2. score 0.0023  sent as number 2: The sky looks blue on a clear day.
```
- **The key, the model name and the request format work**, and my client reads the answer. The banana sentence is first.
- The headers show a limit of 10 (10 a minute by the docs) with 9 left, and a monthly limit of 1,000. The header's name says "endpoint", so the 1,000 may be for this endpoint alone, but I have not confirmed that. No header said how many monthly calls are left.
- Cohere reported `input_tokens: 41` (positions count from 0).
- **659 ms is not a latency result:** one request, a new connection, three very short texts. My plan's example budget is +300 ms at p95; with 50 real chunks and many requests it has to be measured (task 5), and this one number is already above 300.

### Task 2, step 7. One function that finds the chunks (fakes only, nothing sent)
I typed `src/ai_service/services/retrieval.py`: `find_chunks(...)`, for `/search` and `/ask`.
- Candidates by vector search or hybrid search. With a re-ranker, `RERANK_CANDIDATES` of them (or `limit` if more); without one, only `limit`.
- It **commits the session after the searches**, so no database connection is held while the re-ranker is waited for.
- Then `rerank()`. If it fails, the first `limit` candidates in the search's order.
- A `threshold` is passed to the vector search only. With a re-ranker, it filters the candidates before they are re-ranked, and the returned scores are then the re-ranker's.

**One fix, not made by me:** the missing newline at the end of the file.

**Tests** (new file `tests/test_retrieval.py`, 9 tests). Broken on purpose twice and restored:
```
commit after the re-ranker  -> 2 failed
no extra candidates         -> 2 failed
your file restored, identical
full suite: 898 passed | mypy src tests: no issues in 134 source files
```
**Nothing calls `find_chunks` yet:** `/search` and `/ask` are unchanged.

### Task 2, step 8. `/search` and `/ask` use the re-ranker setting
I asked for this step to be written for me. The same changes were first tried on a temporary copy (all 898 tests passed there).

**Changes:** `api/deps.py` (`get_reranker`: `none` → no re-ranker; `cohere` with a key → `CohereReranker`; `bge`, or `cohere` without a key → error), `core/exceptions.py` (503 `RERANKER_NOT_CONFIGURED`), `api/v1/search.py` and `api/v1/ask.py` (both use `find_chunks`).

**A risk in the tests, fixed in `tests/conftest.py`:** with `RERANKER=cohere` in my `.env`, tests could have used the real service with my real key. The tests now always set `SEARCH_MODE=vector` and `RERANKER=none`; a test chooses something else itself. Checked: with both set to `hybrid` / `cohere` outside the tests, they still saw `vector` / `none`, and all 898 passed.

**Tests** (new file `tests/test_rerank_routes.py`, 12 tests; a fake network for the embeddings and Cohere that fails on any other address): nothing re-ranked by default; all candidates sent and Cohere's best returned; `/ask` sources numbered in the new order; a Cohere refusal (429) still gives results and an answer; `bge` and a missing key give 503 before anything is sent or stored; 401 without a login; only the asker's text is sent.
```
a choice that cannot work is silently ignored  -> 4 failed
the chosen re-ranker is never used             -> 9 failed
deps.py restored, identical
full suite: 910 passed | mypy src tests: no issues in 135 source files
```
**The real `/search` route on PostgreSQL** (a temporary script: question vectors saved on Day 10, a **fake** re-ranker that reverses the candidates, any outgoing request set to fail; nothing sent, read only):
```
server RERANKER: none
vector  [200] | 100 results | texts sent to the re-ranker each time [50] | top 5 changed for 20 of 20 | of another tenant: 0 | database connections in use while it ran: [0]
hybrid  [200] | 100 results | texts sent to the re-ranker each time [50] | top 5 changed for 20 of 20 | of another tenant: 0 | database connections in use while it ran: [0]
THE OLD CORPUS IS UNCHANGED
api: running healthy
```
"Changed" only shows that the new order is used; a reversing fake says nothing about quality.

**Not run:** the routes with the real Cohere on my documents. My `.env` has no `RERANKER`, so the running app re-ranks nothing.

**Task 2 so far:** `none` and `cohere` are built. **`bge` is not built**: choosing it gives the 503 error.

## Task 4: five questions with exact codes, IDs or names
"Write 5 queries containing exact codes, IDs or names; confirm hybrid beats pure vector on them."

### Task 4, step 1. The questions and the rule, before any search (read only, nothing sent)
In `scripts/data/day13_exact_queries.json`, with expected answers, source documents and quotes. I approved them.
| ID | Kind | Exact term |
|---|---|---|
| X1 | error code | `class-not-fully-defined` |
| X2 | setting name | `validate_by_name` |
| X3 | class name | `OAuth2PasswordRequestForm` |
| X4 | model name | `granite-encoder-small-multilingual` |
| X5 | equation name | `Henderson-Hasselbalch` |

**The rule, fixed now**
- Both modes get the **same question vector**; 10 results; no re-ranker; 50 hybrid candidates; pgvector.
- An **answer chunk** is a chunk of the source document that holds one of the question's quotes. A chunk that is only from the right document does not count.
- Per question, I take the position of the first answer chunk. **Hybrid is better** when its position is smaller, worse when larger; "not in the first 10" is the worst.
- **"Hybrid beats vector"** only if it is better on more questions than it is worse on, **and** it does not have fewer questions with an answer chunk in the first 5.

**Check** (a temporary script, no search run):
```
X1  term in question: True | in the source: True | chunks of the source: 52 | answer chunks per quote: [[1]]
X2  term in question: True | in the source: True | chunks of the source: 21 | answer chunks per quote: [[13]]
X3  term in question: True | in the source: True | chunks of the source: 17 | answer chunks per quote: [[4]]
X4  term in question: True | in the source: True | chunks of the source: 61 | answer chunks per quote: [[6], [4]]
X5  term in question: True | in the source: True | chunks of the source: 85 | answer chunks per quote: [[47, 48]]
```
**Limits**
- Five questions, one run: one question changes the result a lot.
- The questions were proposed to me by someone who knows how both searches work, and I approved them without seeing any result. Their words are close to the source text.
- I already know from step 6a of task 1 that a chunk found by only one search ranks below every chunk found by both.
- Another chunk could also answer a question without holding the quote; it would not be counted, in either mode.
- None of the five terms was used when the keyword matching was chosen (step 2 of task 1).

**Next:** embed the five questions (Jina, after my approval) and run both modes.

### Task 4, step 2. Vector against hybrid (real Jina for the 5 questions, after my approval)
New: `scripts/day13_hybrid_eval.py`. It searches through `find_chunks` (the function of `/search`) with no re-ranker, on `Day 11 Corpus`, read only. A run without `--send` first listed the 5 questions it would send. Then:
```
uv run python scripts/day13_hybrid_eval.py --send
sent: 5 requests

first answer chunk in the first 10 results
id   vector  hybrid  hybrid is | vector list  keyword list      (the two lists of 50 that hybrid combines)
X1   1       1       same      | 1            1
X2   1       1       same      | 1            1
X3   2       1       better    | 2            1
X4   3       2       better    | 3            2
X5   2       2       same      | 2            1

an answer chunk in the first 5: vector 5 of 5, hybrid 5 of 5
hybrid is better on 2, worse on 0, the same on 3
by the rule written before the run, hybrid beats vector: YES
```
A second run sent nothing and wrote an identical results file. `THE OLD CORPUS IS UNCHANGED`. Files: `scripts/results/day13_hybrid_eval.json` (the top 10 of both modes) and `day13_exact_query_vectors.json` (the question vectors).

**What this shows, honestly**
- **By my rule, yes.** But the gain is small: **one position on 2 of 5 questions** (2nd to 1st, 3rd to 2nd). On the other 3 nothing changed.
- **Vector search was already good:** an answer chunk in the first 5 for all 5, in the first 3 in every case. These questions left little room to improve, so they do **not** show the case the task has in mind, where vector search misses an exact name.
- The keyword search alone put an answer chunk first or second for all 5.
- X5: the keyword list had an answer chunk first, but hybrid kept it second: another chunk (#50 of that chapter) stayed above it, the same first result as in vector search. Combining positions does not simply take the keyword search's first.
- The weakness found in task 1 (an answer found by only one search ranks below every chunk found by both) did **not** come up: every answer chunk was in both lists.

**Limits:** 5 questions, one run; their wording is close to the source; the answer chunk is judged by the quotes only; answers were not generated. This does not say how hybrid does on other questions (the 20 labelled queries were not compared this way).

**Task 4: done.**

## Task 3: query rewriting and multi-query, behind flags
"Add query rewriting and multi-query behind flags."

### Task 3, step 1. What exists, and the design (nothing built, nothing sent)
**What I already have:** `standalone_question` (Day 12) turns a **follow-up** into a question that makes sense alone. It runs only in `/ask`, only when there is history.

**New**
| | What it does | Model calls | Flag (default) |
|---|---|---|---|
| query rewriting | cleans up any question for the search: typos, abbreviations, filler words | 1 | `QUERY_REWRITE` (off) |
| multi-query | writes other wordings, searches each of them too, merges the result lists with RRF | 1, plus an embedding for each wording | `MULTI_QUERY` (off) |

**The design**
- The new wordings are used **only to search**. The answer, and the re-ranker, get the user's question (after the follow-up rewrite, if there was one).
- **No two rewrites of the same text:** when the follow-up rewrite has run, query rewriting is skipped.
- **Exact names must survive:** if a rewrite loses a code or name of the question, the question is searched as it is. Multi-query always searches the question itself too, so its results are never only from new wordings.
- **If a call fails or is too slow,** the search goes on with the question as it is, and the failure is logged.
- Both `/search` and `/ask`. So with a flag on, `/search` also calls the chat model.
- Prompts are versioned files, and each call goes through the `LLMClient`, so its tokens and cost are logged.
- HyDE, decomposition and metadata filters are in the plan to learn, not in this task.

**Steps:** 1 settings; 2 query rewriting; 3 the other wordings; 4 searching several wordings and merging; 5 `/search` and `/ask`; 6 measure with the flags off and on (real calls, only after my approval).

### Task 3, step 2. The settings (nothing sent)
I added four settings to `core/config.py`: `QUERY_REWRITE` and `MULTI_QUERY` (both off), `MULTI_QUERY_VARIANTS` = 3 (1 to 5), `QUERY_TRANSFORM_TIMEOUT_SECONDS` = 5.0 (a starting value, not a measured target). **One fix, not made by me:** the blank line before the block.

Checked: the defaults are used with my `.env`; `maybe`, 0 and 6 variants, and a zero wait are refused.

`tests/conftest.py` now also sets both flags to false, so a flag in my `.env` cannot make tests call the real model. With both set to `true` outside the tests, the tests saw `false`, and: `910 passed in 70.08s (0:01:10)`.
**Nothing reads these settings yet.**

### Task 3, step 3. Query rewriting (fake model only, nothing sent)
I asked for these two files to be written for me: the prompt `prompts/query_rewrite/v1.md` and `services/query_transform.py`. Both are the versions first tried on a temporary copy.
- `rewrite_query(question, ...)`: one model call with the question inside `<question>` tags (a tag typed in the question is escaped), logged as feature `query_rewrite`.
- The **question itself** is returned when the call fails or takes longer than the time limit, or the answer is empty, too long, more than one line, cut off, refused, or **has lost a name or code** of the question.
- "Name or code" is a rule of thumb: a word with a digit, `_`, `.` or `-` inside, or a capital after the first letter.
- The log never has the question or the rewrite.

**A limit of the rule, seen in the trial:** in `hw 2 use bg tasks`, the `2` means "to", but it counts as a code. A rewrite that removes it is refused, and the question is searched as it is. That is the safe side, and it will refuse some good rewrites. The rule also protects only what is written like a name: `fastapi` in small letters is not protected, and Hindi words are not looked at.

**Tests** (new file `tests/test_query_rewrite.py`, 28 tests):
```
lost names are not checked  -> 5 failed
no time limit               -> 1 failed
file restored, identical
full suite: 938 passed | mypy src tests: no issues in 137 source files
```
**Not shown:** how the real model rewrites with this prompt. **Nothing calls `rewrite_query` yet.**

### Task 3, step 4. The other wordings for multi-query (fake model only, nothing sent)
I asked for these changes to be written for me: the prompt `prompts/multi_query/v1.md` and `services/query_transform.py`, as first tried on a temporary copy.
- The model call of query rewriting moved into a shared helper, `_ask_model` (one call, a time limit, nothing from a failed, cut or refused call). My 28 rewrite tests still pass.
- `query_variants(question, count=...)` returns up to `count` other wordings, one for each line of the reply. List numbers and bullets are removed. A line is left out when it repeats the question or another line, is too long, or has **lost a name or code**. When the call is no good, it returns an empty list, so only the question is searched.

**Tests** (new file `tests/test_query_variants.py`, 20 tests):
```
lines that lost a name are kept  -> 5 failed
repeats are kept                 -> 1 failed
no limit on the number           -> 2 failed
file restored, identical
full suite: 958 passed | mypy src tests: no issues in 138 source files
```
**Not shown:** what wordings the real model writes, and whether they keep the meaning: the code checks names, repeats and length, **not meaning**. **Nothing searches with them yet.**

### Task 3, step 5. Searching several wordings (fakes only, nothing sent)
I typed the new `services/retrieval.py`:
- `find_chunks(..., other_wordings=[Wording(text, vector), ...])` searches the question and then each other wording, one after the other, all for the same tenant with the same settings. In hybrid mode each wording gives its own text to the keyword search.
- With more than one list, `merge_wordings` merges them with my RRF: each chunk once. With one wording, the results and scores are exactly the search's.
- `rerank_question` is what the re-ranker is asked about, so that it can get the user's question when a rewrite was searched.
- A failing **database** search is not caught: the request fails as before. Leaving out a wording whose embedding fails comes with the routes.

**One fix, not made by me:** the missing newline at the end of the file.

**Things to know:** with several wordings the score only gives the order, also in vector mode. A chunk that many wordings find can rank above one that only the question itself finds. With 3 other wordings, there are 4 searches instead of 1, one after the other; the time is not measured yet.

**Tests** (new file `tests/test_retrieval_wordings.py`, 7 tests; my 9 retrieval tests still pass). One of the new tests was first written badly (it did not check the scores that its name speaks of) and was rewritten before the final run.
```
extra wordings are not searched              -> 5 failed
the re-ranker gets the searched wording      -> 1 failed
your file restored, identical
full suite: 965 passed | mypy src tests: no issues in 139 source files
```
**Nothing passes other wordings yet:** `/search` and `/ask` behave as before.

## Where I stopped (30 November)
| Task | State |
|---|---|
| 1. hybrid search | done, committed |
| 2. re-ranker | `none` and `cohere` done, committed; **`bge` not built** |
| 3. query rewriting and multi-query | settings, rewriting, other wordings and searching several wordings built; **not connected to `/search` and `/ask`** |
| 4. five exact-name questions | done, committed |
| 5. time each stage | not started |
| 6. log which search found the top result | not started |

**Next: connect task 3.** The files are `services/search_plan.py` (new), `api/v1/search.py` and `api/v1/ask.py`. It was tried on a temporary copy of the app, with **nothing changed in the app yet**: lint and format clean, `965 passed` with both flags off; and with fake services and the flags on:
```
both off                     searches the question only, no model call
rewrite                      searches the rewritten question
rewrite, follow-up           no second rewrite
multi query                  the question and the other wordings
both on                      the rewrite, the question itself and the other wordings
rewrite cannot be embedded   searches the question
one wording cannot           that wording is left out
the question cannot          the request fails, as before
```
After that: tests for the routes with both flags on, then measuring with the flags off and on (real calls, only after my approval).
**Also open:** `.dockerignore` does not list `.eval-cache/`, so the api image contains it.

### Task 3, step 6. `/search` and `/ask` use the two flags (fakes only, nothing sent)
I asked for this step to be written for me, from the draft tried on 30 November. It was tried again on a temporary copy before it was applied.

**Changes:** new `services/search_plan.py` (`plan_search`: what to search), `api/v1/search.py` and `api/v1/ask.py`.
- Flags off: only the question is searched, and `/search` asks for no chat model.
- `QUERY_REWRITE`: the rewrite is searched. A follow-up that `/ask` already rewrote is not rewritten again. The answer and the re-ranker get the user's question (after the follow-up rewrite).
- `MULTI_QUERY`: the other wordings are searched too. With both flags, the user's question is also one of the searches.
- A failing helper call, or an extra wording that cannot be embedded, is left out. If the question itself cannot be embedded, the request fails as before, before a multi-query call is made.
- In `/ask`, `search_query` in the `start` event is now the main text that was searched. `/search` now commits before it waits for other services.

**Tests** (new file `tests/test_query_routes.py`, 19 tests; fake chat model, fake network for the embeddings and Cohere that fails on any other address, fake keyword search, SQLite). Broken on purpose three times and restored:
```
a follow-up is rewritten twice               -> 1 failed
the re-ranker gets the rewritten query       -> 1 failed
/search drops the other wordings             -> 3 failed
both routes restored, identical
full suite: 984 passed | mypy src tests: no issues in 141 source files
```
**Not checked:** Docker Desktop was not running, so the running API, PostgreSQL and the old-corpus check were not tried for this step. The real chat model has not been used with the two prompts, and the flags have not been measured.

**Task 3 is built. Next:** measure with the flags off and on (real calls, only after my approval). Then tasks 6 and 5, and `bge`.
