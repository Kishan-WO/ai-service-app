# Task 4: log every decision

**The task:** which tool, its arguments, the result size and the latency.

## Two kinds of line (logger `ai_service.tools`)

| Line | When | Fields (besides request, tenant, user) |
|---|---|---|
| `tool decision` | after every reply of the model | `decision` (`tools`, `answer`, `refused_round_limit`), `tools_asked`, `tools_offered`, `tool_round`, `model` |
| `tool call` | after every call, run or refused | `tool`, `tool_arguments`, `tool_status`, `tool_error`, `result_chars`, `latency_ms`, `tool_round`, `tool_call_id` |

With one `request_id` the whole request can be followed: what the model chose, what ran, what came back, and whether it then answered.

## What is **not** logged, and why
A search question can be personal ("salary of Asha"), and results are document text.

| Value | In the log |
|---|---|
| an argument declared `loggable` (`base`, `quote`, `max_results`) | its value, cut at 40 characters |
| any other argument | only its type or length: `<14 characters>` |
| an argument name the model invented | counted: `"undeclared": 1` |
| a tool name from the model | cut at 40 characters |
| the result | only its size, `result_chars` |

So a new argument is **private by default**: it must be declared to be shown. A `loggable` name that matches no argument fails at registration, so a typing mistake is noticed.

The price: from the logs alone I cannot see **what** was searched. That is a deliberate choice, and the same one as the retrieval log of Day 13.

## The changes
| File | Change |
|---|---|
| `services/tools/registry.py` | `loggable=` on the decorator, `describe_arguments` |
| `services/tools/builtin.py` | declares the loggable arguments |
| `services/tools/loop.py` | `_log_decision`; `_run` measures and logs; `_decide` says whether a call runs |
| `core/logging.py` | the new fields added to the formatter's list; a field not listed there is silently dropped |

Each call is also a trace span `tool:<name>` (Day 15), with the same described arguments, status and size. I have not looked at these spans in Langfuse.

## A real run on 4 Dec 2026 (`gemini-3.1-flash-lite`)
| Step | Seen in the log |
|---|---|
| decision, round 0 | asked for `get_current_time` and `get_exchange_rate` together |
| call | `get_current_time`, ok, 85 characters, 1296 ms |
| call | `get_exchange_rate` `{base: USD, quote: INR}`, ok, 79 characters, 133 ms |
| decision, round 1 | `answer` |

The second decision came about **two minutes** after the calls: that model reply was very slow. I did not find out why. This run used the adapter directly, without the retry, timeout and accounting wrappers of the app.

## Tests
`tests/test_tool_logging.py` (8 tests) reads the lines **as printed** by `JSONFormatter`, so a field missing from the formatter's list would fail.
