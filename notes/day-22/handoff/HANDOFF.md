# Day 22 handoff

Updated: 2026-12-16
Workspace: `C:\Projects\ai-eng\ai-service`
Branch: `day-22`; this session's changes are uncommitted. Latest commit before this work is
`48b2ad3` (`Add Day 22 study assistant work in progress`).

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
- The expanded 35-item golden evaluation is in `evals/day22/evaluation-report.json`: retrieval
  correctness 35/35, baseline 7/35, faithfulness 30/30 answerable cases, hit@5 30/30, zero invalid
  citations across 36 citations, and exact localized refusals 5/5. Mean answer-model costs are
  $0.000685 retrieval and $0.000109 baseline; p95 latency is 28.6s and 6.5s. Judge costs are
  excluded. The five slowest responses were reviewed and passed both correctness and faithfulness.
- The study stream now canonicalizes explicit refusal openings into the required localized short
  refusal. The evaluator uses the same canonicalization. A local stream check passed for English,
  Hindi, Hinglish and a normal cited answer.
- Added five source-checked guide questions (astrophysics, cosmology, astrophysics objects, color
  mixing, and overlapping shadows); all passed retrieval correctness and faithfulness.
- Separate study MCP tools support tenant-scoped material search and a tenant-keyed in-memory
  ticket action requiring explicit approval. Live search, rejected and approved ticket paths passed.
  Docker Compose config validated; API and study MCP were healthy during live checks.
- Cross-session memory checks confirmed a saved preference affected a later answer, the supplied
  course was saved, and a corrected biology course superseded the older astronomy fact. A separate
  empty-tenant retrieval check returned no study-tenant
  value or citation. Provider-down returned a clean 502 `LLM_UNAVAILABLE` response.
- A local tenant-scope check confirmed approval proofs reject a different tenant, user, or changed
  ticket payload, and that the in-memory ticket board returns no tickets for another tenant.
- A live two-tenant ingestion/memory check passed: tenant A ingested one temporary file; tenant B
  saw no document or job and got 404 for both foreign IDs. Tenant A listed and recalled its
  temporary memory; tenant B listed and recalled none. Both tenants and dependent test data were
  deleted afterward.
- Ruff, compile/import, OpenAPI, and Compose configuration checks passed earlier. No automated
  test suite was run.

## Remaining work and limitations

1. The user model has no teacher role; the initiating authenticated user approved the test
   ticket. Add real teacher authorization before deployment.
2. Fallback backend is unset and daily tenant quota defaults were not exercised. A clean provider
   failure was checked; retries/fallback/quota rejection still need explicit operational checks.
3. Langfuse is now configured in the local `.env`; for Docker the API uses
   `LANGFUSE_BASE_URL=http://host.docker.internal:3001`. The API was restarted and trace delivery
   was confirmed in the Langfuse UI. Existing Study Assistant generation, retrieval, and embedding
   observations are visible. Verify whether the request-level root trace is grouped and named as
   expected. Current evaluation cost omits judge calls and is only an answer-model estimate per
   1,000 questions.
4. Replay the documented clean-checkout setup path in `notes/day-22/README.md`. The corpus parser
   has low-text pages and column spacing artifacts; OCR fallback is absent.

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
