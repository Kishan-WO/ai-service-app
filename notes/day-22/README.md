# Day 22: Study Material Assistant

## Objective

Build one end-to-end feature for students to ask questions about a new study corpus in
English, Hindi, or Hinglish. Answers must be grounded in the uploaded material, include
validated citations, remember each student's course and preferences, and offer teacher-ticket
creation with human approval. Institute data must remain isolated.

## Existing pieces to reuse

| Requirement | Existing implementation | Day 22 work still needed |
|---|---|---|
| Authenticated institute / tenant boundary | `CurrentUser`, tenant-scoped documents, retrieval filters, isolation tests | Add a Day 22 integration test across the entire feature, including tool and memory paths |
| Upload and ingestion | `/documents/upload`, ingestion jobs, PDF parsing and chunking | Validate with the chosen corpus, including a table-heavy PDF |
| Hybrid retrieval and citations | `/ask`, hybrid retrieval, citation checks and streamed responses | Add corpus-specific questions and verify citations and refusals end to end |
| Student memory | Memory extraction, contradiction handling, retrieval, `/memories` | Confirm course/preferences flow into the assistant and remain user-scoped |
| Agent limits and approval | `/agent`, bounded agent loop, approval endpoints | Expose the ticket action through MCP and connect the Day 22 flow to it |
| Retries, fallback, quotas | LLM wrappers, provider registry and per-tenant quotas | Exercise provider-down behavior and record measured limits for the final feature |
| Observability | Langfuse tracing and LLM cost accounting | Trace the end-to-end path and record per-stage cost and latency |
| Evaluation | `evals/golden.jsonl`, retrieval/generation evaluators and no-model smoke eval | Create a separate 30+ question Day 22 set and compare final against no-retrieval baseline |

## Proposed feature flow

```mermaid
flowchart LR
    S[Student] --> API[Authenticated Study Assistant API]
    API --> ING[Upload and background ingestion]
    ING --> DB[(Tenant-scoped documents and pgvector)]
    API --> MEM[Student memory]
    API --> RET[Hybrid retrieval and reranking]
    RET --> GEN[Grounded multilingual answer with citations]
    GEN --> OBS[Trace, cost and latency]
    API --> MCP[MCP tool server]
    MCP --> SEARCH[search_material]
    MCP --> TICKET[create_doubt_ticket]
    TICKET --> APPROVAL[Human approval]
```

## Day 22 acceptance checklist

- [ ] Choose and record a corpus the learner has not used in earlier evaluations.
- [x] Include and parse a populated table-heavy study PDF; a live Jupiter diameter question cited page 2.
- [ ] Define a measurable success target before tuning; report sample counts and limits.
- [x] Build and source-review a 30-item golden set with answerable, unanswerable, table, Hindi, and Hinglish questions.
- [ ] Compare retrieval-enabled answers with a no-retrieval baseline under the same judge and set.
- [ ] Verify citations refer only to retrieved source chunks; test honest refusals.
- [ ] Verify course/preferences persist across sessions and contradictions supersede old facts.
- [ ] Verify ticket creation waits for approval and is scoped to the authenticated tenant.
- [ ] Verify tenant isolation through ingestion, retrieval, memory, and ticket tools.
- [ ] Exercise retries, fallback, per-tenant limits, and a clean provider-unavailable response.
- [ ] Capture Langfuse traces with cost and latency by stage.
- [ ] Document architecture, five worst answers, cost per 1,000 questions, p95 latency, limitations, and next steps.
- [ ] Ensure the feature runs from `docker compose up` and document a clean-checkout path.

## First implementation boundary

Keep Day 22 orchestration, schema, and prompt in separate study-assistant modules. Reuse existing
tenant-scoped retrieval, context budgeting, chat persistence/streaming, and citation helpers
without changing `/ask` behavior. Add a Day 22-specific MCP tool server for `search_material` and
`create_doubt_ticket`; the current `create_ticket` is an in-memory local tool and is not yet the
required MCP ticket integration.

## Implementation milestone 1

Added `POST /api/v1/study/ask` with its own request schema, prompt, API handler, and orchestration
service. It imports and reuses tenant-scoped retrieval, context budgeting, chat persistence and
streaming, plus citation helpers. Existing `/ask` implementation files have been restored to
their original behavior. The request accepts optional `course` context and `response_language`
(`english`, `hindi`, or `hinglish`); these are handled only by the study-assistant service. Course
context is included in the user message but not in the retrieval query, because an initial live
table lookup showed that adding a broad course prefix displaced a specific table chunk. Course
context is not saved as durable memory.

The source guide's worksheet table is blank. A second project-generated table PDF was created from
NASA/NSSDCA's Planetary Fact Sheet values and ingested as four chunks. A live English lookup for
Jupiter's diameter returned 142,984 km with a page 2 citation. Hindi and Hinglish versions returned
the same value with page 2 citations and no invalid citations. `evals/day22/golden.jsonl` has a
30-item first draft; expected evidence still needs page-by-page review.
The endpoint does not yet include the teacher-ticket MCP tool or Day 22 evaluation suite.

## Corpus selected and first ingestion gate

The fresh corpus is NASA's *Space-Based Astronomy: An Educator Guide with Activities*, copied
to `evals/day22/corpus/space-based-astronomy.pdf`. Source and rights details are in
`evals/day22/README.md`. The PDF's own notice permits duplication. Before using NASA material in
AI generated responses, follow current NASA guidance on source disclosure and avoid implying
NASA endorsement.

The first parse inspection found 3 empty pages and 8 pages with fewer than 100 extracted
characters. A body page has two columns: `pypdf` preserves column order but loses some spaces;
OCR restores spaces but interleaves the columns. Ingestion succeeded into a dedicated Day 22
tenant (145 chunks). A query for the page 13 astrophysics definition returned the expected page;
a broad telescope question had an unrelated top result. The guide's visible color worksheet
table is blank, so the project-created two-page planetary metric table now serves as the populated
table source. Its source values and caveats are recorded in the PDF and corpus README.
