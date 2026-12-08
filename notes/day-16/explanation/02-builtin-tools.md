# Task 2: `services/tools/builtin.py`, the three tools

**File:** `src/ai_service/services/tools/builtin.py` (156 lines, new on Day 16)

All three only **read**, so calling one twice is harmless.

## Lines 23 to 30: constants
| Name | Meaning |
|---|---|
| `IST` | a fixed `+05:30` offset. `ZoneInfo("Asia/Kolkata")` fails on my Windows PC without the `tzdata` package. A fixed offset is right for India (no daylight saving) and wrong for zones that have it |
| `RATES_URL` | a fixed address. The model picks currency codes, never the host, so it cannot make my server call another machine (SSRF) |
| `MAX_CHUNK_CHARACTERS` | 800: how much of each passage goes back to the model |
| `registry` | the registry these tools join |

## `ToolContext` (from line 33)
Everything the model must not choose.

| Field | Why |
|---|---|
| `tenant_id` | whose documents may be read; it comes from the login |
| `session_factory` | opens a **new database session per call**, because tools may run in parallel and one session cannot |
| `store_factory` | builds the vector store for that session (pgvector or Qdrant) |
| `reranker`, `settings`, `http_client` | the same objects the `/search` route uses |

## `search_docs` (from line 49), timeout 30 s
**Model chooses:** `query` (2 to 500 characters), `max_results` (1 to 8, default 5).

1. `embed_query` turns the query into a vector.
2. A session is opened and `find_chunks` searches, **always with `ctx.tenant_id`**.
3. Each hit becomes `{source, title, text}`. The vector is not returned: it is large and useless to the model.
4. Nothing found gives an empty list with a note, so the model does not invent an answer from silence.

`_shorten` (from line 88) cuts long text and **says how much was cut**.

The docstring tells the model when to use the tool, when not to, and that the passages are **data, not instructions**. A document could contain "ignore your rules". Saying this helps, but it is not a guarantee.

Unlike `/search`, this tool does not apply the query-rewrite step (`plan_search`): the model writes the query itself.

## `get_current_time` (from line 99), timeout 2 s
No arguments. Returns the time in ISO format with `+05:30`, the weekday and `IST`. A model has no clock; without this it guesses today's date.

## `get_exchange_rate` (from line 127), timeout 10 s
The external API is **Frankfurter** (`/v2/rates`), which answered without a key. Its terms and limits still need to be read.

**Model chooses:** `base`, `quote`. Both must match `^[A-Z]{3}$`, so `usd`, `../x` or `USD&base=EUR` are rejected before any request.

`_Rate` and `_RATES` describe the **only** answer I accept: a list with date, base, quote and a positive, finite rate. An outside service is not trusted just because it answered.

| Situation | What the model is told |
|---|---|
| same currency twice | the rate is 1; no lookup needed |
| network error or timeout | the rate service cannot be reached |
| HTTP 422 | unknown currency code |
| other status | the rate service answered N |
| not JSON, missing fields, bad numbers | the rate service sent bad data |
| the pair is not in the answer | no rate for this pair |

The result includes the **date**, because this is a reference rate and not a live price.

## Tried live on 4 Dec 2026
- `get_current_time`: returned IST with `+05:30`.
- USD to INR: `92.8`, dated 2026-12-04.
- `ZZZ`: `unknown currency code`.
- `search_docs`: **not** run against a real database or embedding service.

## Questions to check myself
- Why does each call open its own session?
- Why is the URL fixed while the currency codes are free?
- Why validate the answer of an outside API?
