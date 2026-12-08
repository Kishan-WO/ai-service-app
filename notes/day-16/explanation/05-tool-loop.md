# Task 3: the tool-calling loop for `/chat`

## The idea
```text
ask the model, offering the tools
  text answer            -> done
  tool calls             -> run them together, add each result under its call id, ask again
after CHAT_TOOL_MAX_ROUNDS rounds -> ask once more with tool_choice "none"
```
The model only **asks**. My code decides what runs and how often.

## What changed
| File | Change |
|---|---|
| `services/llm_types.py` | new `ToolCall`; the role `tool`; `ChatMessage` can carry calls or a result; `LLMRequest.tools` and `allow_tool_calls`; `LLMResponse.tool_calls` |
| `services/llm_openai.py` | sends tools and tool messages, reads tool calls back; sends nothing new when there are no tools |
| `services/llm_anthropic.py` | the same for Anthropic: calls are blocks, and all results of one round go in **one** user turn |
| `services/tools/loop.py` | `run_tool_loop` and `replay` (new) |
| `api/v1/chat.py`, `schemas/chat.py` | the request flag `use_tools` (default off) |
| `core/config.py` | `CHAT_TOOL_MAX_ROUNDS`, default 4 |

## `run_tool_loop`, step by step
1. Copy the messages, so the caller's list is not changed.
2. Call `client.generate`. It goes through the usual retry, fallback and accounting wrappers.
3. Add up the token usage of every call.
4. No tool calls: return the text.
5. Otherwise add the assistant message **with** its calls.
6. Run the calls with `asyncio.gather` (parallel). `gather` keeps the order.
7. Add one `tool` message per call. A failed call is a message too, so the model can recover.

## Limits
| Limit | Value | Why |
|---|---|---|
| rounds | `CHAT_TOOL_MAX_ROUNDS` = 4 | a model can ask forever, and each round is paid |
| calls in one round | 5 | the rest get an error result |
| a model that ignores `none` | gets a fixed apology, stop reason `max_rounds` | |

## Decisions (the simplest first version)
- **No streaming of tool rounds.** With `use_tools`, the answer arrives as one `token` event. `replay` turns it into stream events, so saving and disconnect handling are reused.
- **Only the final answer is stored.** Later turns do not see earlier tool results.
- `done` lists `tools` and `tool_rounds`.
- `use_tools` is off by default, so `/chat` behaves as before.

## Gemini detail
A tool call can carry `extra_content` (Gemini's thought signature). It is kept in `ToolCall.extra` and sent back unchanged.

## Results on 4 Dec 2026
- The whole test suite: 1254 passed.
- One live run of the loop with `gemini-3.1-flash-lite` and all three schemas: one round, it called `get_current_time` and answered with the date.
- **Not run live:** `/chat` over HTTP with `use_tools`, `search_docs` with real data, parallel calls from a real model, and the Anthropic adapter.

## Known limits
- The client waits for all rounds before the first byte; a long tool run can look frozen.
- If the client leaves during the rounds, the loop still finishes and is paid for.
- A fallback to another provider in the middle of a loop has not been tried: call ids and extra data differ between providers.
- Task 4 (logging each decision) is not done.
