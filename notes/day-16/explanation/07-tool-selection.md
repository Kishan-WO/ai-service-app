# Task 5: does the model choose the right tool?

## How it is measured
- `evals/tool_selection.jsonl`: 20 prompts with known tools (7 search, 3 time, 3 rate, 1 needing two, 6 needing none).
- `evals/tool_selection_heldout.jsonl`: 8 more prompts, **not** used to write the new descriptions.
- Only the model's **first** reply counts. No tool is run. Correct = exactly the expected set.
- Each prompt twice, with the `/chat` system prompt.

```bash
uv run python scripts/day16_tool_selection.py --label after --send
```

## Results (4 Dec 2026, `gemini-3.1-flash-lite`)
| Set | Before | After |
|---|---|---|
| 20 main prompts, 40 calls | 36 (90%) | 38 (95%) |
| 8 held-out prompts, 16 calls | 10 (62.5%) | **10 (62.5%)** |

## The wrong choices
| Prompt | Before | After |
|---|---|---|
| n4: rate in March 2019 | asked the time | asked the exchange rate |
| n5: weather in Surat today | asked the time | correct |
| h1: rain in Mumbai this evening | asked the time | asked the time |
| h2: yesterday's cricket match | asked the time | asked the time |
| h3: euro rate on 1 January 2020 | asked the rate | asked the rate |

## What changed
The descriptions of `get_current_time` and `get_exchange_rate` now say what **not** to use them for.

## What I learned
- The gain on the main set did **not** carry over to new prompts. I wrote the text while looking at n4 and n5, so 95% is flattering. The held-out number is the honest one.
- "Do not use it for weather" did not stop the model. A "do not" in a description is weak with this model.
- Some "wrong" choices are mild: asking the time before saying "I cannot know the weather" costs one round but gives no false answer. I did not read the final answers here.

## Not tried yet
A line in the system prompt ("if no tool can answer, say so without calling one"), a larger model, and more repeats. 8 prompts are too few for a firm number.
