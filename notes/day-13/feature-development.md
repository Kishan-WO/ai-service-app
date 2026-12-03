# Day 13: what I built

This file is about the **features**: what each one does, how to switch it, and where its code is. What testing showed is in [testing-results.md](testing-results.md). The step-by-step log is in [README.md](README.md).

**The goal:** make search find better text than "by meaning only", with every new stage switchable.

## At a glance
| Feature | What it adds | Setting | Default |
|---|---|---|---|
| Hybrid search | search by words beside search by meaning | `SEARCH_MODE`, or `mode` in a request | `vector` |
| Re-ranker | reads the found chunks again and re-orders them | `RERANKER` = `none`, `cohere`, `bge` | `none` |
| Query rewriting | cleans up the question before searching | `QUERY_REWRITE` | off |
| Multi-query | also searches other wordings of the question | `MULTI_QUERY` | off |
| "Found by" log | says which search found the top chunk | always on | on |
| Timing script | times the search stages | run by hand | not part of the app |

## How one search works now
```
question
  -> (optional) rewrite it                      QUERY_REWRITE
  -> turn it into a vector
  -> (optional) make other wordings             MULTI_QUERY
  -> for each wording:
        vector search                           always
        + keyword search, merged with RRF       only in hybrid
  -> merge the lists of all wordings (RRF)       only with more than one wording
  -> (optional) re-rank the candidates          RERANKER
  -> write one log line: which search found the top chunk
  -> results (/search), or numbered sources for the answer (/ask)
```
Every search is limited to the signed-in user's organisation.

## 1. Hybrid search (task 1)
**Why:** search by meaning can miss exact things such as error codes or setting names.

| Part | What it does | Code (`src/ai_service/`) |
|---|---|---|
| Full-text index | lets PostgreSQL search words quickly | migration `alembic/versions/dc9c9cd03744_full_text_index_on_chunks.py` |
| Keyword search | finds chunks with **any** word of the question | `services/keyword_search.py` |
| RRF merge | merges ranked lists by **position** only: `1 / (60 + rank)` from each list | `services/fusion.py` |
| Hybrid search | runs both searches and merges them | `services/hybrid_search.py` |

**Choices**
- **Any word, not all words:** asking for all words missed most of my questions.
- **Code names stay together:** the parts of `response_model` must be next to each other.
- **A dot is read as a space**, so `model_validate` is also found inside `BaseModel.model_validate`.
- **RRF uses positions**, because the scores of the two searches are on different scales. So in hybrid mode `score` only gives the order.
- **`threshold` is refused in hybrid** (422 `THRESHOLD_NOT_SUPPORTED`): it is a cosine similarity, and keyword results have none.
- `mode` can be sent with each `/search` and `/ask` request. Without it, `SEARCH_MODE` decides.
- `HYBRID_CANDIDATES` (50): how many results each search gives to the merge.

## 2. Re-ranker (task 2)
**Why:** a second stage can read the question and each chunk together and put the best first.

| Choice | What it is | Code (`services/`) |
|---|---|---|
| `none` | keeps the order of the search | |
| `cohere` | a hosted service, model `rerank-v5.0-fast`; needs `COHERE_API_KEY` | `cohere_rerank.py` |
| `bge` | the model `BAAI/bge-reranker-v2-m3` on my own PC | `bge_rerank.py` |

The shared rules are in `rerank.py`.

**How it behaves**
- With a re-ranker, `RERANK_CANDIDATES` (50) chunks are found and the best ones are kept.
- **If it fails or takes longer than `RERANK_TIMEOUT_SECONDS` (3.0), the search order is kept.** The request still works.
- The log gets only the kind of error, not its text.
- A choice that cannot work (no key, or `bge` without its packages and model) gives 503 `RERANKER_NOT_CONFIGURED`.
- No database connection is held while the re-ranker is waited for.

**Extra rules for `bge`**
- It downloads nothing and runs no code from the model's repository. The model version is fixed.
- The model is loaded by the first question and kept.
- It scores one question at a time. Another one meanwhile keeps the search order.
- After a time-out it finishes its current batch, then stops.
- **Its packages (`torch`, `transformers`) are not in the project environment.** I decided to leave them out. I tested it from a separate environment.

## 3. Query rewriting and multi-query (task 3)
| | Query rewriting | Multi-query |
|---|---|---|
| What it does | fixes typos, abbreviations and filler words | writes up to `MULTI_QUERY_VARIANTS` (3) other wordings and searches them too |
| Extra cost | 1 model call (and 1 embedding if the text changed) | 1 model call, and an embedding for each wording |
| Prompt | `prompts/query_rewrite/v1.md` | `prompts/multi_query/v1.md` |

Code: `services/query_transform.py` (the model calls and checks) and `services/search_plan.py` (what to search).

**Safety rules**
- If a rewrite or a wording **loses a code or name** of the question, it is not used.
- If a model call fails or takes longer than `QUERY_TRANSFORM_TIMEOUT_SECONDS` (5.0), the question is searched as it is.
- The new wordings are used **only to search**. The answer and the re-ranker get the user's question.
- A follow-up that `/ask` already rewrote is not rewritten twice.

**Limit:** the code checks names, repeats and length. It does not check that a wording keeps the **meaning**.

## 4. The "found by" log line (task 6)
Each search writes one line, `retrieval top result`.

| Field | Meaning |
|---|---|
| `found_by` | `vector`, `keyword`, `both`, or `none` when nothing was found |
| `search_mode`, `wordings_searched` | how it searched |
| `chunk_id` | the final top chunk |
| `vector_rank`, `keyword_rank` | its best position in each search |
| `wordings_with_chunk` | how many wordings found it |
| `reranked`, `rank_before_rerank` | whether it was re-ranked, and where it stood before |
| `request_id`, `tenant_id`, `user_id`, `feature` | which request it was |

It has **no question and no chunk text**. Code: `services/retrieval.py`; the field names are also listed in `core/logging.py`.

## 5. Timing script (task 5)
`scripts/day13_stage_timing.py` times the app's own search functions from outside. The app's code was not changed for it. Without `--send` it times the local stages; with `--send` it also calls the real embedding service and Cohere.

## Where the pieces meet
| File | Role |
|---|---|
| `services/retrieval.py` | `find_chunks`: search each wording, merge, re-rank, log. Used by both routes |
| `api/v1/search.py`, `api/v1/ask.py` | the two routes |
| `api/deps.py` | picks the re-ranker from the settings |
| `core/config.py` | all the settings above |

The settings are **not** listed in `.env.example`; their names and defaults are in `core/config.py`.

## What is not built or not done
- HyDE, query decomposition and filters taken from the question: in the plan to learn, not in the tasks.
- `bge` in Docker was not tried.
- The new code for the query flags, `bge` and the log line was not checked on the running API.
- `.dockerignore` does not list `.eval-cache/`.
