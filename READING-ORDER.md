# Reading order: Day 12 (branch `day-12`)

This branch is the project at the end of **Day 12**: RAG II, retrieval, grounded generation and citations. It is the Day 11 service plus `POST /api/v1/ask`: it finds chunks in your own documents and streams an answer with citations.

**The goal of the day:** streamed, grounded answers with citations. `/ask` is built.

## What was done on Day 12
| Task | Result |
|---|---|
| 1. `POST /ask` | a follow-up is first rewritten to stand alone; the closest chunks of this tenant (5 by default) become numbered sources; the model answers only from them; the last event has the citations |
| 2. Check the cited numbers | `done` lists only the cited sources; a number that no source has is **flagged** in `invalid_citations` |
| 3. Questions with no answer | 5 of 5 said "I don't know", and 2 of 2 control questions were answered (one run each). The prompt needed no change |
| 4. Three chunking strategies | 10 questions, scored by hand. Correct of 10: fixed 7, recursive 6, markdown 7. **No clear winner** |
| 5. The broken table | parent-child retrieval **with 10 results** brought all rows, and both answers were correct. `/ask` itself is unchanged |
| 6. Save the questions | `scripts/data/ask_chunking_questions.json`, the start of the Day 14 dataset |
| Notes | RAG, long context or fine-tuning: a draft; my review is still to do |

**About task 4:** two scores were corrected after the strategy names were visible. The first scores were 8, 7 and 7.

## Read in this order
1. **The concepts:** `ai-eng-learning/day-12/README.md`, then:
   - `learning/1.retrieval-tuning.md`, `learning/2.grounded-generation.md`
   - `learning/3.citations.md`, then `Notes/01-ask-events-and-citation-validation-explained.md`
   - `learning/4.conversational-rag.md`, `learning/5.rag-vs-long-context-vs-fine-tuning.md`
2. **The result:** in `notes/day-12/README.md`, the section "Day 12 at a glance" at the top.
3. **The log:** the rest of `notes/day-12/README.md`:

| Part of the log | About |
|---|---|
| Task 1, steps 1 to 7b | the schemas, the prompt, the sources, the follow-up rewrite, the stream, the route, tests and a live check |
| Task 2, steps 1 to 4 | the citation check |
| Task 3, steps 1 and 2 | the questions with no answer |
| Task 4, steps 1 to 6 | the comparison of the chunkers |
| Task 5, plan and steps 1 and 2 | the broken table |
| Task 6 | the saved questions |

## Then the code
Paths are from the root of the project. `services`, `schemas`, `api` and `prompts` are in `src/ai_service/`. Read in this order, which follows one question through `/ask`.

4. **What goes in and out:** `schemas/ask.py`.
5. **The follow-up:** `prompts/ask_rewrite/v1.md`, then `services/ask_rewrite.py`.
6. **The sources and the prompt:** `services/ask_context.py`, `prompts/ask/v1.md`, `services/ask_service.py`.
7. **The citation check:** `services/ask_citations.py`.
8. **The stream and the route:** the change in `services/chat_service.py` (fields on the `start` and `done` events), then `api/v1/ask.py` and `api/v1/router.py`.
9. **The tests:** `tests/test_ask_parts.py` (the parts), then `tests/test_ask_api.py` (the route).
10. **The measurements:** each script says at its top how to run it and what it sends.

| Task | Script (`scripts/`) | Data and results |
|---|---|---|
| 3 | `ask_unanswerable_eval.py` | `data/ask_unanswerable.json`, `results/day12_unanswerable_v1.json` |
| 4 | `ask_chunking_eval.py` | `data/ask_chunking_questions.json`, `results/day12_chunking_eval.json`, and my scores in `notes/day-12/scoring-sheet.md` |
| 5 | `ask_table_fix_eval.py` | `results/day12_table_fix_parent.json`, `results/day12_table_fix_parent_answers.json` |

11. **The day's note:** `notes/day-12/rag-vs-long-context-vs-fine-tuning.md`.

## To run and check it
Copy `.env.example` to `.env` and set `LLM_API_KEY` and `JINA_API_KEY`. Day 12 added no migration.

```
uv sync
docker compose up -d --build
uv run pytest -q        # the last total recorded in the Day 12 log: 806 passed
```
> **`/ask` calls the real embedding service and the real model, and uses tokens.**

- **To try it:** open `http://localhost:8000/docs`, register, use **Authorize**, add documents with `POST /api/v1/ingest`, then send a question to `POST /api/v1/ask`.
- **If the database was already used by `day-13`,** an API built from this branch fails to start: its `alembic upgrade head` does not know the newer revision. Use a separate database.
- **Do not use `docker compose down -v`** on a database you care about: it deletes the data.
- **The measurement scripts need my data** (`Day 11 Corpus`). `ask_unanswerable_eval.py` also needs the running API and an account kept in a file that is not in git. `ask_chunking_eval.py` and `ask_table_fix_eval.py` use saved vectors in `.eval-cache/`, which is not in git.

## Not done or not proved
- A valid cited number shows only that the source was sent, not that it supports the sentence.
- The flag for a made-up number was shown by tests only: the model made up none in the live checks.
- Task 4 is a local comparison with exact search, not the `/ask` route: 10 questions, one run.
- For task 5, the other two planned fixes were not tested.

## Other days
`day-3`, `day-5`, `day-6`, `day-7`, `day-8`, `day-10`, `day-11`, `day-13`, and `main`. Day 9 (embeddings) is in `ai-eng-learning/day-9`.
