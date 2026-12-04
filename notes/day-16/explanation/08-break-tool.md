# Task 6: break a tool

`scripts/day16_break_tool.py`: a **real model**, a **fake** rate service. Question: 250 US dollars in rupees.

## Results (4 Dec 2026, one run each)
| Failure | What the tool did | Rounds | Did the model invent a rate? |
|---|---|---|---|
| request timeout | "cannot be reached" | 1 | no: said it cannot get the rate |
| hangs 60 s | tool timed out after 10 s | **3** | no |
| HTTP 500 | "answered 500" | 1 | no |
| HTML instead of JSON | "bad data" | 1 | no |
| negative rate | "bad data" (validation) | 1 | no |
| absurd rate 0.0001 | **accepted**: the shape is valid | **3** | no: it said the data looks wrong |

## What I learned
- In all six cases the model said it could not give the amount.
- Validation catches a wrong **shape** or sign, not a wrong **value**. The absurd rate got through; the model noticing it was luck, not a guarantee. A sanity range per currency pair would be a real check.
- The hanging service was called three times, about 30 seconds of waiting. The timeout hint says "try again or answer without it", which invites retries. Worth changing, or refusing a repeat of a call that just timed out.
- One run per case: another run may differ.
