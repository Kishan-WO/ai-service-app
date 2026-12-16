# Day 22 review order: Study Material Assistant

Use this guide when returning to Day 22 after a break. It follows the path from goals and
constraints through data flow, implementation, UI, and verification. The project branch is
`day-22`.

## Read in this order

1. **Feature map and status:** [README.md](README.md). Read the objective, acceptance checklist,
   and remaining limitations first. This explains what Day 22 is meant to do and what is still
   incomplete.
2. **Corpus and evaluation evidence:** [evals/day22/README.md](../../evals/day22/README.md), then
   [evaluation-report.json](../../evals/day22/evaluation-report.json). This covers the source PDFs,
   data rights/attribution, ingestion limitations, golden set, metrics, and cost/latency scope.
3. **Request and answer flow:**
   - [study.py](../../src/ai_service/api/v1/study.py) — authenticated Study Assistant API endpoint.
   - [study.py schema](../../src/ai_service/schemas/study.py) — request and response models.
   - [study_assistant.py service](../../src/ai_service/services/study_assistant.py) — orchestration:
     user/course context, memory recall, retrieval, answer generation, and citations.
   - [study_assistant prompt](../../src/ai_service/prompts/study_assistant/v1.md) — grounding,
     citation, and language rules.
4. **Shared pieces it calls:**
   - [retrieval.py](../../src/ai_service/services/retrieval.py) and
     [ask_citations.py](../../src/ai_service/services/ask_citations.py) — retrieval and citation
     validation reused from the existing service.
   - [ask_context.py](../../src/ai_service/services/ask_context.py) — context budgeting.
   - [memory_recall.py](../../src/ai_service/services/memory_recall.py),
     [memory_extract.py](../../src/ai_service/services/memory_extract.py), and
     [memory_store.py](../../src/ai_service/services/memory_store.py) — user-scoped saved context.
   - [chat_service.py](../../src/ai_service/services/chat_service.py) — shared chat persistence and
     streaming support.
5. **Agent, tools, and approval flow:**
   - [study_agent.py](../../src/ai_service/api/v1/study_agent.py) — agent run/status/approval API.
   - [study_agent prompt](../../src/ai_service/prompts/study_agent/v1.md) — agent instructions.
   - [study_mcp_tools.py](../../src/ai_service/services/tools/study_mcp_tools.py) — tenant-scoped
     material search and approval-gated doubt ticket tool.
   - [study_server.py](../../src/ai_service/mcp_server/study_server.py) and
     [study_auth.py](../../src/ai_service/mcp_server/study_auth.py) — separate Study MCP service
     and its authentication.
6. **Run and deploy:** [infra/langfuse/README.md](../../infra/langfuse/README.md) explains local
   Langfuse. [docker-compose.yml](../../docker-compose.yml) shows the API, worker, frontend, and
   Study MCP services. The clean-checkout steps are in the Day 22 [README](README.md), with an
   explicit note that they have not been replayed from a clean checkout.
7. **Return to current work:** inspect `git status --short --branch`, then use the remaining work
   and limitations in [README.md](README.md). Do not rely on older status statements in historical
   notes without checking them against the current branch.

## What Day 22 added or changed

Day 22 introduces a separate Study Assistant API at `/api/v1/study/ask`, its request/response
schema, orchestration service, and dedicated prompt. It reuses existing tenant-scoped retrieval,
context budgeting, citation validation, chat streaming/persistence, and user memory. Existing
`/ask` behavior was kept separate.

It also adds a separate study-agent API and prompt, Study MCP tools and server, and tenant-bound
approval proof for doubt-ticket creation. The ticket board is still an in-memory demo and there is
no teacher role in the current user model.

The corpus and evaluation additions live under `evals/day22/`: source PDFs, corpus notes, a
35-question golden set, an evaluation runner, and its report. Local evaluation caches are ignored
and are not part of the source corpus.

The detailed implementation history and acceptance checklist are in [README.md](README.md). For
the latest resumed-session state, read [handoff/HANDOFF.md](handoff/HANDOFF.md).

## Current Langfuse setup note

The API container must use a host-reachable URL for Langfuse. In the local `.env`,
`LANGFUSE_BASE_URL` is set to `http://host.docker.internal:3001`; API and secret keys are already
configured there. The API container was restarted, and a synthetic `/extract` request was visible
in the Langfuse Tracing page. Existing Study Assistant entries such as `study_assistant_eval` and
`study_assistant_no_retrieval_baseline`, along with retrieval and embedding observations, were also
visible. The Langfuse UI did not show a distinct root row for the Study Assistant request in that
check, so root-trace grouping should be examined separately if needed.

Do not copy keys into documentation or commit `.env`.
