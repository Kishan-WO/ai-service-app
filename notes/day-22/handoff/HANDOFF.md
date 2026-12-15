# Day 22 handoff

Updated: 2026-12-15
Workspace: `C:\Projects\ai-eng\ai-service`
Branch: `day-22`; changes are uncommitted. Do not commit unless asked.

## Goal and boundaries

Build a multilingual Study Material Assistant with grounded answers, citations, user memory,
approval-gated doubt tickets, and tenant isolation. Keep the existing `/ask` behavior unchanged.
The feature has its own `/api/v1/study/ask`, `/api/v1/study/agent`, prompt, orchestration, and
MCP server. Shared retrieval, memory, streaming, citations, auth, agent graph, and quota hooks are
reused.

## Implemented and verified

- Fresh NASA astronomy educator guide and a project-generated populated planetary table are in
  `evals/day22/corpus/`; sources, rights, parse limitations, and attribution notes are in
  `evals/day22/README.md`. The PDFs were ingested into a dedicated Day 22 tenant.
- Study ask supports English, Hindi, Hinglish, citations, optional course context, and existing
  user-scoped memory extraction/recall. Existing `/ask` implementation was left unchanged.
- The 30-item golden evaluation is recorded in `evals/day22/evaluation-report.json`: retrieval
  correctness 30/30, baseline 7/30, faithfulness 28/28 scored non-refusal answers, hit@5 25/25,
  zero invalid citations, and refusal judgments on all five unanswerables (only two exactly
  match the requested localized refusal; three add explanation). Mean answer costs
  are $0.000695 retrieval and $0.000103 baseline; p95 latency 28.6s and 7.0s. Judge costs are
  excluded.
- Separate study MCP tools support tenant-scoped material search and a ticket action requiring
  explicit approval. Live search, rejected and approved ticket paths passed. Docker Compose
  config validated; API and study MCP were healthy during live checks.
- Cross-session memory checks confirmed a saved preference affected a later answer, the supplied
  course was saved, and a corrected biology course superseded the older astronomy fact. A separate
  empty-tenant retrieval check returned no study-tenant
  value or citation. Provider-down returned a clean 502 `LLM_UNAVAILABLE` response.
- Ruff, compile/import, OpenAPI, and Compose configuration checks passed earlier. No automated
  test suite was run.

## Remaining work and limitations

1. Broaden tenant isolation checks to ingestion, memory, and ticket operations. The demo ticket
   board is shared in-memory storage, so it is not a durable or tenant-isolated production
   backend.
2. The user model has no teacher role; the initiating authenticated user approved the test
   ticket. Add real teacher authorization before deployment.
3. Fallback backend is unset and daily tenant quota defaults were not exercised. A clean provider
   failure was checked; retries/fallback/quota rejection still need explicit operational checks.
4. Langfuse was not configured for this run. Capture stage traces and cost breakdown when
   credentials are available. Current evaluation cost omits judge calls and does not establish a
   production cost per 1,000 requests.
5. Make all unanswerable answers use the exact localized refusal, add guide-specific questions
   to the table-heavy golden set, analyze five worst answers, and document a clean-checkout
   deployment procedure. Parser has low-text pages and column spacing artifacts; OCR fallback is
   absent.

## Files and state

- Evaluation runner: `scripts/day22_eval.py`; resumable cache is ignored under `.eval-cache/day22/`.
- Day 22 plan and checklist: `notes/day-22/README.md`.
- Corpus notes and evaluation details: `evals/day22/README.md`.
- Handoff PDF: regenerate from this Markdown using `python notes/day-22/handoff/generate_handoff.py`.
- The temporary memory/tenant test users were deleted; the disposable approved ticket was cleared
  by restarting the study MCP container.
- Existing `/ask` behavior was not intentionally modified. Current working tree includes
  uncommitted Day 22 files and edits; inspect `git status` before any branch action.

## Resume procedure

Read this handoff, `../README.md`, and `evals/day22/README.md`; inspect `git status` and the active
branch, then resume from the remaining-work list above. Do not repeat completed live checks unless
the service state or code has changed.
