# Golden dataset, review batch 1

**State: reviewed. I approved all six, with no changes** (1 December 2026). They are in [`evals/golden.jsonl`](../../../evals/golden.jsonl).

These six are drafted from `Day 11 Corpus` (synthetic questions), for me to edit. Under **My decision** I write `approve`, `change: ...` or `reject: ...`.

For each question I check:
1. Would a real user ask it like this?
2. Is the expected answer correct and complete, going by the quote?
3. For "no answer": am I sure the documents do not answer it?

---

## N01 (exact-ID, English)
**Question:** What causes the Pydantic error model-field-overridden?

**Expected answer:** A field defined on a base class was overridden by a non-annotated attribute.

**Key points:** field of a base class; overridden without a type annotation.

**Source:** `pydantic-docs/errors/usage_errors.md` (chunk 15 today)
> This error is raised when a field defined on a base class was overridden by a non-annotated attribute.

> assert exc_info.code == 'model-field-overridden'

**My decision:** approve

---

## N02 (exact-ID, English)
**Question:** What is the new name of the anystr_strip_whitespace config setting in Pydantic V2?

**Expected answer:** `str_strip_whitespace`.

**Key points:** `str_strip_whitespace`.

**Source:** `pydantic-docs/migration.md` (chunk 19 today)
> `anystr_strip_whitespace` → `str_strip_whitespace`

**My decision:** approve

---

## N03 (exact-ID, English)
**Question:** I want HTTPBearer to return 403 again when authentication fails. Which method do I override?

**Expected answer:** `make_not_authenticated_error`, in a subclass of `HTTPBearer`.

**Key points:** `make_not_authenticated_error`.

**Source:** `fastapi-docs/how-to/authentication-error-status-code.md` (chunk 0 today)
> you can revert to it by overriding the method `make_not_authenticated_error` in your security classes.

> create a subclass of `HTTPBearer` that returns a `403 Forbidden` error

**My decision:** approve

---

## N04 (unanswerable, English): an error code that is made up
**Question:** What does the Pydantic error model-cache-invalid mean?

**Expected answer:** the app's fixed refusal sentence.

**Why there is no answer:** I made up this code. It looks like Pydantic's real codes, and the search will find the pages of other error codes.

**Absence check:** `model-cache-invalid` is in 0 chunks. `cache invalid` or `cache-invalid` is in 2 chunks; neither holds this code.

**My decision:** approve

---

## N05 (unanswerable, English): the paper is there, the fact is not
**Question:** How many GPU hours did it take to train granite-embedding-311m-multilingual-r2?

**Expected answer:** the app's fixed refusal sentence.

**Why there is no answer:** I found no training time in the paper. The trap is that it does mention a GPU (a single Nvidia H100), but for the **speed of encoding**, not for training.

**Absence check:** in `arxiv-papers/2605.13521.pdf`, 6 chunks match words for cost, GPU or hours. The text around the matches is about the latency cost of vector sizes, the cost of being multilingual on English tasks, and encoding speed on an H100.

**My decision:** approve

---

## N06 (unanswerable, Hinglish): a price that a textbook does not give
**Question:** Platinum catalyst ka ek gram aaj kitne rupaye ka milta hai?

**Expected answer:** the app's fixed refusal sentence (in English, as for U5).

**Why there is no answer:** the chemistry book writes about platinum, but I found no price of it, and "today's price" cannot be in these documents.

**Absence check:** 3 chunks hold "platinum" together with a price or cost word. In them the word is about a lead battery ("inexpensive"), dental amalgam ("low cost") and lanthanide prices.

**My decision:** approve

---

## Limits of these checks
- An absence check searches for **words**. It cannot prove that no chunk answers the question in other words. I looked at the matching text around each hit, not at the whole corpus.
- N01 to N03 are drafted from the document text, so they share words with it. That can make them easier to find than a real user's question.
- The chunk numbers are only for reading today. The dataset matches on **document + quote**.

## The count if I approve all six
| | Now | With this batch | Needed |
|---|---|---|---|
| Questions | 40 | 46 | at least 60 |
| Unanswerable | 5 | 8 | at least 8 |
| Exact-ID (counting Day 13's five) | 5 | 8 | at least 8 |

A question in this count is not finished yet: the Day 9 ones still need expected answers and quotes, and several sets need a category.
