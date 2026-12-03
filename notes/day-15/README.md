# Day 15: observability (Langfuse)

The plan's tasks:
1. Langfuse in Docker Compose; instrument every stage of `/ask`, `/chat` and `/extract`.
2. Log every retrieval (query, rewritten query, chunk ids, scores) so a bad answer can be debugged afterwards.
3. Dashboard: cost per query, p95 latency per stage, error rate, refusal rate.
4. Debug drill: pick a bad answer by trace id and find the root cause using only traces.
5. Turn 5 real failure traces into new golden items.

The learning notes are in the learning repository, `day-15/`. This file is the log of what I did, with real outputs. Branch: `day-15`, from `day-14` at `b43f65f`.

## Step 1: Langfuse is running, the keys work, the SDK is installed

**Server (already running from before):** 6 containers up for about 30 minutes (web, worker, postgres, clickhouse, minio, redis). All ports are on `127.0.0.1`.
```
GET http://localhost:3001/api/public/health  ->  {"status":"OK","version":"4.91.0"}
```

**Keys:** I put them in `.env` (git-ignored; I did not print them). I checked that all three variables exist and have the right prefixes (`sk-lf-`, `pk-lf-`, `http://...`) and that a key pair authenticates against the server: the project is named `AI Service`.

**SDK:** `uv add langfuse` (approved by me first). It added `langfuse 5.2.0` and 11 other packages (`opentelemetry-sdk` 1.45.2, `opentelemetry-exporter-otlp-proto-http` 1.45.2, `opentelemetry-semantic-conventions`, `wrapt`, `backoff`, `googleapis-common-protos`, ...). `pyproject.toml` got one line (`"langfuse>=5.2.0"`); `uv.lock` grew by 196 lines. SDK v5 needs a server of 4.59.0 or newer; mine is 4.91.0.

**A first trace, to see that the whole path works** (a throw-away script, not in the project):
```
auth_check: True
trace: day15-connection-test with one child span "child"
```
The spans arrived in Langfuse, but **the old trace endpoint is gone in server v4**: `GET /api/public/traces` gives 404 and `GET /api/public/observations` gives 404. What works is `GET /api/public/v2/observations` (it returned `day15-connection-test` and `child`, both with the same `traceId`). So for the debug drill and for reading traces from code, I use the v2 observations endpoint, not the trace endpoint.

**Not done yet:** no code in `src/` is changed. Next: a small tracing module with fail-open behaviour (if Langfuse is down or the keys are missing, the request must still work), then the stages of `/ask`.

## Step 2: the tracing module, drafted and tried on a copy (not in `src` yet)

I wrote the code and tried it on a **copy** of the app in a scratch folder, so my `src` did not change. The code is for me to paste; the verified drafts are in `.eval-cache/day15/` (`tracing.py`, `test_tracing.py`; not in git).

**What it adds**
- `core/config.py`: six settings: `LANGFUSE_ENABLED` (true), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` (secret, never shown), `LANGFUSE_BASE_URL` (`http://localhost:3001`), `LANGFUSE_SAMPLE_RATE` (1.0, between 0 and 1) and `LANGFUSE_TIMEOUT_SECONDS` (5). A blank key means "not set". The SDK reads `os.environ`, not my settings class, so the module passes the values itself.
- `core/tracing.py`: `Tracer.span(name, as_type=..., input=..., metadata=...)`, a context manager that gives the stage a `Span` with `update(...)`. `get_tracer()` is cached; `flush()` is for the app's shutdown.
- `tests/conftest.py`: `LANGFUSE_ENABLED=false`, because my `.env` now holds real keys and tests would otherwise send traces to my Langfuse.

**Fail open** (the rule: tracing may never break or slow a request)
- Off when the switch is false or a key is missing: the same code runs, nothing is sent.
- Every call into the SDK is in a `try`; the first failure of each kind is logged once with its traceback, the rest are silent.
- An exception in a stage is **not swallowed**; the span gets level `ERROR` and **the exception's type name only** (`KeyError`), never its message, because a message can hold user text.

