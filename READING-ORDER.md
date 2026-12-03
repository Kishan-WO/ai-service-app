# Reading order: Day 15 (branch `day-15`)

This branch is the project at **Day 15**: the RAG system of Day 14, now **observable**. Every `POST` on `/ask`, `/chat` and `/extract` can send a trace to Langfuse, which runs on my PC. The earlier days are in the other branches.

## What was done on Day 15
| Task | Result |
|---|---|
| 1. Langfuse in Docker, every stage instrumented | a tracing module that fails open; a root span for each request with the user on every span; `embedding`, `retrieval` and `rerank` spans in `/ask`; a span for every model call with prompt, answer, tokens, cost, prompt version and first-token time. `/chat` and `/extract` have the root and the model spans and were not run live |
| 2. Log every retrieval | the `retrieval` span: query, re-rank query, mode, chunk ids, `chunk_index` and scores, which search found the top chunk. No chunk text there (the model span holds the prompt) |
| 3. Dashboard | `AI Service : ask` in Langfuse: p95 latency per stage, cost per query, model-call errors, request errors, refusal rate (from a `refusal` score that the app records) |
| 4. Debug drill | L1: the right page came back, the wrong piece of it, so the refusal was correct |
| 5. Failures to golden items | `F01` to `F05` in `evals/golden.jsonl` (65 items now: 50 development, 15 held out); no scores for them yet |

The decisions are `decisions.md`, entries 73 to 80. The limits are with each step in `notes/day-15/README.md`.

## Read in this order
1. **The concepts:** `ai-eng-learning/day-15/README.md`, then `learning/1.tracing.md`, `Notes/01-one-request-as-a-trace.md`, `learning/2.monitoring.md`, `learning/3.tools-and-langfuse.md`, then `Notes/02-debugging-runbook.md` (section 8 was written after the build).
2. **The build log:** `notes/day-15/README.md`, from the top: what was built, the real outputs, what did not work.
3. **The tracing module explained:** `notes/day-15/notes/notes-langfuse-tracing.md`.
4. **Running Langfuse:** `infra/langfuse/README.md`.
5. **The decisions:** `decisions.md`, entries 73 to 80.

## Then the code
Paths are from the root of the project.
| Group | Files |
|---|---|
| **Settings** | `src/ai_service/core/config.py` (`LANGFUSE_*`) |
| **The tracing module** | `src/ai_service/core/tracing.py`, then `tests/test_tracing.py` |
| **A trace for each request** | `src/ai_service/core/middlewares.py`, `api/deps.py` (`trace_user`), `main.py` (flush at shutdown), the routers of ask, chat and extract |
| **Search stages** | `services/search_service.py`, `services/retrieval.py`, `services/rerank.py`; tests in `tests/test_ask_api.py` |
| **Model calls and the refusal score** | `services/llm_tracing.py`, `services/llm_accounting.py`; tests in `tests/test_llm_accounting.py` |
| **Golden items** | the last five lines of `evals/golden.jsonl` |

## To run and check it
```
uv sync
uv run pytest -q
```
- **Without Langfuse everything works:** tracing is off when a key is missing. Tests never send.
- **With Langfuse:** start it as in `infra/langfuse/README.md`, put `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in `.env`, and start the app.
- **The traces hold prompts and answers** (and so the text of retrieved chunks), cut to 6000 characters. `LANGFUSE_RECORD_PROMPTS=false` turns that off. My Langfuse listens on `127.0.0.1` only.
- **The Docker image of the API is not rebuilt** with this code; I ran the new code with `uvicorn` on port 8001.
- **Do not use `docker compose down -v`**, here or in the Langfuse folder: it deletes the data.

## Not done or not proved
- `/chat` and `/extract` have no live trace yet.
- The retrieval span has no chunk titles; the trace name is not set on the child spans.
- A shorter wait before retrying a hung model call (the 60 s timeouts) is not decided.
- The fix that the drill suggests is not built; `F01` to `F05` have no scores.
- The dashboard lives in Langfuse's database, not in this repository. Its numbers come from a few requests that I chose, so none of them describes real traffic.
- `ruff check` reports 4 long comment lines in `core/middlewares.py` (one older; three in an old block that I keep for reference).
- From Day 14: whether anything helped me while I labelled the 30 answers is still not written down.

## Other days
`day-3`, `day-5`, `day-6`, `day-7`, `day-8`, `day-10`, `day-11`, `day-12`, `day-13`, `day-14`, and `main`.
