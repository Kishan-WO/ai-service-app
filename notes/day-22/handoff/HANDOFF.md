# Day 22 handoff

Updated: 2026-12-15
Workspace: `C:\Projects\ai-eng\ai-service`
Branch: `day-22` (created from `day-21`; Day 22 changes are currently uncommitted)

## Goal

Build the Day 22 Study Material Assistant: multilingual, grounded answers with citations,
student-specific course/preferences memory, and teacher doubt-ticket creation behind approval.
Keep institute data isolated. See `../README.md` for the original acceptance checklist.

## Completed

- Reviewed the Day 22 plan and mapped requirements to the existing service.
- Chose NASA's *Space-Based Astronomy: An Educator Guide with Activities* as a fresh corpus.
- Copied the PDF to `evals/day22/corpus/space-based-astronomy.pdf` (5,496,393 bytes).
- Recorded its source, rights notice, and AI attribution caveat in `evals/day22/README.md`.
- Inspected extraction: 106 pages, about 190,677 cleaned characters; three pages empty and
  eight pages under 100 characters. OCR trial restored spacing but interleaved columns.
- Ingested in a dedicated Day 22 tenant: 145 chunks. A targeted search found the astrophysics
  definition on page 13; a broad telescope query had an unrelated top result.
- Updated the corpus notes and Day 22 plan with these findings and the remaining table-data gap.
- Added `POST /api/v1/study/ask` with a dedicated API handler, request schema, prompt, and
  orchestration service. It reuses tenant-filtered retrieval, context budgeting, conversation
  streaming, and citation helpers while leaving old `/ask` behavior unchanged. Optional `course`
  and `response_language` fields support the study flow; no-retrieval replies are localized for
  Hindi/Hinglish. Course context is request-scoped and not saved to memory.
- Verified the live OpenAPI includes `/api/v1/study/ask` and `StudyQuestionRequest`. One
  authenticated English question returned SSE successfully with a page 13 citation and no
  invalid citations. Hindi/Hinglish refusal and multi-turn behavior are not verified yet.
- Added a generated two-page planetary metric table PDF based on a cited NSSDCA fact table and
  ingested it into the Day 22 tenant in four chunks. English, Hindi, and Hinglish diameter
  questions returned 142,984 km with a page 2 citation and no invalid citations.
- Checked the Moon distance footnote through `/study/ask`; it returned the Earth-relative
  caveat with citations to both table pages.
- Drafted `evals/day22/golden.jsonl` with 30 unique questions (25 answerable and 5 unanswerable)
  across English, Hindi, and Hinglish. Reviewed its table values and page references against the
  generated PDF; tightened answers that previously claimed more than the indexed text supports.
  The set has not been run through an evaluator.
- Updated Day 22 and corpus notes to describe the endpoint and current limits.

## Current limitations and decisions

- The guide's visible color worksheet table is blank; it cannot answer table value questions.
- NASA's Planetary Fact Sheet is a candidate populated table source:
  https://nssdc.gsfc.nasa.gov/planetary/factsheet/index.html
- Preserve citations to source/page, disclose the source, and do not imply NASA endorsement.
- Existing service features can be reused: `/ask`, ingestion, hybrid retrieval/citations,
  memory, agent approval, retries/quotas, and Langfuse. A Day 22-specific MCP ticket integration,
  30+ item evaluation set, no-retrieval baseline, and end-to-end measurements are still needed.
- Course context is request-scoped; it is not yet saved as durable student memory. No automated
  Day 22 tests have been run.

## Next steps

1. Add guide-specific examples to diversify the 30-item table-focused golden set, then run the
   evaluator and compare retrieval-enabled answers with the no-retrieval baseline.
2. Implement the MCP search/ticket tools and human approval path by
   reusing existing service components.
3. Verify Hindi/Hinglish refusals, multi-turn memory behavior, and citations on more cases.
4. Evaluate retrieval and no-retrieval baselines, tenant isolation, memory, provider fallback,
   traces, latency, and cost; document the actual results.

## Resume procedure

After conversation compaction, read this handoff PDF first, then this Markdown file and
`notes/day-22/README.md`. Inspect current Git status before editing.

## Git state at handoff

`day-22` contains the Day 22 feature commit. The `day-21` branch remains at its existing
`origin/day-21` commit. The two empty Day 21 placeholders were removed. Existing `/ask` endpoint,
schema, and message helpers are restored unchanged; `router.py` only registers the new Day 22
router. The study assistant now has its own request schema, prompt, and orchestration service.