**What I ran on the copy (real output)**
```
LANGFUSE_ENABLED=false: enabled=False
no keys: enabled=False
exception passed through: boom
sdk broken: block ran 3 times; warnings logged for: ['start of a span']
unreachable server: enabled=True, 20 spans in 4 ms
flush with unreachable server took 1.0 s
seen in Langfuse: [('failing-stage', 'ERROR', 'KeyError'), ('retrieval', 'DEFAULT', ''), ('day15-tracing-module-test', 'DEFAULT', ''), ...]
```
- 11 new tests in `tests/test_tracing.py` pass (a fake client; nothing is sent). `ruff` and `mypy --strict` are clean on the new files.
- The whole suite on the copy: 1179 passed, 2 failed. Both need files that are not in the copy (`evals/golden.jsonl` and the keyword-search migration), so they are a limit of the copy, not of the code. The real run happens after I paste.
- The trace is exported by a background thread: with Langfuse down, 20 spans cost 4 ms in the request. Only `flush()` waits (1 s, my timeout setting), and only at shutdown.

**Not done:** nothing calls the tracer yet. Next: close the tracer at app shutdown, then the stages of `/ask`.

## Step 3: I pasted the settings and the module; checked

- `core/tracing.py` is the same as my draft (only the last line has no newline, as in the other files of `core/`).
- `core/config.py` has the six settings and the two names in the blank-key validator. The comment above them lost its last two lines, so it stops after "or a key is missing;". Harmless; I may fix it.
- `tests/conftest.py` has `LANGFUSE_ENABLED=false`.
- **`tests/test_tracing.py` is not pasted yet**, so the new code has no test running.
- `ruff check src tests`: one error, the old one in `core/middlewares.py` (line 64, 101 characters, from an earlier day). `mypy` (strict): no issues in 152 files. `pytest`: **1170 passed** (the 1169 of before plus the hybrid-default test). The new tracing tests are not in that number.

## Step 4: tests in place, comment fixed

I copied the checked test file to `tests/test_tracing.py` (11 tests) and restored the two lost comment lines in `config.py`. `pytest`: **1181 passed** (1170 plus the 11). `mypy` strict: no issues in 153 files. `ruff check`: only the old `core/middlewares.py` line. Nothing calls the tracer yet.

## Step 5: the first trace of `/ask` (drafted and tried on a copy; not in `src` yet)

**What a trace of one `/ask` looks like now** (real run against my Langfuse, one request, request id `872f89d4-...`):
```
POST /api/v1/ask        chain      parent: none      user: 6d0c655c-...
  embedding             embedding  parent: POST ...  user: 6d0c655c-...
  retrieval             retriever  parent: POST ...  user: 6d0c655c-...
    rerank              span       parent: retrieval user: 6d0c655c-...
```
- **Root span** in the existing request middleware, only for `POST` on `ask`, `chat` and `extract`; it has the request id, the status code and the duration. Health checks, login and documents are not traced.
- **The user on every span.** A dependency `trace_user` (with `yield`, on the three routers) puts the user id, the tenant id (as metadata), the conversation id (if the body names one) and a tag on every span of the request. A dependency with `yield` ends when the response is finished, so a streamed answer will be inside it.
- **`@traced` decorator** (one span around an async function, described by two small functions) on `embed_query` (type `embedding`, with the model name), `find_chunks` (type `retriever`) and `rerank`. Ids, positions and scores only: **no chunk text** goes into a trace. The question text does (it is the thing I debug with).
- **Retrieval facts on the span:** the same fields as the log line "retrieval top result" (which search found the top chunk, `rank_before_rerank`, ...), and the whole list of chunk ids with scores as the span's output. `rerank` shows `reranked: false` and the re-ranker's name, so a silent fall back to the search order is visible.
- **Flush at shutdown:** `lifespan` calls `get_tracer().flush` in a thread.

