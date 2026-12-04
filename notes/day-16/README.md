# Day 16: Tool calling

**Build target (from the plan):** a tool-calling loop with three tools, validation and error recovery.

| Task | What | State | Explanation |
|---|---|---|---|
| 1 | Tool registry | built, tested | [explanation/01-tool-registry.md](explanation/01-tool-registry.md) |
| 2 | Three tools | built, tested; `search_docs` not yet run on a real database | [explanation/02-builtin-tools.md](explanation/02-builtin-tools.md) |
| 3 | Tool-calling loop for `/chat` | built, tested; tried once live (loop only, not over HTTP) | [explanation/05-tool-loop.md](explanation/05-tool-loop.md) |
| 4 | Log every decision | built, tested; seen in one live run of the loop | [explanation/06-tool-logging.md](explanation/06-tool-logging.md) |
| 5 | 20 test prompts, selection accuracy | measured: 90% to 95%; held-out 62.5% unchanged | [explanation/07-tool-selection.md](explanation/07-tool-selection.md) |
| 6 | Break a tool | done: six failures with a real model | [explanation/08-break-tool.md](explanation/08-break-tool.md) |
| 7 | Dangerous arguments | done: tests and five attacks on a real model | [explanation/09-dangerous-arguments.md](explanation/09-dangerous-arguments.md) |
| Notes | Tool design checklist | written | [10-tool-design-checklist.md](10-tool-design-checklist.md) |

The tests of tasks 1 and 2 are explained in [explanation/03-tests.md](explanation/03-tests.md).

The concept notes written before building are in `ai-eng-learning/day-16/learning/`.
