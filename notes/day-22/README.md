# Day 22: Study Material Assistant

## Objective

Build one end-to-end feature for students to ask questions about a new study corpus in
English, Hindi, or Hinglish. Answers must be grounded in the uploaded material, include
validated citations, remember each student's course and preferences, and offer teacher-ticket
creation with human approval. Institute data must remain isolated.

## Existing pieces to reuse

| Requirement | Existing implementation | Day 22 work still needed |
|---|---|---|
| Authenticated institute / tenant boundary | `CurrentUser`, tenant-scoped documents, retrieval filters, and Day 22 retrieval isolation check | Expand isolation coverage to ingestion, memory, and ticket storage |
| Upload and ingestion | `/documents/upload`, ingestion jobs, PDF parsing and chunking; both Day 22 PDFs ingested | OCR/low-text page handling remains a corpus limitation |
| Hybrid retrieval and citations | `/study/ask`, 30-case corpus evaluation, and validated citation checks | Diversify the table-heavy evaluation set with guide questions; make all five unanswerable answers use the exact localized refusal |
| Student memory | Existing extraction, contradiction handling, retrieval, and `/memories`; cross-session course/preference and contradiction checks passed | None identified for the current demo scope |
| Agent limits and approval | Separate study MCP and approval flow; approved/rejected ticket paths checked | Add an actual teacher role and durable ticket backend |
| Retries, fallback, quotas | Clean provider-unavailable response checked; shared retry and tenant quota hooks are present | Fallback and quota rejection were not exercised for Day 22 |
| Observability | Shared tracing and model cost accounting are available | Langfuse credentials were not configured for a trace capture; no stage-level cost report yet |
| Evaluation | Separate 30-question set and retrieval/no-retrieval comparison recorded | Cost report excludes judges and is not a production estimate |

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

- [x] Choose and record a fresh corpus for this feature.
- [x] Include and parse a populated table-heavy study PDF; a live Jupiter diameter question cited page 2.
- [x] Define a measurable success target before tuning; report sample counts and limits.
- [x] Build and source-review a 30-item golden set with answerable, unanswerable, table, Hindi, and Hinglish questions.
- [x] Compare retrieval-enabled answers with a no-retrieval baseline under the same judge and set.
- [ ] Verify citations refer only to retrieved source chunks; test honest refusals (zero invalid citations; only two of five unanswerable answers exactly match the localized refusal; the other three refuse but add extra detail).
- [x] Verify course/preferences persist across sessions and contradictions supersede old facts (both live checks passed with disposable users).
- [x] Verify ticket creation waits for approval (approved and rejected paths checked); tenant scoping of ticket persistence is limited by the shared in-memory demo board.
- [ ] Verify tenant isolation through ingestion, retrieval, memory, and ticket tools (retrieval isolation checked; broader paths pending).
- [ ] Exercise retries, fallback, per-tenant limits, and a clean provider-unavailable response (clean unavailable response checked; remaining behavior pending).
- [ ] Capture Langfuse traces with cost and latency by stage (not configured in this environment).
- [ ] Document architecture, five worst answers, cost per 1,000 questions, p95 latency, limitations, and next steps (per-1k cost is derivable from the mean; worst-answer analysis and full cost remain pending).
- [x] Ensure the feature runs in Docker Compose; a clean-checkout path remains to be documented and verified.

## First implementation boundary

Keep Day 22 orchestration, schema, and prompt in separate study-assistant modules. Reuse existing
tenant-scoped retrieval, context budgeting, chat persistence/streaming, and citation helpers
without changing `/ask` behavior. The Day 22 MCP server exposes `search_material` and
`create_doubt_ticket`; ticket creation is gated by explicit approval in the Day 22 agent flow.

## Implementation milestone 1

Added `POST /api/v1/study/ask` with its own request schema, prompt, API handler, and orchestration
service. It imports and reuses tenant-scoped retrieval, context budgeting, chat persistence and
streaming, plus citation helpers. Existing `/ask` implementation files have been restored to
their original behavior. The request accepts optional `course` context and `response_language`
(`english`, `hindi`, or `hinglish`); these are handled only by the study-assistant service. Course
context is included in the user message but not in the retrieval query, because an initial live
table lookup showed that adding a broad course prefix displaced a specific table chunk. Course
input is included in the existing memory extractor and recall flow. Disposable-user live checks
confirmed course and preference facts were saved, the preference shaped a later-session answer,
and a corrected course superseded its previous fact.

The source guide's worksheet table is blank. A second project-generated table PDF was created from
NASA/NSSDCA's Planetary Fact Sheet values and ingested as four chunks. A live English lookup for
Jupiter's diameter returned 142,984 km with a page 2 citation. Hindi and Hinglish versions returned
the same value with page 2 citations and no invalid citations. `evals/day22/golden.jsonl` has 30
source-reviewed cases; add guide questions to broaden beyond table lookups.
The study endpoint now imports the existing tenant-and-user-scoped memory recall helper before
answer generation and schedules the existing memory extraction/update flow after the stream.
Course input is included in that extraction request so an explicitly supplied course can be
remembered. Disposable-user live checks verified persistence, recall, and contradiction
replacement; no existing `/chat` or `/ask` memory behavior was changed.

## Golden-set evaluation

### Acceptance target

For the 30-item Day 22 set, require at least 27/30 correctness passes, at least 95% faithfulness
passes among non-refusal answers, relevant-page hit@5 on at least 23/25 answerable questions, and
zero invalid citations. Unanswerable prompts must produce the expected localized refusal. This
target was set after the first baseline and before revising the prompt.

The 30-item run is recorded in `evals/day22/evaluation-report.json`. Retrieval passed correctness
for 30/30 items; the no-retrieval baseline passed 7/30. Faithfulness passed 28/28 non-refusal
answers. All five unanswerables were judged as refusals, but only two exactly match the short
localized refusal; three add explanations. The expected source page
appeared in the top five for all 25 answerable items (hit@5 1.00), with zero invalid citations.
After tightening refusal wording, answer-model mean cost was $0.000695 per retrieval question and
$0.000103 for the baseline; answer p95 latency was 28.6 s and 7.0 s respectively. These costs
exclude judge calls and are not a full production estimate.

## Day 22 MCP service

The separate MCP server is `ai_service.mcp_server.study_server` and serves `search_material` plus
`create_doubt_ticket`. Run it with `python -m ai_service.mcp_server.study_server`; the API agent is
available at `POST /api/v1/study/agent` with status and approval routes below that path. The
ticket tool requires a short-lived signed proof tied to the authenticated user, tenant, title, and
description. The agent issues that proof only after an explicit approval decision. In Docker
Compose the `study-mcp` service is started alongside the API. The ticket board still reuses the
project's in-memory demo implementation and is not a durable external ticket system. The current
user model has no teacher role, so the approval actor is the authenticated user who started the
agent run.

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