**Two things I found by trying it, and fixed**
1. **FastAPI 0.162 makes OpenTelemetry spans of its own** (`fastapi.endpoint`, and the client's `GET`/`POST`). Langfuse becomes the global tracer provider, so these spans sit between mine, and Langfuse **drops them from the export**, which left my spans with a parent that does not exist: `embedding` and `retrieval` were not under the root. **Fix:** the Langfuse client gets a provider of its own (`tracer_provider=TracerProvider()` in `build_client`). After that, the tree above is correct. (The check that FastAPI spans existed: I printed the current span in the middleware and in the handler: names `POST /api/v1/ask` and then `fastapi.endpoint`.)
2. **My first way of setting the user** (entering `propagate_attributes` and never leaving it) lost the user on the child spans as soon as the object was garbage collected. The user was only on the root. **Fix:** a real context manager `Tracer.attributes(...)`, used by the `yield` dependency. After that, every span has the user.

**Checks on the copy:** 8 more tracing tests and 2 for `/ask` with a fake client (the tree: root, embedding and retrieval under it, rerank under retrieval; the query and the chunk ids are in the spans; no chunk text; the other routes make no span). When I switched the traced paths off, the `/ask` test failed (`KeyError: 'POST /api/v1/ask'`), so it checks something. `mypy` strict clean; `ruff`: only the old `middlewares.py` comment line. Suite on the copy: 1188 passed, 2 failed (the two that need repo files the copy lacks).

**Not done:** the LLM calls (rewrite, answer) are not spans yet: the generation span needs the model, tokens, cost and the prompt version, and the answer is streamed. That is the next step. `/chat` and `/extract` have the root and the user, but no stage spans yet.

## Step 6: I copied the three verified files

`core/tracing.py` (decorator, `attributes`, `update_current`, private provider), `tests/test_tracing.py` (18 tests, pass) and `tests/test_ask_api.py` (two new tests). `ruff` and `mypy` strict are clean. `test_an_ask_makes_one_trace_with_a_span_for_each_stage` **fails now, as expected**: it needs the nine edits in `main.py`, `middlewares.py`, `deps.py`, the three routers and the three services, which I paste myself.

## Step 7: the nine edits are in; checked

- **Compared with my draft:** every edit does what the draft does. The differences are only in order and in comments: imports are not in the sorted order in 6 files (`ruff` I001, fixable); `main.py` calls the flush before `engine.dispose()` (fine); `core/middlewares.py` keeps the old `__call__` as a block of comments, about 50 lines, with a note on why it was replaced (this gives 3 `E501` errors on the comment lines).
- **`pytest`: 1190 passed**, including `test_an_ask_makes_one_trace_with_a_span_for_each_stage` (it failed before the edits). `mypy` strict: no issues in 153 files.
- **`ruff check`: 12 errors**: 8 are import order (`ruff check --fix` fixes them), 3 are the long comment lines in `middlewares.py`, 1 is the old line of an earlier day (`middlewares.py`, the comment about `status_code`).

## Step 8: import order fixed; the commented-out block stays

`ruff check --select I --fix` fixed the 8 import-order errors (no other change). I kept the commented-out old `__call__` in `core/middlewares.py` because I want it there for reference. So `ruff check` has 4 errors left, all `E501` on comment lines of `middlewares.py` (line 68 is from an earlier day; 187, 188 and 204 are in the kept block). `mypy` strict: clean. `pytest`: 1190 passed.

## Step 9: a span for every call to a model (drafted and tried on a copy; not in `src` yet)

**Where:** `AccountingClient`, the layer closest to the provider, so `/ask`, `/chat`, `/extract`, the rewrite calls and the judge all get it from one place. One `generation` span for **each real provider call**, so a retry or a fallback shows as one more span.

**What a span holds** (real run against my Langfuse, a scripted model, no tokens spent):
```
llm stream    GENERATION  model gemini-3.1-flash-lite  version v3 (the prompt version)
              usage {input 900, output 12, cache_read_input 400}   cost 0.000253   completionStartTime set
              input: the messages   output: "An origin has three parts. [1]"
llm generate  GENERATION  usage {input 50, output 5}   cost 0.00002   output "short rewrite"
llm generate  GENERATION  level ERROR, status_message RateLimitedError, no usage, no output
```
- The cost is **my price table's**, not Langfuse's: (900 x 0.25 + 12 x 1.50 + 400 x 0.025) / 1,000,000 = 0.000253, which is what Langfuse shows.
- **Time to first token:** the first `TextDelta` sets `completion_start_time`; Langfuse shows it.
- **A stream** is a span that I start and end by hand (`Tracer.start`, `OpenSpan.end`), not a `with` block: a `with` would end at the first byte, and a context cannot be held across the yields of a generator that another task reads. The span is ended in the `finally` of `stream`, also when the client leaves (then it is level `WARNING`, with the text so far).
- **Errors:** the kind only (`RateLimitedError`), never the message (a provider message can hold a key or user text).

**A decision to record: prompts and answers are in the traces.** Without them a bad answer cannot be explained (task 4 of the plan). So the messages sent (system prompt, history, **the retrieved chunks**, question) and the answer go into the span, each cut to `LANGFUSE_MAX_TEXT_CHARS` (6000). `LANGFUSE_RECORD_PROMPTS=false` replaces them with their size (`[2 characters, not recorded]`). My Langfuse is on `127.0.0.1`; for a shared or hosted Langfuse, this needs a decision first (masking, or false). This is different from the retrieval span, which has ids and scores only.

**Checks on the copy:** 11 new tests (generation span with prompt, answer, tokens, cost, prompt version; the error kind only and no key text; a retry is one more span; a stream has the whole answer and the first-token time; an abandoned stream still ends its span; prompts off; a broken trace never breaks the call; `start`, `end`, `clip`). `mypy` strict clean; ruff clean apart from the old `middlewares.py` lines. Suite on the copy: 1201 passed, 2 failed (the same two that need repo files the copy lacks).

**Not done:** the tests do not run a whole `/ask` with the model spans (the fake model in those tests is not behind `AccountingClient`); I checked the spans on `AccountingClient` itself and in Langfuse. `/chat` and `/extract` still have no stage spans of their own (the model spans will appear there, as they use the same layer).

## Step 10: I copied the four files; the two edits are next

Copied: `core/tracing.py`, `services/llm_tracing.py`, `tests/test_tracing.py`, `tests/test_llm_accounting.py`. **Until I paste the `config.py` edit, the app cannot build its tracer** (`get_tracer()` reads two settings that do not exist yet: `mypy` says so, and requests to `/ask`, `/chat` and `/extract` would fail). Order: `config.py` first, then `llm_accounting.py`. Six new span tests fail until the `llm_accounting.py` edit is in.

## Step 11: the model spans are in; checked

- `llm_accounting.py` is identical to my tested draft, and `config.py` has the two settings.
- `pytest`: **1203 passed** (all 12 new span tests included, which failed before). `mypy` strict: no issues in 154 files. `ruff check`: 4 errors, all the long comment lines in `core/middlewares.py` (the block I keep for reference).
- A note on how I give code: plain blocks to replace, with no `+` or `-` marks, because the marks broke copying.

## Step 12: 12 real `/ask` requests, and the real traces

**What I sent** (approved by me first): the new code on port 8001 (the Docker API on 8000 is old code and was not touched), the Day 11 Corpus tenant (4,683 chunks, 234 documents, 1 user), a 1-hour login token made with the app's own `create_access_token` (not printed, not saved). 12 questions of the **development** set (held-out untouched): L1, L16, L8 (never found by any setup on Day 14), Q1, Q4, L2, L3, L5, N12, L14, and two unanswerable ones (U2, U3). That is 12 Jina embeddings and 12 answers by `gemini-3.1-flash-lite` (plus the retries below), no Cohere, no rewrite calls. Hybrid search (the new default). The scripts are in `.eval-cache/day15/` (`real_asks.py`, `read_traces.py`); the answers are in `real_asks.json`. The server was stopped afterwards.

**All 12 requests have a trace** in Langfuse (matched by request id), each with the user on the root.

| Q | request | embed | retrieval | model calls | what the trace shows |
|---|---|---|---|---|---|
| L1 | 3.3 s | 856 ms | 689 ms | 1 | answer is the refusal; top chunk `found_by=both` |
| L16 | 7.2 s | 551 | 391 | 2 | first call `OverloadedError` after 2.0 s, retry ok (1764 in / 227 out) |
| L8 | 7.3 s | 642 | 592 | 2 | `OverloadedError` after 3.2 s, retry ok |
| Q1 | **63.2 s** | 608 | 270 | 2 | first call **`LLMTimeoutError` after 60.1 s**, retry ok in 1.4 s |
| Q4 | 2.7 s | 567 | 723 | 1 | ok, 1105 in / 46 out, $0.00035 |
| L2 | 29.9 s | 663 | 358 | 1 | **one call, no error, first token after 28.4 s** |
| L3 | 2.1 s | 532 | 194 | 1 | ok |
| L5 | 24.4 s | 737 | 213 | 2 | `OverloadedError` after 21.7 s, retry ok |
| N12 | **64.6 s** | 853 | 304 | 2 | first call **`LLMTimeoutError` after 60.1 s**, retry ok |
| L14 | 3.0 s | 514 | 308 | 1 | refusal (a chemistry question; known miss) |
| U2 | 1.9 s | 539 | 232 | 1 | refusal, correct |
| U3 | 9.6 s | 697 | 462 | 2 | `OverloadedError` after 6.5 s, retry ok; refusal, correct |

**What I learned from reading them** (this is the debug drill's material):
- **Half of the requests (6 of 12) needed a retry**, and the traces show each failed attempt as its own span with its kind: 4 `OverloadedError` (the provider's 503) and 2 `LLMTimeoutError`. Every retry worked. **The slow requests are not the search**: embedding is 0.5 to 0.9 s and retrieval 0.2 to 0.7 s in every trace. The two requests of about 64 s are a **60 s model timeout** followed by a 1.4 to 2.7 s success; L2's 30 s is one slow first token with no error.
- **A model that hangs for 60 s before a retry is a design question** (a shorter wait for the first token would turn 63 s into about 12 s). It is not decided; it belongs in `decisions.md` with this evidence.
- **Cost per successful call: $0.00024 to $0.00061**; failed attempts carry no usage and no cost. So a request with a retry costs the same as one without; the user pays in time.
- **Refusals look like normal traces** (`L1`, `L14`, `U2`, `U3`: 11 output tokens). To tell a good refusal from a bad one I need the retrieval span: L1 is a bad refusal (the answer exists; Day 14 missed it in every setup), U2 and U3 are good ones.
- **Limits:** 12 requests, one run, a free tier that is noisy; the 12 are my own choice (3 of them are known misses), so no rate here describes my normal traffic. I did not check the traces in the Langfuse web page, only through its API.

## Step 13: the dashboard in Langfuse (built by me in the web page, with guidance)

I chose the Langfuse dashboard over a report script, so that I can open it and explain every number tomorrow. **Words:** a *widget* is one chart; a *dashboard* is a page of widgets. In this version (4.91) the editor has these Views: Observations, Scores Numeric, Scores Categorical, Scores Boolean, Billable Units. There is no "Traces" view, so charts are built from observations (all of our steps: `embedding`, `retrieval`, `rerank`, `llm stream`, `POST /api/v1/ask`).

**Dashboard `AI Service : ask`** (Dashboards, New dashboard, Add Widget), with four widgets (I read them back; the numbers are for my 12 real requests of step 12):
| Widget | Settings | What it shows (checked) |
|---|---|---|
| P 95 Latency | Observations, Latency, P 95, breakdown by Name | `llm stream` 1 m (the 60 s timeouts), `POST /api/v1/ask` 1.06 m, `embedding` 853 ms, `retrieval` 692 ms |
| Cost per query (avg) | Total Cost, Avg; Environment = development, Type = GENERATION, **Status none of ERROR** | **$0.000467**; my estimate was about $0.00047 |
| Model calls: ok vs error | Count by level; Environment, Type = GENERATION | **ERROR 6** (tooltip), the rest ok: 6 of 18 model calls failed |
| Requests: ok vs error | Count by level; Environment, Name = `POST /api/v1/ask` | 12 requests, no error group: the retries hid every failure |

**What I learned while building it**
- **Filters matter more than metrics.** With only `Type = GENERATION` the average was $0.00028 (my scratch tests were in it, and the failed attempts count as 0); with `Environment = development` it was $0.000311 (12 answers and 6 failures: $0.0056 / 18); with `Status none of ERROR` it was $0.000467 ($0.0056 / 12). Each step matched a number I could compute by hand.
- **A filter on "Trace Name" gave "No data"** with `Type = GENERATION`: my code sets the name only on the request step, not on the steps below it. If I want per-request filters on the model calls, I need to pass the trace name down (not done).
- **Cost per query = cost per answer only while each request makes one answer call.** With query rewriting on, it would be per call.
- **Chart traps:** the y-axis of the bar chart starts at 6, so the ERROR bar (value 6) has no height. A line chart of one day is a single dot. Hover for the exact value.
- **Two different error rates:** model calls 6 of 18 (33%), requests 0 of 12. The retry layer hides the first from users but not the waiting.

**Not done:** the refusal rate (Langfuse cannot know that "I don't know based on the provided documents." is a refusal; it needs a tag or score set by the app).

## Step 14: three failing requests, so the "ok vs error" chart has an error group

At my request I made 3 `/ask` calls fail on purpose, so that the request chart shows more than one group. **How:** a second copy of the server on port 8001 started with a wrong model key (`LLM_API_KEY=invalid-key-on-purpose`, set only for that process; my `.env` was not touched), a 30-minute login token for the Day 11 Corpus user (made with `create_access_token`, not printed), and 3 dev questions (Q4, L3, U2). **Sent:** 3 Jina embeddings and 3 model calls that the provider refused. The server was stopped afterwards (`.eval-cache/day15/error_asks.py`).

**Result:** all 3 returned **502** `LLM_UNAVAILABLE`. In Langfuse each request has a root with level **ERROR** and output `{"status_code": 502, ...}`, and its model call is an ERROR span with the kind `BadRequestError` (the provider's answer to a wrong key; it is not retried). The embedding, retrieval and rerank spans of those requests are fine, so the trace shows exactly where it broke. **Expected on the dashboard:** requests 12 ok and 3 error; model calls 12 ok and 9 error (the 6 earlier failures plus these 3).

## Step 15: the refusal score (drafted and tried on a copy; not in `src` yet)

**Idea:** Langfuse cannot know that "I don't know based on the provided documents." is a refusal. When a streamed `/ask` answer ends, the code checks whether the (stripped) answer is **exactly** that sentence and adds a **boolean score `refusal`** to the model call's span (`True` = refusal). Then a widget on the View "Scores Boolean" can count true and false.

**Rules I chose, with the reason:** only `operation = stream` and `feature = ask` (the rewrite of a follow-up question is a `generate` call of the same feature; it is not an answer, and it would add false values to the count); only when the call finished (a failed call has no answer); **exact match** after removing spaces (an answer that only *contains* the sentence, for example "I don't know based on the provided documents. But the sources mention CORS.", is not a refusal: 0.0).

**Code:** `OpenSpan.score(...)` and `OpenSpan.meta` in `core/tracing.py` (fail open), and `_score_refusal` in `services/llm_tracing.py`. **`llm_accounting.py` does not change**, because `start_generation` remembers the feature and the operation on the span. The sentence is imported inside the function, because `ask_service` imports the model layer (an import at the top would be circular).

**Checks on the copy:** 7 new tests (refusal scores yes; spaces around it still yes; an answer scores no; an answer that contains the sentence scores no; `chat` and the rewrite call have no score; a failed answer has no score; a broken score never breaks the call). `mypy` strict clean. Suite on the copy: 1208 passed, 2 failed (the two that need repo files). **In real Langfuse** (three scripted `/ask` answers: refusal, answer, refusal) the Scores page lists `refusal: True`, `False`, `True`, each with its trace and observation ids.

**Limits:**
- A refusal without a model call (the search found nothing) has no score. With hybrid search that almost never happens.
- My 12 earlier requests have **no** `refusal` score (the code did not exist). The widget will show only requests made after the change.
- The three scores of my check are in Langfuse under the environment `testing`; the widget must filter `Environment = development`.

## Step 16: the refusal score is in; checked

`core/tracing.py` and `services/llm_tracing.py` are identical to my tested draft (the last line has no newline, as in the other files). The two test files were copied by Claude. **`pytest`: 1210 passed** (1203 plus 7), `mypy` strict: no issues in 154 files, `ruff check`: only the 4 long comment lines in `core/middlewares.py` that I keep.

**Next:** a few real `/ask` questions so that the `refusal` score has data, then the widget (View: Scores Boolean).

## Step 17: six real questions with the refusal score

Sent (the user asked for this test): the new code on port 8001, a new login token for the Day 11 Corpus user (not printed), 6 dev questions: L1, L14, U2, U3, Q4, L3. That is 6 Jina embeddings and 6 answers plus retries; no Cohere. The server was stopped afterwards (`.eval-cache/day15/real_asks_refusal.py`).

**Answers:** L1, L14, U2, U3 were refusals; Q4 and L3 answered. **Scores in Langfuse (Scores page):** `refusal` **True x 4, False x 2**, each with a trace and an observation id, as expected. The Scores page also lists my 3 scratch scores from step 15 (environment `testing`): True, False, True. The widget must filter `Environment = development`.

**Times (again the free tier):** U3 took 74.7 s and Q4 37.6 s; the others 1.6 to 3.8 s. Same pattern as step 12: the model, not the search.

**Next for me:** the widget on the View "Scores Boolean" (Count, breakdown by the value, filter `Name = refusal` and `Environment = development`; a pie or a horizontal bar). Expected: 4 true, 2 false.

## Step 18: the refusal-rate widget, added to the dashboard

Built in the Langfuse web page and added to `AI Service : ask` (the dashboard now has 5 widgets).

**What did not work, and why it matters.** A first version, View *Scores Boolean*, Metric *Count*, breakdown by *Boolean Value* (or by *Name*), filtered on `Score Name = refusal` and `Environment = development`, showed **2 in total** (one slice), and **5** without the environment filter. The Scores page of Langfuse lists **9** `refusal` scores (6 in `development`: 4 True, 2 False; 3 in `testing`). A plain Count with the score name filter and **no breakdown** gives **9** (the chart's Dec 2 value). So **a breakdown dimension on this view drops scores** (probably through a join with other tables); I did not find the exact cause. Rule from this: after building a chart, compare its count with a source that I trust (here the Scores page).

**What works:** View *Scores Boolean*, Metric **Value**, aggregation **Avg**, filters `Score Name = refusal` and `Environment = development`, no breakdown, chart type **Big Number** (a *Total Value* chart type; the *Time Series* types show a single dot with one day of data). A refusal is stored as 1 and an answer as 0, so the average is the refusal rate: it shows **0.666667** = 4 of 6. The tile name is `Refusal rate (share of /ask answers that are refusals)`.

**Other things I saw on the dashboard afterwards:** the cost tile moved from $0.000467 to **$0.000434**. That is the 6 new answers (4 of them refusals, cheaper than a full answer) joining the 12 earlier ones; the earlier number was right for the earlier data. The dashboard has its own `Env` selector at the top ("3 selected": development, testing and default); the widgets with their own Environment filter are not affected by it.

**Limits:** 6 scored answers is small; the 4 refusals were chosen by me. The widget shows a fraction (0.67), not a percentage.

## Step 19: the debug drill (task 4), prepared

**Rule of the drill:** I get one bad answer **by its trace id** and find the root cause **using only the trace** in Langfuse: no code, no database, no logs. The bad answer: **L1**, "How do I define a path parameter in FastAPI?", which got the refusal although the corpus has the answer. Trace id `b9c141cd9c5a261c670155fdd0450c05` (request `03851174-...`, from the 6 questions of step 17).

**Questions I answer from the trace, in order:** (1) what was asked and answered; (2) what did the model receive, and was the refusal right for that input; (3) which chunks did retrieval return, with which scores, found by which search; (4) time of each stage, any retry or error; (5) the root cause in one sentence, and the stage it belongs to (retrieval, prompt or model); (6) what to change, and how to check that the change worked.

**My answer and the check against the answer key are written below after I do the drill.**

## Step 20: task 5, five real failures turned into golden items (done)

**Why new questions were needed:** every question in my earlier real traces was already in the golden set, so none of them could become a **new** item. I sent **12 new `/ask` questions** (not in the set) through the new code on port 8001: 12 Jina embeddings and 12 model calls, no retries, no Cohere; temporary server, 1-hour login token (not printed). All 12 returned 200 (`.eval-cache/day15/task5_asks.py`, `task5_asks.json`).

**What counts as a failure here:** the page that answers the question **exists in my corpus but was not in the 5 sources** (a recall miss), so the answer is a refusal, wrong, or missing the main point. I checked each against the trace's retrieved chunks and the page.

| New item | From question | What the trace showed | The answer | Strength |
|---|---|---|---|---|
| `F01` | How do I test a FastAPI app without running a server? | no chunk of `tutorial/testing.md` | **refusal** | clear |
| `F02` | How do I group endpoints with tags in the docs UI? | `path-operation-configuration.md` missing; tag metadata pages instead | does not say to pass `tags=[...]` | clear |
| `F03` | FastAPI me cookies kaise read kare? | `cookie-params.md` missing | points to a Pydantic model of cookies, not the basic `Cookie` | clear |
| `F04` | How do I read a request header in FastAPI? | `header-params.md` missing; reference pages instead | "use `Header()`", without how it works (underscores to hyphens) | **weaker**: partly right |
| `F05` | How do I serve static files in FastAPI? | only one late chunk of `static-files.md`; mounting section missing | names `StaticFiles` and the arguments, mixes in `app.frontend()` | **weaker**: partly right |

**The items:** category `lookup`, split **dev** (the held-out 15 are untouched), F03 in Hinglish. Each has an expected answer, key points and source quotes; every quote was checked to be inside a chunk of its document. The golden set now has **65** items (50 dev, 15 held out). `tests/test_eval_report.py` and `test_eval_metrics.py`: 108 passed.

**Limits and what to check:** the expected answers and quotes were **drafted for me and added at my request; I have not reviewed them yet** (my own rule was to write them by hand, so I must read all five). I did not rerun retrieval or the judge on them, so there is no score for these items yet. The same pattern in all five (a general page loses to reference or neighbouring pages) is a lead for the retrieval work, not a proven cause. The earlier Day 14 numbers are for the 60-item set and are unchanged.

**Review (later the same day):** I read the five items (`F01` to `F05`) and approved all of them as they are, with their expected answers, key points and source quotes. They are no longer "drafted, not reviewed". Task 5 is complete.

## Step 21: the debug drill, finished (task 4, done)

**The bad answer:** L1, "How do I define a path parameter in FastAPI?", answered with the refusal. Trace `b9c141cd9c5a261c670155fdd0450c05`.

**What the trace shows**
| Step | Time | Facts |
|---|---|---|
| request | 2.59 s | ends normally; one model call, no retry, nothing at level ERROR |
| `embedding` | 0.68 s | |
| `retrieval` | 0.30 s | hybrid; top chunk `found_by=both`, `vector_rank=2`, `keyword_rank=10`, `rank_before_rerank=1`; scores 0.0304, 0.028, 0.0276, 0.0275, 0.0263; `chunk_index` 17, 1, 2, 8, 6 |
| `rerank` | 0 s | `reranked: false`, `reranker: none` (nothing is turned on) |
| `llm stream` | 1.47 s | the 5 sources: Path Parameters, Background Tasks, Request Files, Request Body, Body - Multiple Parameters; answer: the refusal |

**Root cause (one sentence):** retrieval found the **right document but the wrong piece of it**: the only chunk of the Path Parameters page that came back is chunk 17, "OpenAPI support" (a detail about paths inside paths), not the opening of the page that explains the syntax, so the model had no source for the question and **correctly** refused.

**Stage:** retrieval (not the model, not speed, not an error).

**One check outside the trace, to confirm it:** both source quotes of L1 are in **chunk 0** of `tutorial/path-params.md` (the page has 20 chunks). Chunk 0 is short (387 characters) and is not among the 5. From the trace alone I could only say that a late detail chunk came back and nothing explained the syntax; that the answering chunk exists is something the trace cannot show.

**Fix to try (not done, not proven)**
1. Give each chunk its page title and section path in the text that is embedded and searched, so that a short opening chunk such as chunk 0 matches "path parameter" questions.
2. Or, when a chunk of a page is retrieved, add the page's opening chunk as an extra source.

**How I would test it:** the retrieval run on the development questions, the same questions before and after, recall@5 and the list of better and worse questions; L1 and `F01` to `F05` (the same pattern: the main page loses to neighbours or reference pages) are the ones to watch. A change is kept only if the whole set does not get worse. The held-out 15 are not used. Day 14 found that neither hybrid search nor the re-ranker finds L1.

**What the drill showed about the traces**
- The `retrieval` span has ids and scores only; to see **which documents** came back I had to open the model's input. If a request failed before the model call, there would be no titles at all. **Improvement:** add each chunk's title and `chunk_index` to the retrieval span (a title, not the chunk text).
- `chunk_index` was the clue: 17 in a page about the basics.

**Who did what:** I did rounds 1 and 2 from the trace (question and answer, the five titles, scores, times, and that the refusal was fair). The root-cause sentence, the check of chunk 0, and the fix were **drafted for me** to finish the task; I did not write my own root-cause sentence first.

## Step 22: close-out

- `decisions.md`: entries **73 to 80** (Day 15).
- `READING-ORDER.md`: rewritten for the `day-15` branch.
- Learning repository: the debugging runbook has a new **section 8** (what the trace holds now, the order that worked, the first drill filled in, corrections); the Day 15 index and the reading order no longer say that the build has not started.
- Checks on the final state: `pytest` **1210 passed** (the golden set with 65 items included), `mypy` strict clean in 154 files, `ruff check` 4 errors (the long comment lines in `core/middlewares.py`).
- **Left open:** the drill's root-cause sentence in my own words; a shorter wait before retrying a hung model call; titles on the retrieval span; the fix for the opening-chunk miss; live traces for `/chat` and `/extract`; from Day 14, how the 30 labels were made.
