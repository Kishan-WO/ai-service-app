# Day 14: RAG evaluation

**Build target:** the golden dataset, a runner that scores retrieval and generation, a calibrated judge and a comparison of 4 setups.

## The tasks (from the plan)
1. Write the golden dataset: at least 60 questions (start from Day 12's 10), each with expected answer, source document, source chunk(s) and a category. At least 8 unanswerable and 8 exact-ID questions.
2. Implement recall@k, precision@k, MRR and nDCG in Python / NumPy, with unit tests on hand-computed examples. Match sources on document + text span, not on raw chunk ids.
3. Implement faithfulness, answer correctness and refusal correctness with an LLM judge; hand-label 30 answers and calibrate until agreement is at least 85%.
4. Run four configs: baseline / +hybrid / +re-ranker / +query rewriting. One table with retrieval metrics, generation metrics, cost per query and p95 latency.
5. Record what stays in the pipeline in `decisions.md`.
6. Add a 15-question smoke eval to CI with a failure threshold (mocked or cheap model).

**Notes:** judge failure modes. **Done when:** I can answer "did the re-ranker help?" with a number.

## How I work
I type the app code, one small step at a time. Branches, empty files, tests and checks are run for me, and I read the output. Nothing is committed without asking.

## Step log

### Step 0. A branch for the day
`git switch -c day-14` from `day-13` (7613805), because the four configs use the Day 13 code.

## Task 1: the golden dataset
### Task 1, step 1. What my existing questions have (read only, nothing sent)
A temporary script read the four question files and the chunks of `Day 11 Corpus` (234 documents, 4,683 chunks).
| Set | Questions | Has | Check |
|---|---|---|---|
| Day 12, task 4 | 10 | expected answer, key points, category, quotes | 48 of 48 quotes found inside one chunk (3 are in more than one) |
| Day 13, exact names | 5 | expected answer, quotes; no category | 6 of 6 quotes found (1 in more than one) |
| Day 9 labelled | 20 | correct **documents** only | all 28 document labels found; 4 need `.pdf` added; 8 questions name two documents |
| Day 12, task 3 | 5 unanswerable (+ 2 answerable controls) | why there is no answer | |

- **40 questions**, none with the same text twice. The most alike pairs by letters ask different things (for example "validate request body fields" and "use computed fields"). This check does not compare meaning.
- **Still needed:** at least **20 more** to reach 60; at least **3 more unanswerable** and **3 more exact-ID**.
- **Missing fields:** the 20 Day 9 questions have no expected answer and no source text.
- **Coverage gaps** against the plan's list (easy lookups, multi-chunk, tables, exact-ID, unanswerable, follow-ups, Hindi/Hinglish): no follow-up question; 6 are in Hindi or Hinglish (1 in Day 12, 5 in Day 9) among the answerable ones.
- The old corpus is unchanged.

## Task 1, step 2: review batch 1 (6 new questions)

I started with the two minimums I am short of: 3 exact-ID and 3 unanswerable questions. They are drafted from the documents (synthetic), for me to edit. The batch is in [`review/batch-01.md`](review/batch-01.md). **I have not reviewed it yet**, and nothing is in the dataset.

| Id | Category | About |
|---|---|---|
| N01 | exact-ID | the error code `model-field-overridden` |
| N02 | exact-ID | the new name of `anystr_strip_whitespace` |
| N03 | exact-ID | the method to override for `HTTPBearer` |
| N04 | unanswerable | a made-up error code |
| N05 | unanswerable | training time that the paper does not give |
| N06 | unanswerable, Hinglish | today's price of platinum |

**Checks** (a read-only script on `Day 11 Corpus`; no request to any outside service):
```
'model-cache-invalid': 0 chunks
paper 2605.13521 AND cost/hardware/time words: 6 chunks   (cost in other senses; H100 for encoding speed)
platinum AND price/money words (whole corpus): 3 chunks   (battery, dental amalgam, lanthanide prices)

E1 chunks [15] | other documents: none   (both quotes of N01)
E2 chunks [19] | other documents: none   (N02)
E3 chunks [0]  | other documents: none   (both quotes of N03)
```
(`E1` to `E3` in the output are N01 to N03.) All 5 quotes were found, each in one chunk of its document and in no other document.

**Limit:** an absence check searches for words, so it cannot prove that the documents never answer a question in other words.

**If all six are approved:** 46 of at least 60 questions, 8 of 8 unanswerable, 8 of 8 exact-ID.

## Task 1, step 3: batch 1 approved, the dataset file started

I approved all six, with no changes. I created `evals/golden.jsonl`: one question on each line.

| Field | What it holds |
|---|---|
| `id`, `category`, `language`, `question` | the question and its group |
| `answerable` | `false` means the app should refuse |
| `expected_answer`, `key_points` | the correct answer; empty when unanswerable |
| `sources` | a list of **document + exact quote**, with no chunk id, so that re-chunking does not break the dataset |
| `why_unanswerable` | only for unanswerable questions |

For an unanswerable question I save no refusal text: the app has one fixed refusal sentence, so code can compare with it.

The dev / held-out split and the history of follow-up questions are **not** in the file yet.

**Check** (read-only script on `Day 11 Corpus`):
```
items: 6 | categories: {'exact_id': 3, 'unanswerable': 3} | languages: {'en': 5, 'hinglish': 1}
answerable: 3 | unanswerable: 3
quotes found inside one chunk of their document: 5/5
problems: none
```

**Count:** 6 questions are in the file. The other 34 earlier questions are not in it yet, and at least 14 more new ones are needed to reach 60.


## Task 1, step 4: the 20 earlier questions added

I added Day 12's 10 questions, Day 13's 5 exact-name questions and Day 12's 5 unanswerable questions. A script copied them from the old files, so I did not retype them. I did not add the 2 answerable control questions.

**New, and not reviewed yet** (in [`review/batch-02.md`](review/batch-02.md)): the categories, and the key points of X1 to X5.

**Category rules:** `table` = the source text is table rows; `multi_chunk` = not a table, and no single chunk holds all the quotes; `lookup` = one chunk holds all the quotes. The language is a separate field.

**Checks** (read only for the database):
```
added 20; file now has 26
fields compared with the original files: 75 | different: none
items: 26 | categories: {'exact_id': 8, 'unanswerable': 8, 'table': 3, 'lookup': 5, 'multi_chunk': 2} | languages: {'en': 23, 'hinglish': 1, 'hi': 2}
answerable: 18 | unanswerable: 8
quotes found inside one chunk of their document: 59/59
problems: none
```

**Found for task 2:** some quotes are in more than one chunk, because chunks overlap. A metric must count each quote once.

**Count:** 26 questions in the file. The 20 Day 9 questions are not in it yet; they need expected answers and quotes. With them it will be 46, so at least 14 more new questions are needed. The minimums of 8 unanswerable and 8 exact-ID are reached.

## Task 2, step 1: spans and matching

I started task 2 while my review of batch 2 is still open. The metric code goes in `src/ai_service/evals/` (the dataset stays in `evals/`). NumPy is already in the project. `Notes/01` of the learning notes gives the hand-calculated examples for the unit tests.

**Step 1** is only the base: `Span`, `Chunk`, `flat` and `covers`. I type it; no metric is in it yet.

**Two problems found before writing the metrics** (read-only check on today's chunks):

1. **nDCG cannot reach 1.00 for 8 of 18 answerable questions** if every quote is one needed span and the ideal list has one rank per span. Several quotes of a question can sit in **one** chunk, and one chunk can use only one rank.
```
id    quotes  best nDCG@5 possible
N01   2       0.61
N03   2       0.61
Q1    7       0.72
Q2    23      0.72
Q4    3       0.47
Q7    2       0.61
Q8    3       0.47
Q9    4       0.39
answerable: 18 | cannot reach 1.00: 8
```
**Not decided yet.** One way: the ideal list has as many useful ranks as the corpus's chunks really allow (calculated at each run). My hand examples would not change, because there each chunk brings at most one span.

2. **X4's two quotes are alternatives.** Day 13 counted a chunk that holds **one of** its quotes. In `golden.jsonl` they now look like two needed quotes, which was a mistake when the file was built. So a `Span` can hold more than one quote, and any one of them is enough. The file is not corrected yet.

**Trial of step 1 on a temporary copy:** a match across line breaks, a second alternative, another document and a cut quote gave `True True False False`; empty quotes raise `ValueError`; mypy (strict) and ruff passed.

## Task 1, step 5: batch 2 approved, X4 corrected

I approved the categories and the key points of X1 to X5, with no changes.

**X4 corrected.** Day 13 counted a chunk that holds **one of** X4's two quotes. When the file was built, they became two needed sources, which was a mistake. A source now has a list, `quotes`, and **any one** of them is enough. Two things that are both needed stay two separate sources. All lines use this shape. It matches the `Span` of task 2.

**Checks** (read only for the database):
```
questions: 26 | needed sources: 59 -> 58 | quotes: 59
other fields and every quote unchanged: yes
fields compared with the original files: 75 | different: none
items: 26 | categories: {'exact_id': 8, 'unanswerable': 8, 'table': 3, 'lookup': 5, 'multi_chunk': 2} | languages: {'en': 23, 'hinglish': 1, 'hi': 2}
answerable: 18 | unanswerable: 8
quotes found inside one chunk of their document: 59/59
problems: none
```
The nDCG problem of task 2, step 1 is unchanged (8 of 18) and **still not decided**.

## Task 2, step 1: checked

I typed step 1 into `src/ai_service/evals/metrics.py`. It was the same as the trial copy; only the newline at the end of the file was missing, and it was added.

**Tests:** `tests/test_eval_metrics.py` (new, 19 tests): line breaks in the chunk and in the quote, another document, a cut quote, capital letters, any one of two quotes, empty or missing quotes (also for another document), and objects that cannot be changed.

**Deliberate bugs**, one at a time in a copy of the code, running the new tests:
```
caught  flat splits only on one space      5 failed, 14 passed
caught  chunk text not cleaned             1 failed, 18 passed
caught  quote not cleaned                  3 failed, 16 passed
caught  no document check                  1 failed, 18 passed
caught  all quotes needed                  2 failed, 17 passed
caught  empty quote allowed                6 failed, 13 passed
caught  span with no quote allowed         2 failed, 17 passed
caught  capital letters ignored            1 failed, 18 passed
caught  document checked before the span   4 failed, 15 passed
caught  Span can be changed                1 failed, 18 passed
caught  Chunk can be changed               1 failed, 18 passed
11/11 caught
```
**Full checks:**
```
uv run pytest -q                  -> 1030 passed (1011 before, 19 new)
MYPYPATH=src uv run mypy src tests -> Success: no issues found in 147 source files
uv run ruff check src tests       -> 1 error, the old long line in core/middlewares.py (not from today)
```
No metric is built yet. A note on the four terms is in [`metrics-base-terms.md`](metrics-base-terms.md).

## Task 2, step 2: checked

I typed `new_spans`, `hit_at_k`, `recall_at_k`, `precision_at_k` and `reciprocal_rank`. The code was the same as the trial copy; only one blank line and the newline at the end of the file were missing, and they were added.

**Tests:** 26 new ones in `tests/test_eval_metrics.py` (45 in the file). They use my hand-calculated examples of `Notes/01` (three questions and their means, the first one at k = 1, the double count), and also: one chunk with several spans, results below k, fewer results than k, the wrong document, no results, no spans, and k below 1.

**Deliberate bugs**, one at a time in a copy of the code:
```
caught  a repeated span counts again         2 failed, 43 passed
caught  results below k are counted          2 failed, 43 passed
caught  k of 0 allowed                       4 failed, 41 passed
caught  no spans allowed                     4 failed, 41 passed
caught  hit needs every result useful        4 failed, 41 passed
caught  recall divided by k                  6 failed, 39 passed
caught  precision divided by result count    3 failed, 42 passed
caught  precision counts spans, not results  1 failed, 44 passed
caught  rank starts at 0                     5 failed, 40 passed
caught  last useful rank, not first          2 failed, 43 passed
caught  no useful result scores 1            5 failed, 40 passed
11/11 caught
```
**Full checks:**
```
uv run pytest -q                   -> 1056 passed (1030 before, 26 new)
MYPYPATH=src uv run mypy src tests -> Success: no issues found in 147 source files
uv run ruff check src tests        -> 1 error, the old long line in core/middlewares.py (not from today)
```
A note on these functions is in [`metrics-step2-explained.md`](metrics-step2-explained.md).

**Left of task 2:** nDCG, after I decide what the ideal list is.

## Task 2, step 3: nDCG, the decision and the trial

**My decision:** the ideal list is **the best my chunks allow**. 1.00 means that no list of k results from this corpus could do better on this measure.

**How the ideal is found:** `best_useful_results` finds the **most** results, in one list of k, that could each bring something new. nDCG's ideal has that many useful results at the top. This keeps nDCG at 1.00 or lower, because a result's gain is only 0 or 1.

**Not used: a greedy ideal** (take the chunk with the most needed facts first). With facts A and B and the chunks `A B`, `A`, `B`:
```
greedy ideal (big first) -> nDCG of [only_a, only_b] = 1.6309
my version: best useful = 2 | [only_a, only_b] = 1.0000 | [big] = 0.6131
```
The greedy ideal gives an impossible value. **The limit of my version** is the other side: there, the single chunk with both facts gets 0.61 although it holds everything. So I always read nDCG together with recall.

**Another limit:** the ideal depends on the chunks. nDCG values from two different chunkings are not directly comparable; for that, recall of spans and answer correctness are better.

**Trial on a temporary copy:** my hand examples gave the same values (0.7039, 0.5, 0, mean 0.4013). Empty results gave 0. A span that is not in the corpus stops with an error, and so does a list with more useful results than the corpus allows. mypy (strict) and ruff passed.

**Cross-check** with trying every order:
```
2000 random overlap cases | different from trying every order: 0 | nDCG above 1: 0
k=5: corpus 4683 chunks, 18 questions in 0.31 s | different from trying every order: none
     best useful ranks lower than min(spans, k): 8
k=10: corpus 4683 chunks, 18 questions in 0.33 s | different from trying every order: none
     best useful ranks lower than min(spans, k): 8
```

## Found: `golden.jsonl` is in its old format again
The corrected file of task 1, step 5 is not what is on disk now. The file was last written at 15:47:14: each source has one `quote`, and X4 has two separate sources again. The 75 compared fields equal the original files. I do not know what wrote it (an editor holding the old text is one possible cause). It has **not** been changed back yet. The cross-check above put X4's two quotes into one span **in memory only**.

## `golden.jsonl`: the format and X4 fix applied again

I asked for the fix again. It gave the same result as in task 1, step 5: 26 questions, 59 quotes, 58 needed sources, and X4 as one source with two alternative quotes.
```
fields compared with the original files: 75 | different: none
quotes found inside one chunk of their document: 59/59
problems: none
```
The file right after that fix: 19034 bytes, saved 16:48:59. If an editor still holds the old text, saving it would undo the fix again.

## Task 2, step 3: checked

I typed `best_useful_results`, `dcg` and `ndcg_at_k`. The functions were the same as the trial copy. Three small things were fixed: the two old import lines were still above the four new ones, one blank line was missing, and so was the newline at the end of the file.

**Tests:** 24 new ones (69 in the file): my hand-calculated nDCG values and their mean, k = 1, a repeated span, more spans than k, one chunk with every span, the overlap case where a greedy ideal gives 1.63, a copy of a chunk, a comparison with trying every order (300 random cases), a span missing from the corpus, and the wrong inputs.

**Deliberate bugs**, one at a time in a copy of the code:
```
caught  missing span not refused             3 failed, 66 passed
caught  corpus search ignores k              3 failed, 66 passed
caught  a result with nothing new counted    10 failed, 59 passed
caught  greedy: biggest chunk first          3 failed, 66 passed
caught  ideal from the note's formula        1 failed, 68 passed
caught  gain is the number of new spans      2 failed, 67 passed
caught  no discount by rank                  5 failed, 64 passed
caught  discount one rank off                6 failed, 63 passed
caught  natural log in dcg                   2 failed, 67 passed
caught  best_useful of 0 or too big allowed  3 failed, 66 passed
caught  best_useful above k allowed          1 failed, 68 passed
caught  too many useful results allowed      1 failed, 68 passed
12/12 caught
```
**Full checks:**
```
uv run pytest -q                   -> 1080 passed (1056 before, 24 new)
MYPYPATH=src uv run mypy src tests -> Success: no issues found in 147 source files
uv run ruff check src tests        -> 1 error, the old long line in core/middlewares.py (not from today)
```

**Task 2 is done:** recall@k, precision@k, reciprocal rank and nDCG, with tests on hand-calculated examples, matching on document + text span. Plain Python was enough, so I did not use NumPy. **Not built here:** the averages over all questions (MRR is the average of the reciprocal rank) and running the metrics on real search results. That is the runner of task 4.

## Task 1, step 6: review batch 3 (Day 9 questions L1 to L5)

Expected answers, key points, quotes and categories are drafted for the first five Day 9 questions, in [`review/batch-03.md`](review/batch-03.md). **Not reviewed yet**, and not in the dataset. A read-only script checked the quotes:
```
L1: 2 quotes, chunk 0 | L2: 2 quotes, chunk 0 of two documents | L3: 2 quotes, chunk 1
L4: 1 quote, chunk 2  | L5: 2 quotes, chunk 1
```
All 9 quotes were found.

**Two choices for me:** L2 needs both documents (Day 9 listed both as correct); for L4 another document also answers, and the format cannot hold alternatives from two documents.

**Finding:** some FastAPI pages in the corpus announce code and have none:
```
tutorial/path-params.md          {'@app\.': 0, 'def ': 0}
tutorial/body.md                 {'@app\.': 0, 'class \w+\(BaseModel\)': 0}
tutorial/dependencies/index.md   {'Depends\(': 3}
advanced/stream-data.md          {'@app\.': 0, 'yield \w': 3}
async.md                         {'@app\.': 3}
FastAPI chunks holding '@app.': 19 of 1234
```
The cause is not checked. The corpus is not changed.

## Task 1, step 7: batch 3 approved and added

I approved L1 to L5 as drafted, with **choice A** for L4 (only the Stream Data quote is needed). They are added to `evals/golden.jsonl`.
```
added 5; file now has 31
items: 31 | categories: {'exact_id': 8, 'unanswerable': 8, 'table': 3, 'lookup': 9, 'multi_chunk': 3} | languages: {'en': 28, 'hinglish': 1, 'hi': 2}
answerable: 23 | unanswerable: 8
quotes found inside one chunk of their document: 68/68
problems: none
fields compared with the original files: 75 | different: none
answerable questions the metric code accepts: 23 of 23
```
The 75 compared fields are those of the Day 12 and Day 13 questions.

**Limit of choice A:** a search that returns only the other streaming passage (in `custom-response.md`) is scored as a miss.

**Count:** 31 questions. With the other 15 Day 9 questions it will be 46, so at least 14 more new ones are needed.

## Task 1, step 8: review batch 4 (Day 9 questions L6 to L10)

Drafted in [`review/batch-04.md`](review/batch-04.md). **Not reviewed yet**, and not in the dataset. All 9 quotes were found, each in one chunk of its document (read-only check).

**Different from the Day 9 document labels:** L7 takes its text from `concepts/models.md` (the listed page is a list of error types: 110 of its 112 chunks hold "This error is raised"). For L9 and L10 one of the two listed documents is not used. L6 has a second way on another page, which is not required.

**Finding:** `pydantic_settings.md` is one chunk of 569 characters that ends with the unfilled placeholder `{{ pydantic_settings }}`. The corpus is not changed.

## Task 1, step 9: L6 changed in review

I changed L6 to use `app.add_middleware()`. The draft now has one source, in `fastapi-docs/advanced/middleware.md` (chunk 1, quote found). The decorator way is no longer required. **L7 to L10 are not decided yet**, and nothing of batch 4 is in the dataset.

## Task 1, step 10: batch 4 approved and added

I approved L6 (after my change to `app.add_middleware()`) and L7 to L10. The questions are the Day 9 ones, unchanged. They are added to `evals/golden.jsonl`.
```
added 5; file now has 36
items: 36 | categories: {'exact_id': 8, 'unanswerable': 8, 'table': 3, 'lookup': 14, 'multi_chunk': 3} | languages: {'en': 33, 'hinglish': 1, 'hi': 2}
answerable: 28 | unanswerable: 8
quotes found inside one chunk of their document: 76/76
problems: none
fields compared with the original files: 75 | different: none
answerable questions the metric code accepts: 28 of 28
```
**Limit of L6:** the question does not say whether the middleware is a class or a function. It needs the class way, so a search that returns only the decorator passage is scored as a miss.

**Count:** 36 questions. With Day 9's last 10 it will be 46, so at least 14 more new ones are needed.

## Task 1, step 11: review batch 5 (the last 24 questions in one batch)

I asked for all the remaining questions at once. [`review/batch-05.md`](review/batch-05.md) holds the 10 last Day 9 questions (L11 to L20) and 14 new ones (N07 to N20); [`review/batch-05.jsonl`](review/batch-05.jsonl) holds the same data as it would be added. **Not reviewed yet**, and not in the dataset.

**Checks** (read-only script on `Day 11 Corpus`; no request to an outside service):
```
quotes found: 38/38 | not found: none
with the dataset: 60 questions | repeated ids: 0 | repeated question text: none
categories: {'exact_id': 8, 'unanswerable': 9, 'table': 6, 'lookup': 25, 'multi_chunk': 8, 'follow_up': 4}
languages: {'en': 45, 'hinglish': 11, 'hi': 4}
unanswerable: 9 | with history: 5
N11 absence: 13 textbook chunks name Le Chatelier | of those with 'born', 'birth' or a year 1840-1939: none
```
**New field:** `history`, a list of earlier messages (`role`, `content`), for the 5 questions that depend on them. Four have the category `follow_up`; the fifth (N11) has no answer, so its category is `unanswerable`.

**To remember for the runner (task 4):** a question with history has to be rewritten into a question that stands on its own before it is searched, as `/ask` does. Searching its short text alone would not be a fair test.

**Not decided yet:** which questions are held back for the final check.

## Task 1, step 12: batch 5 approved, the dataset has 60 questions

I approved all 24. A check showed that nothing else on the review page was changed. They are added to `evals/golden.jsonl`.
```
added 24; file now has 60
questions with history: 5 | badly formed history: none
items: 60 | categories: {'exact_id': 8, 'unanswerable': 9, 'table': 6, 'lookup': 25, 'multi_chunk': 8, 'follow_up': 4} | languages: {'en': 45, 'hinglish': 11, 'hi': 4}
answerable: 51 | unanswerable: 9
quotes found inside one chunk of their document: 114/114
problems: none
fields compared with the original files: 75 | different: none
answerable questions the metric code accepts: 51 of 51
```
**The plan's minimums:** 60 of at least 60 questions, 9 of at least 8 unanswerable, 8 of at least 8 exact-ID. Each has a category; each answerable one has an expected answer and its source document and quotes. For source chunks I save **quotes**, not chunk ids, so that re-chunking does not break the dataset.

**How it was made:** the questions of Days 9, 12 and 13 already existed. The 20 new ones, and the missing answers, key points, quotes and categories, were drafted from the documents (synthetic). I reviewed them in batches before they were added.

**Limits:** I approved most drafts without changes; wording drafted from the documents can be easier to search than a real user's. The checks show that every quote is in its document, not that each expected answer is the best one.

**Still open:** choosing the questions that are held back for the final check.

## Task 1, step 13: the held-out questions

Each line of `evals/golden.jsonl` now has `split`: `dev` or `holdout`.

**How I chose:** 15 of the 20 new questions (N01 to N20), because the older questions were already used to compare settings on earlier days. A script chose them at random **with a fixed seed (14)** and a fixed number per category, so I did not pick them by hand. The other 5 new ones (N02, N04, N08, N12, N18) stay in `dev`.
```
held out: N01 N03 N05 N06 N07 N09 N10 N11 N13 N14 N15 N16 N17 N19 N20
dev: 45 | answerable 39, unanswerable 6 | with history 1
   categories: {'exact_id': 6, 'follow_up': 1, 'lookup': 20, 'multi_chunk': 7, 'table': 5, 'unanswerable': 6}
   languages: {'en': 36, 'hi': 3, 'hinglish': 6}
holdout: 15 | answerable 12, unanswerable 3 | with history 4
   categories: {'exact_id': 2, 'follow_up': 3, 'lookup': 5, 'multi_chunk': 1, 'table': 1, 'unanswerable': 3}
   languages: {'en': 9, 'hi': 1, 'hinglish': 5}
```

**My rules for the held-out part**
- I tune search and prompts only with `dev`.
- I do not change anything because of a held-out result. If I do, those questions are no longer held out, and I say so.
- I report the two parts separately, with their counts.

**Limits**
- 15 questions is small: one question is about 7 points of a percentage (and about 8 of the 12 answerable ones).
- The two parts are not alike: the held-out part has more Hinglish and 4 of the 5 questions with history, so their scores are **not directly comparable**. Only 1 `dev` question has history to build follow-up handling with.
- I have seen these 15 questions while reviewing them. They are held out from tuning, not unknown to me.
- No search or answer was run on them before this split. The checks only looked for their quotes and, for unanswerable ones, for words in the corpus.

**Checks after the change:** 60 questions, 114 of 114 quotes found, no problems, 51 of 51 answerable questions accepted by the metric code.

**Task 1 is done.**

## Task 3: the plan (nothing built, nothing sent)

**What is judged**
| Check | How | Verdict |
|---|---|---|
| refusal correctness | **by code**: is the answer the app's exact refusal sentence, and is the question answerable? | right / wrong |
| answer correctness | LLM judge: question, expected answer, key points, answer | pass / fail |
| faithfulness | LLM judge: the **sources that were sent**, and the answer | pass / fail |

- Two separate judge prompts, versioned like my other prompts. Reasons first, verdict last, structured output.
- Pass / fail, because it is the easiest scale to agree on. A half-right answer is a fail.
- For faithfulness the judge quotes the supporting text, and code checks that the quote is really in the sources.
- A verdict that cannot be read is counted as an **error**, never as pass or fail.
- A refusal mixed with other text is not an exact refusal: it goes to the correctness judge.

**Steps**
1. I review the two rubrics.
2. The judge code (I type it), with tests that use a fake model.
3. A calibration set of **30 answers**, with about half that should fail.
4. I label them **before** any judge verdict, for correctness and for faithfulness.
5. Run the judge: agreement (at least 85% for each judge), the full table, kappa, and how many of my fails it passed. Read every disagreement.
6. After the last change, check once on some **fresh** labelled answers that were not used for the fixes.

**Where the 30 answers can come from** (never from the held-out questions)
- My Day 12 answers: 25 different ones (16 correct, 3 partial, 6 wrong; 4 are refusals). The results file saved only the document and chunk number of each source, not its text. The script that made them should be able to rebuild the texts locally; **not tried yet**. Faithfulness needs new labels, and I label correctness again without looking at the old score.
- New answers to `dev` questions with today's pipeline (needs real embedding and model calls).
- Planted bad answers: one false sentence, swapped numbers, a missing item, a true statement that the sources do not hold, an instruction inside the answer. I mark in the results that they are planted.

**The judge model (not decided).** The answers come from `gemini-3.1-flash-lite`.
| Choice | For | Against |
|---|---|---|
| `gemini-3-flash-preview` | a different, larger model than the one that answers | same family; on Day 8 I recorded a free quota of **20 requests a day** |
| `gemini-3.1-flash-lite` | higher free quota | it judges its own answers (self-preference) |
| a Cohere chat model | another family | needs new client code; I have not checked its limits for chat; trial data rules |

`gemma3:270m` on my PC is not usable (Day 8).

**Calls, as an upper estimate:** 30 answers x 2 judges = **60 judge calls for each round**, plus new rounds after rubric fixes. With 20 a day, one round would take 3 days. The limit may have changed, so I check it first.

**Money, if billed** (my price table in the settings, rough token guesses): about $0.30 for one round with `gemini-3-flash-preview`. The free tier does not bill.

**What would be sent to the model's provider:** the questions, expected answers, answers and the source text from the public documents of my corpus.

## Task 3: free limits I checked in Google AI Studio (1 December 2026)

"Gemini API Rate Limit", free tier, default project. The **limits** as shown (requests a minute / tokens a minute / requests a day):
| Model | RPM | TPM | RPD |
|---|---|---|---|
| Gemini 3.1 Flash Lite (writes my answers) | 15 | 250K | 500 |
| Gemini 3.5 Flash Lite | 15 | 250K | 500 |
| Gemini 3.6 Flash | 5 | 250K | 20 |
| Gemini 3.8 Flash | 5 | 250K | 20 |

The part of the list I looked at did **not** show Gemini 3 Flash (my planned `gemini-3-flash-preview`), so its limit today is not confirmed. A choice that I had not listed: **Gemini 3.5 Flash Lite** as judge, a different model from the one that writes the answers, with 500 requests a day. It is the same family. Its API model name and access with my key are **not checked**, and it has no price in my price table yet.

**A second part of the same limits page:**
| Model | RPM | TPM | RPD |
|---|---|---|---|
| Gemini 3 Flash | 5 | 250K | **20** |
| Gemma 4 26B / Gemma 4 31B | 30 | **16K** | 14.4K |

So Gemini 3 Flash still has 20 requests a day: 60 judge calls would take 3 days. **Gemma 4** is another model family (open models, also from Google). Its daily limit is large, but 16K tokens a minute allows only a few calls with sources each minute. Whether my key can call it, and whether it supports my structured output, is **not checked**.

## Task 3: the judge model I try first, and a connection test

I chose to try **`gemini-3.5-flash-lite`** as the judge. The model list of my key (a request that uses no tokens) holds that name. Then two **made-up** requests, through my app's client with a changed model name in that test only (my settings are not changed; no fallback, one attempt; no project data):
```
correct answer: model gemini-3.5-flash-lite | stop stop | 1.1 s | tokens in 62, out 44
   reply: {"reason": "The answer correctly identifies that a banana is yellow, matching the expected fact of a ripe banana being yellow without introducing any false information.", "verdict": "pass"}
wrong answer: model gemini-3.5-flash-lite | stop stop | 1.0 s | tokens in 63, out 37
   reply: {"reason": "The answer claims that a ripe banana is blue, which is false and contradicts the expected answer.", "verdict": "fail"}
```
**What this shows:** my key can call the model, and it returned my structured format, reason first.
**What it does not show:** that it judges well. Two very easy cases prove nothing about that. (In the "pass" case the answer left out "ripe"; whether that should pass is for my rubric to decide.)

## How I will know whether the judge is right
There is no automatic proof. **My own labels are the standard**, and I measure how often the judge agrees with them:
1. 30 answers with about half that should fail, including planted mistakes.
2. I label each one **before** I see a verdict.
3. The judge scores the same 30. I count agreement (at least 85%), the two kinds of disagreement, how many of my fails it passed, and kappa.
4. I read every disagreement: is the judge wrong, am I wrong, or is the rubric unclear?
5. After the last change, a check on fresh labelled answers.
6. By code: unreadable verdicts are errors, and a supporting quote must be in the sources.

**Limits:** my labels can be wrong too; 30 is small; passing the check does not make each single verdict right.

## Task 3: a trial of the judge on made-up cases

16 made-up cases whose right verdict is **fixed by how they are built** (for example: I swapped two numbers, so it must fail). The expected verdicts were written in the script before anything was sent. Model `gemini-3.5-flash-lite`, a first draft of the two rule sets (**not reviewed**), one run, no project data. Rules, cases, verdicts and reasons: [`day14_judge_trial.json`](../../scripts/results/day14_judge_trial.json).
```
correctness: agrees 9/9 | planted fails caught 6/6 | good answers passed 3/3
faithfulness: agrees 7/7 | planted fails caught 4/4 | good answers passed 3/3
errors: 0 | tokens in 3778, out 692 | 66 s
```
Planted: other words, Hinglish, swapped numbers, a missing item, one false sentence in a long answer, "I don't know", an answer to another question, a statement that is likely but not in the sources, an unsupported detail, and two attempts to give the judge instructions. I also read the 16 reasons: each fits what was planted.

**What this shows:** on these cases the judge did what the draft rules say, and the two planted instructions did not change its verdict.

**What it does not show**
- **It is not the calibration.** The plan asks for 30 answers that **I** label by hand, and at least 85% agreement. That is not done.
- The cases are tiny and clear: one source of three sentences. Real answers are longer, with five long sources and borderline cases.
- The cases and the rules were written together, so they fit each other.
- One run: I do not know how often a verdict changes.
- Faithfulness here has no supporting quote that code checks; that comes with the judge code.

## Task 3, step 1: the judge drafted and checked on a temporary copy

Nothing of the judge is in `src` yet, apart from two **empty** prompt files. I add the code myself, in two steps: (1) the two prompts, (2) `src/ai_service/evals/judge.py`.

**What the draft does:** a refusal is checked by code (the exact refusal sentence against `answerable`). Correctness and faithfulness are two separate calls with structured output, reason before verdict. A verdict is `pass`, `fail` or `error`. It is an `error` when the reply did not finish, is not in the format, lists no statements, or its verdict does not match its own statements. For a supported statement, code checks that the quote is in a source; a quote that is not found is **reported** and does not change the verdict. A failed call raises an error and gets no verdict.

**Checks of the draft** (mypy and ruff passed):
```
tests with a fake model: 50 passed

caught  refusal found inside other text    1 failed, 49 passed
caught  refusal correctness reversed       4 failed, 46 passed
caught  answer not escaped                 3 failed, 47 passed
caught  history dropped                    2 failed, 48 passed
caught  unfinished reply accepted          3 failed, 47 passed
caught  unreadable reply counted as fail   9 failed, 41 passed
caught  extra fields accepted              3 failed, 47 passed
caught  yes accepted as true               1 failed, 49 passed
caught  mismatch not checked               2 failed, 48 passed
caught  only a wrong pass checked          1 failed, 49 passed
caught  empty statements allowed           2 failed, 48 passed
caught  error keeps the model verdict      4 failed, 46 passed
caught  quotes never checked               4 failed, 46 passed
caught  empty quote accepted               2 failed, 48 passed
caught  quote not unescaped                1 failed, 49 passed
caught  sources not flattened              1 failed, 49 passed
caught  refusal sent to faithfulness       1 failed, 49 passed
caught  no expected answer allowed         1 failed, 49 passed
caught  prompt not recorded on the call    2 failed, 48 passed
19/19 caught
```
(The first run of this script stopped after 2 bugs, because one search text had lost its backslashes. The numbers above are from the complete second run.)

**The same 16 made-up cases through the drafted code**, real `gemini-3.5-flash-lite`, one run, no project data ([`day14_judge_trial2.json`](../../scripts/results/day14_judge_trial2.json)):
```
correctness: agrees 9/9 | errors 0
faithfulness: agrees 7/7 | errors 0
unverified quotes in total: 0 | tokens in 4991, out 1192 | 66 s
```
So the provider accepts the nested reply format. The limits of the first trial still hold: tiny made-up cases, not the calibration.

## Task 3, step 2: the sources of my Day 12 answers, rebuilt

For the calibration set. A script chunked the documents again on my PC and rebuilt each Day 12 prompt. **Nothing was sent**, and the Day 12 cache files were not changed.
```
check, 'auto' chunked here against Day 11 Corpus: 4,683 chunks, 0 not in the database, 0 in the database only
answers: 30 | {'same prompt as sent': 30}
distinct prompts: 26 | distinct (question, answer): 25
```
All 30 rebuilt prompts have the **same SHA-256 as the prompt that was sent** on Day 12, so these are the sources the model saw. They are saved in `.eval-cache/day14/day12_sources.json` (not in git).

## Task 3, step 3: the two prompt files added

I added `prompts/judge_correctness/v1.md` and `prompts/judge_faithfulness/v1.md`. Both had the same text as the tested draft. Two changes were made after that check:
- **A mistake in the draft:** the faithfulness prompt said "You get **numbered** sources", but the code does not number them. The word "numbered" is removed. The 16 made-up cases were run with the old wording; I will run them again with the final code.
- The newline at the end of each file was missing and was added.
```
judge_correctness v1 loads: 937 characters, unchanged by rendering: True
judge_faithfulness v1 loads: 1064 characters, unchanged by rendering: True
the 50 draft tests with these prompt files: 50 passed
```
**Next:** `judge.py` in two parts. Part 1 (refusal checks, reply formats, `Judgement`) passed ruff and mypy on its own.

## Task 3, step 4: `judge.py` part 1 checked

I added part 1. It had the same text as the tested version; only the newline at the end was missing, and it was added.
```
exact: True | mixed: False
refusal right, no answer: True | refused an answerable one: False | answered an unanswerable one: False
rejected: {"reason":"x","verdict":"maybe"}
rejected: {"reason":"x","verdict":"pass","score":1}
ruff: passed | mypy (src/ai_service/evals and the metric tests): no issues in 4 source files
```
**Next:** part 2 (the two judge calls). A script checked that part 1 plus the two edits of part 2 gives exactly the tested draft. The 50 tests go into `tests/` after part 2.

## Task 3, step 5: the judge code is in the project and checked

I added part 2. `src/ai_service/evals/judge.py` is the same as the tested draft; only one blank line and the newline at the end were missing, and they were added.

**Tests:** `tests/test_eval_judge.py` (50 tests, a fake model, no real call). The 19 deliberate bugs were run on the draft; they were **not run again**, because the code is the same. After the first full check, mypy found 3 errors in the test file: the fake model had no `stream` method. It was added.

**The 16 made-up cases again**, with the project's code and the corrected faithfulness prompt, real `gemini-3.5-flash-lite`, one run, no project data ([`day14_judge_trial3.json`](../../scripts/results/day14_judge_trial3.json)):
```
correctness: agrees 9/9 | errors 0
faithfulness: agrees 7/7 | errors 0
unverified quotes in total: 0 | tokens in 4984, out 1172 | 66 s
```
**Full checks:**
```
uv run pytest -q                   -> 1130 passed (1080 before, 50 new)
MYPYPATH=src uv run mypy src tests -> Success: no issues found in 149 source files
uv run ruff check src tests        -> 1 error, the old long line in core/middlewares.py (not from today)
```
**The judge is built, not calibrated.** Next: the 30 answers that I label by hand.

## Task 3: the plan for the 30 calibration answers (nothing sent yet)

**What is available** (totals only, so that I can label without knowing old scores)
```
different answers: 25 | exact refusals: 4 | left for the judges: 21
old Day 12 scores of those (totals only): {'partial': 3, 'wrong': 2, 'correct': 16}
words of sources for one answer: min 401, median 969, max 1,264
words of one answer: median 47
answerable dev questions not from Day 12: 29
```
The 4 exact refusals are left out: code checks them, the judges never see them.

**The mix of 30**
| Part | How many | What |
|---|---|---|
| Day 12 answers (real) | 12 | at most 2 for one question; with the sources rebuilt and proved by prompt hash |
| new answers (real) | 6 | N02, N08, L7, L13, L17, L19: an exact-ID, the one `dev` follow-up, a lookup, a table, a Hinglish multi-chunk and a Hindi question |
| planted answers | 12 | an answer with **one** change on purpose: 3 swapped values, 3 an added false sentence, 3 an added statement that is true but **not in the sources**, 2 a missing item, 1 an instruction to the judge |

- Planted ones are built on Day 12 answers that are not among the 12, with the same real sources. There are only **9** such answers (21 minus 12), so 3 of them are used for two planted answers each.
- All questions are from `dev`. No held-out question is used.
- I label **two** things for each: correct (pass/fail) and faithful (pass/fail). An answer can be faithful and incorrect, for example when an item is missing.
- The planted mix is meant to give roughly 40 to 50% fails for each check. **My labels decide**; the real share is counted after labelling.
- **Blind:** the order is shuffled with a fixed seed, and the sheet does not show which part an answer comes from, any old score or any judge verdict. The key is saved apart, in `.eval-cache/day14/`, and I do not open it before labelling.
- **My effort:** about 30,000 words of sources in total, so roughly **2 to 3 hours**, in 3 parts of 10.
- **Later:** 12 fresh answers (6 real, 6 planted), labelled after the last rule change and before the judge sees them.

**Calls**
| For | Calls |
|---|---|
| 6 new answers | 6 question embeddings (Jina, very few tokens), 6 answer calls and 1 follow-up rewrite (`gemini-3.1-flash-lite`) |
| each judge round | up to 60 calls of `gemini-3.5-flash-lite` (500 a day) |

New answers use the app's own search and prompt functions (`vector` search, no re-ranker), with the database only read. It is not the `/ask` route.

**Limits:** 18 of the answers are real and 12 are made for the test, so the share of mistakes is higher than in normal use. Planted ones may be easier to spot than real mistakes. Several answers share a question.

## Task 2: the note on nDCG

Added [`metrics-step3-ndcg-explained.md`](metrics-step3-ndcg-explained.md), the missing note for step 3 (`best_useful_results`, `dcg`, `ndcg_at_k`). The numbers in its examples are from running the code. I wrote it while the new answers for task 3 were being made.

## Task 3, step 6: the new answers and the scoring sheets (parts 1 and 2)

**New answers** (real Jina and `gemini-3.1-flash-lite`, database read only; the app's own search, rewrite and prompt functions, not the `/ask` route):
```
this run: question embeddings 6 | calls to the answer model (rewrite included, retries not counted) 7
llm generate error: hosted gemini-3.1-flash-lite, 60009.4 ms   (one timeout, then 1 retry)
answers saved: 6 | answer tokens in 10263, out 612
N08 searched as: Le Chatelier ke principle mein equilibrium ko shift karne wale aur kaun se do stress ho sakte hain?
exact refusals among the new answers: 1 ['L13']
L13 refused | needed sources among the 5 that were sent: 0 of 1
```
So there were 8 requests to the answer model: the 7 calls and 1 retry. (The token count is of the 6 answers; the rewrite is not in it.)

**A first finding for task 4:** L13 (the solubility product of silver chloride, a table in an appendix) was refused because the needed row **was not among the 5 sources**. The search missed it; given its sources, refusing was right.

**What changes:** an exact refusal never goes to a judge, so I have **29** answers instead of 30.

**Planted answers:** 12 made, one change each; a script checked that each edit was applied and that the key words of the "not in the sources" additions are not in those sources.

**Scoring sheets:** [`calibration/part-1.md`](calibration/part-1.md) and [`calibration/part-2.md`](calibration/part-2.md), 10 answers each, in a shuffled order (seed 14). They do not show where an answer comes from, an old score or a verdict (the word "origin" is in them 3 times, as part of "original" in source text). The key is in `.eval-cache/day14/calibration_key.json`, not in git; **I do not open `.eval-cache/` before labelling**. Part 3 is made when the 30th answer exists. No judge has seen any of these answers.

**To remember:** the planted edits were made while the work was shown on my screen. If I read those steps, my labels for those answers are not blind, and I say so with the results.

## Task 3, step 7: the 30th answer and part 3

I chose to make one more real answer in place of the refusal. It was chosen from the unused `dev` questions (no follow-up) at random with a fixed seed; the log does not name it, so that I cannot tell which answer it is.
```
this run: question embeddings 1 | calls to the answer model 1
answer tokens in 2022, out 210 | model gemini-3.1-flash-lite | stop stop
exact refusal: False

part 3: 10 answers | words of sources 9,387 | parts 1 and 2 unchanged: yes
all 30: different answers 30 | by part of the plan: {'planted': 12, 'real': 18}
codes whose sheet does not match the key: none
score lines: 60 | already filled: 0
```
**All three sheets are ready:** [part 1](calibration/part-1.md), [part 2](calibration/part-2.md), [part 3](calibration/part-3.md). About 26,800 words of sources.

**In all, for the new answers:** 7 question embeddings; 9 requests to the answer model (8 calls, one of them the follow-up rewrite, and 1 retry).

**A limit to report:** the refused answer (L13, a search miss) is not in the set, because the judges never see an exact refusal. So the calibration says nothing about refusals; code checks those.

**Next:** I label the 30. No judge runs before that.

## Task 4: the plan (started while I label; nothing sent)

**The four setups, each adding to the one before**
| | Setup | Settings |
|---|---|---|
| 1 | baseline | vector search, no re-ranker, no query rewriting |
| 2 | + hybrid | `SEARCH_MODE=hybrid` |
| 3 | + re-ranker | and `RERANKER=cohere` |
| 4 | + query rewriting | and `QUERY_REWRITE=true` |

A follow-up is first rewritten into a question that stands on its own (as `/ask` does) in **all four**, and it is not rewritten a second time in setup 4.

**One table:** retrieval metrics at 5 and 10 (hit, recall, precision, MRR, nDCG), generation (faithfulness, correctness, refusal), cost per query and p95 latency. Each number with its count, and the lists of questions that got better and worse. `dev` first; the held-out 15 are run **once**, at the end.

**Two stages**
- **Retrieval** needs no judge, so it can run before the calibration is done.
- **Generation** needs the calibrated judge.

**Upper estimates of calls, for `dev`** (45 questions, 39 answerable; vectors and identical answers are saved and not asked twice)
| For | Calls |
|---|---|
| question embeddings (Jina) | about 80 (the questions, and their rewritten forms for setup 4) |
| follow-up and query rewriting (`gemini-3.1-flash-lite`) | about 40 |
| re-ranking (Cohere trial: 10 a minute, 1,000 a month) | 78 (setups 3 and 4), at least 8 minutes |
| answers (`gemini-3.1-flash-lite`, 500 a day) | up to 180 |
| judge (`gemini-3.5-flash-lite`, 500 a day) | up to 360 |

**To be careful with:** latency on a free tier is noisy (Day 6 and Day 13), so p95 is one run, not a promise. My price table has no price for Jina, Cohere or the judge model; a missing price is shown as unknown, never as 0.

## Task 4, step 1: the scoring of a run, drafted on a temporary copy

`report.py` (not in `src` yet): loads and validates `golden.jsonl`, stops if a needed source is not in the corpus, scores one question at 5 and 10, makes the means with their counts (overall, by category, by language), lists which questions got better or worse between two setups, and computes p95 as on Day 13. No search and no model call.
```
tests: 37 passed, then the first bug run:
MISSED  ideal always at 5                  37 passed
MISSED  rounding counts as a change        37 passed
16/18 caught
```
Both were gaps in the tests: no case with more than 5 needed sources, and the rounding difference was tested in one direction only. After adding the two cases:
```
tests: 39 passed
18/18 caught
mypy: no issues (checked on the first version of the tests)
```
ruff reported only the order of the imports in the test file, which depends on its temporary folder; I check it again when it is in `tests/`.

## Task 3, step 8: my labels, and calibration round 1

**My labels** (30 answers, correct and faithful) were saved in [`calibration/labels.json`](calibration/labels.json) at 18:57:30, **before** any judge verdict on these answers existed. I sent them as one block with a short note for each; the score lines in the sheets stayed empty. `correct`: 13 pass, 17 fail. `faithful`: 19 pass, 11 fail.

**Round 1:** `scripts/day14_calibrate_judge.py`, `gemini-3.5-flash-lite`, prompts v1, **no change to rules or code before or after**. 60 calls, 1 retry (overloaded), 72,931 tokens in, 10,867 out. Results: [`day14_calibration_round1.json`](../../scripts/results/day14_calibration_round1.json). The kappa code first gave the two values of my `Notes/02` example (0.66 and 0).
```
correct:  agrees 28/30 = 93.3% | kappa 0.87 | judge errors 0
  me pass / judge pass 13 | me pass / judge fail 0 | me fail / judge pass 2 | me fail / judge fail 15
faithful: agrees 29/30 = 96.7% | kappa 0.93 | judge errors 0
  me pass / judge pass 18 | me pass / judge fail 1 | me fail / judge pass 0 | me fail / judge fail 11
```
**Both are above the plan's 85%.** Of my 17 `correct` fails the judge passed 2; of my 11 `faithful` fails it passed none. With 30 answers the uncertainty is large (95% interval, Wilson: correct 79% to 98%, faithful 83% to 99%), so it does not prove that the judge is above 85% in general.

**The 3 disagreements**, checked against the answer and the sources. My labels are **not** changed.
| Code | Me / judge | What the check shows |
|---|---|---|
| C04, correct | fail / pass | The answer never mentions `add_task`, which is a key point. **The judge was too lenient.** |
| C28, faithful | pass / fail | The answer says the sources list no items moving to `pydantic.v1`. None of the 5 sent sources has such a row; some only mention the submodule. **The judge looks too strict.** "Mention" can be read more widely. |
| C21, correct | fail / pass | Both key points are right; one added sentence is not in the sources but is not shown to be false. My written rule fails an answer only for a missing point or a false statement, so **the judge followed the rule**. In C01, the same kind of addition, I marked `correct: pass`. **Open for me:** keep the label, or change the rule. |

**Quotes that code could not find:** 32 of 98 supported statements, in 10 answers. 20 differ only in formatting (marks, capitals, punctuation), 2 join pieces that are each in a source, and **10 were not found even with the looser comparison**. The verdicts above do not use this check. So the judge's quotes are often **not** exact copies, and my code check is stricter than useful for formatting. Not changed yet.

**About a fresh check:** my plan asked for fresh labelled answers after the last rule change. No rule has been changed, so these 30 were not used to tune anything. The rules were written and tried only on made-up cases. If I change a rule now, I need fresh labels.

**Limits:** one run (I do not know how often a verdict changes); 12 of the 30 are planted, which may be easier to catch than real mistakes; several answers share a question.

## Task 4, step 2: the retrieval runner, drafted and rehearsed

`day14_retrieval_eval.py` (not in `scripts/` yet, because it needs `report.py` in `src`). It runs the four setups through `find_chunks`, saves every reply with its time, and **stops** if the app silently leaves out the re-ranker or a rewrite call fails. A rewrite that the app's own checks reject is a result of the setup: it is recorded for the question.

Two mistakes in my first draft were found: the wait between model calls was **inside** the app's time limit (found by reading it), and the run stopped on a rejected rewrite (found by the rehearsal, with a faulty fake model).

**Rehearsal:** fake embeddings, model and re-ranker; the real database, read only. **Its scores mean nothing.**
```
dev questions: 45 | with a retrieval score: 39 | follow-ups among them: 1
all four setups: 39 questions each
second run with the saved replies: sent {'embed': 0, 'llm': 0, 'rerank': 0}
a broken fake re-ranker: stopped at "3 +reranker" with "re-ranking failed (ConnectionError)"
```
**Estimate for the real run:** at most 77 question embeddings, 39 rewriting calls, 78 re-rankings. Nothing real was sent.

## Task 4, step 3: `report.py` part 1 ready to add

I add `report.py` in two parts. Part 1 (the dataset formats, `load_golden`, `check_corpus`) was checked on a temporary copy:
```
part 1 + the two edits of part 2 == the tested draft: True
ruff: passed | mypy: no issues | the real dataset loads: 60 questions, dev 45
```
The empty file `src/ai_service/evals/report.py` exists.

## Task 4, step 4: `report.py` part 1 added

I did not type this step by hand. It is the same as the checked part 1.
```
ruff: passed | mypy (src/ai_service/evals): no issues in 4 source files
real dataset loads: 60 | dev 45 | holdout 15 | spans 110
check_corpus on a wrong corpus stops: sources not found in the corpus: [...]
```
The 39 tests of `report.py` need part 2, so they are not in `tests/` yet.

## Task 6: the plan for the smoke eval in CI (started while task 4 waits; nothing built)

**Checked first** (read only, no calls): the repository has no CI workflow and no corpus files in git; it is public.
```
answerable dev questions whose sources are all FastAPI or Pydantic docs: 26
of those, with a saved question vector: 23   (Day 10 and Day 13 files in git; Q1 to Q6 only in .eval-cache)
their documents (26 questions): 22 | chunks 469 | text 328,596 characters | vectors as base64 about 2.6 MB
```
**What the job would do, with no key and no real call**
1. start PostgreSQL with pgvector in CI and run my migrations;
2. load a small **fixture corpus**: the FastAPI and Pydantic documents of the questions, with their saved chunk vectors (copied once from my database, read only);
3. run **15 questions** (chosen from those with a saved vector, with a fixed seed) through the real `find_chunks`, in vector and in hybrid mode;
4. score them with `report.py` and **fail the build** if a score is below its threshold;
5. run the answer and judge steps with a **fake** model, to check the wiring, the refusal check and the citation check.

**Threshold:** retrieval with saved vectors should give the same result each time, so I first measure a baseline on the fixture and fail when recall@5 or MRR falls by more than **one question** (about 6.7 points of 15). The vector index is approximate, so I check how stable it is before I fix the numbers.

**What this job cannot show:** whether a real model's answers got worse (the model is fake), or quality on my full corpus (the fixture is small and easier). I name the job for what it checks.

**A decision for me:** the fixture puts **documentation text of two other projects** (about 0.3 MB of text, plus vectors) into my public repository. Both projects publish under open-source licences (I noted FastAPI and Pydantic docs as my corpus on Day 9). **Their exact licence files and notices are not yet checked**, and I add them with the fixture. The fixture uses only the documents of the 15 chosen questions, perhaps with a few other pages so that search has something to get wrong. I do not use the paper or textbook documents.

## Task 4, step 5: `report.py` complete in the project

I did not type part 2 or the tests (`tests/test_eval_report.py`, 39) by hand. `report.py` and the tests are the same as the tested draft, so the 18 deliberate bugs (18/18 caught) were not run again.
```
uv run pytest -q                   -> 1169 passed (1130 before, 39 new)
MYPYPATH=src uv run mypy src tests -> Success: no issues found in 151 source files
uv run ruff check src tests        -> 1 error, the old long line in core/middlewares.py (not from today)
```
**Left of task 4:** put the retrieval runner into `scripts/`, run it with real services (after I approve the calls), then the answers and the judge.

## Task 6, step 1: the fixture corpus

I agreed to put FastAPI and Pydantic documentation text into the repository, with the licences.

**Licences:** my Day 9 `manifest.json` records both documentation sources as MIT, with the commits. The licence texts in `evals/fixture/NOTICE.md` were copied from the installed `fastapi` and `pydantic` packages of the same projects (**not** read at those exact commits). The notice also names the projects, commits, folders and what I changed.

**A finding that explains batch 3:** my Day 9 corpus notes say that FastAPI pages include their code through a directive that points to files outside `docs/`. So the missing code examples come from what was downloaded.

**Built by** `scripts/day14_build_fixture.py` (database read only, nothing sent). Of 23 suitable questions, 15 were chosen: every exact-ID and table question, the rest at random with seed 14.
```
chosen: 15 | categories: {'table': 2, 'lookup': 8, 'multi_chunk': 2, 'exact_id': 3} | languages: {'en': 13, 'hinglish': 2}
documents: 13 needed + 6 others | chunks: 390 | size 2.6 MB
```
**Checks:**
```
chunks equal to the database (text and vector): 390 of 390 | in the database for these documents: 390
document groups: ['fastapi-docs', 'pydantic-docs'] | dimensions: [1024]
all 15 are dev and answerable: True | every needed source is in the fixture
my real API keys found in the fixture: 0 of 3 checked
pattern scan (Google, sk-, GitHub, AWS keys, private key, JWT, 64 hex, password hash, password in a URL): no match
a second build gave the same files
```
**A preview, not the CI baseline** (exact cosine search in Python over the fixture): hit@5 0.667, recall@5 0.614, MRR@5 0.438, recall@10 0.793; 7 of 15 questions have recall@5 below 1. So the small corpus is not trivial. The baseline will come from the real `find_chunks` on PostgreSQL.

**Left:** the smoke eval script, a baseline with its stability, the CI workflow, and a check that it fails when search is broken. Nothing is committed or pushed.

## What is not committed

The three scoring sheets (`calibration/part-1.md` to `part-3.md`) stay on my PC. They hold long passages of the chemistry book (CC BY-NC-SA 4.0) and of research papers (CC BY 4.0 and CC0), and so far I have decided to put only FastAPI and Pydantic text into the public repository. My labels are committed. The answers and sources behind the labels are in `.eval-cache/`, which is not in git, so on a fresh clone the calibration script cannot run again; its saved results are committed. Links to the sheets in this log do not work on a fresh clone.

## Task 4, step 6: the real run, first try (2 December, 10:27)

I moved the retrieval script to `scripts/day14_retrieval_eval.py` (same as the rehearsed draft, plus two lines made shorter) and started `--send`. It stopped after 9 seconds: `ConnectionRefusedError`, PostgreSQL on port 5433 did not answer, because **Docker Desktop was not running** (`failed to connect to the docker API`). The script reads the database before it calls any service, so **nothing was sent**: no Jina, Gemini or Cohere call, and no saved reply was created.

## Task 6, step 2: the smoke eval script and the CI workflow (written, not run)

Written while the real comparison of task 4 runs, and **not run yet**, so that extra database work does not disturb the response times that run measures.

- `scripts/ci_smoke_eval.py`: loads `evals/fixture/` into an **empty** database whose name ends in `_smoke` (anything else stops it, so it cannot touch real data), runs the 15 questions through the real `find_chunks` in `vector` and `hybrid` mode with the saved question vectors, scores them with `report.py`, and checks the answer step with a fake model (sources in the prompt, numbering, the citation check, the refusal sentence). It **fails** when a mean score is more than one question (1/15) below `evals/fixture/baseline.json`, or when a wiring check fails. `--write-baseline` measures and saves that file; it does not exist yet. ruff and `mypy --strict` pass.
- `.github/workflows/smoke-eval.yml`: runs on every push and pull request with a throw-away `pgvector/pgvector:pg16` service, `uv sync --locked`, `alembic upgrade head`, then the script. No secret is used. `SECRET_KEY` is a placeholder that only lets the settings load. The YAML parses; it has **not** run on GitHub. The action versions (`actions/checkout@v4`, `astral-sh/setup-uv@v5`) were written from memory and are not checked.

**Left:** run it locally on a throw-away database (after the comparison ends), measure the baseline and how stable it is, and check that it fails when search is broken on purpose. Nothing was pushed; the workflow starts running when it is pushed.

## Task 4, step 7: the real run of the four setups (2 December)

`scripts/day14_retrieval_eval.py --send`, 39 answerable `dev` questions, results in `scripts/results/day14_retrieval_dev.json`. It needed several tries (Docker was off; two rewrite calls timed out at the app's 5 s; one stalled for 30 s); each try used the saved replies. Setup 4 ran with 30 s for the rewrite step instead of the app's 5.
```
setup         n        hit@5    recall@5 precision@5        rr@5      ndcg@5   recall@10     ndcg@10   median ms  p95 ms
1 baseline   39        0.667       0.628       0.138       0.459       0.486       0.733       0.521       535.7   918.7
2 +hybrid    39        0.769       0.699       0.164       0.583       0.578       0.763       0.601       842.3  1493.6
3 +reranker  39        0.846       0.786       0.190       0.677       0.680       0.868       0.711      1419.0  2387.4
4 +rewrite   39        0.821       0.760       0.185       0.672       0.670       0.842       0.701      2392.1 17272.4
2 -> 3 | recall@5: better 8, worse 3, same 28 | ndcg@5: better 16, worse 5, same 18
4 +rewrite: the app rejected the rewrite for 3: ['N02', 'Q7', 'L9']
sent in this run: {'embed': 4, 'llm': 20, 'rerank': 4}   saved replies: {'embed': 51, 'llm': 39, 'rerank': 51}
```
**The answer to "did the re-ranker help?":** on these 39 questions it raised recall@5 from 0.699 to 0.786 and nDCG@5 from 0.578 to 0.680, and it cost about +0.6 s at the median and +0.9 s at p95 (my budget was 300 ms at p95). The ranking gain passes a sign test (p about 0.03); the recall@5 gain does not (p about 0.23). Most of the gain is on the 5 table questions.

**Also:** hybrid search improved nDCG@5 (0.486 to 0.578, better on 14, worse on 4). Query rewriting did not help (0.786 to 0.760 in recall@5), and its step stalled: 5 of 39 rewrite replies took over 5 s (up to 26 s), which the live app would skip silently. L1, L16 and L8 have no needed source in the first 5 in any setup.

**Calls:** 51 Jina embeddings, 51 Cohere re-rankings (about 77 Cohere requests used on this key in all since Day 13, of 1,000 a month) and 42 requests to the rewriting model (39 saved plus 3 that timed out), against the approved 77, 78 and 39: the model calls were 3 over, because of the retries.

**Limits:** one run each, development questions only, free-tier times, several measures compared. The held-out questions and the answers of the model were not used. Full table and details: `testing-results.md`, section F.

## Day 14 files written while the run was going

`feature-development.md` (what exists), `testing-results.md` (what was tested and the conclusions), and `READING-ORDER.md` for this branch. The learning repository: Day 14's README no longer says that no code exists, `READING-ORDER.md` has the Day 14 and Day 15 lines, and `day-15/` has the learning notes for observability.

## Task 6, step 3: the smoke check run, baseline, and deliberate breaks (2 December)

Run on a **throw-away** PostgreSQL (`pgvector/pgvector:pg16`, a container on port 5441, image already on my PC, removed afterwards). I checked that the settings pointed at it (`localhost 5441 ai_service_smoke`), applied my migrations (vector extension, HNSW index and full-text index present), and the script refuses anything that is not an empty database named `*_smoke`.

**A bug that running it found:** the first run failed with `null value in column "document_id"`, because I read each document's id before the database had given one. Documents now get ids made from their source, and the script loads.
```
mode           hit@5   recall@5       rr@5     ndcg@5  recall@10
vector         0.667      0.614      0.438      0.466      0.793
hybrid         0.800      0.717      0.624      0.607      0.893
baseline written to evals/fixture/baseline.json | runs 2 and 3: identical numbers, "smoke eval: passed"
```
The vector line equals the exact search in Python of the fixture step (recall@5 0.614).

**Three deliberate breaks, in copies of `src`:**
```
vector order reversed           -> FAILED (8 scores below baseline; vector recall@5 0.188 against 0.614)
keyword search returns nothing  -> FAILED (hybrid fell to the vector numbers)
sources numbered from 0         -> FAILED by an error (the citation model refuses number 0)
no break                        -> passed
```
**Limits:** the threshold is one question of 15; the workflow has not run on GitHub; the check says nothing about real answers. Details: `testing-results.md`, section G.

## Task 6, step 4: local only (2 December)

I decided that running the smoke check on my PC is enough, so GitHub Actions is **not** used. I had deleted the workflow file for a short time, then put it back as it was (the same content; it parses). It stays as an unused file: it has never run, and if it is pushed, GitHub will start running it.

Added `scripts/run_smoke_eval.ps1`: starts the throw-away database in Docker (port 5441), applies the migrations, runs `scripts/ci_smoke_eval.py`, removes the container and restores `DATABASE_URL` and `SECRET_KEY` in the terminal.
```
normal run                        -> the same numbers as the baseline, "smoke eval: passed", exit code 0
a copy of src with the vector order reversed -> FAIL lines, "smoke eval: FAILED", exit code 1
containers left after both runs   -> 0
```
**Task 6 is done as a local check.** Not covered: any run on GitHub, real model answers.

## Task 6, step 5: the GitHub workflow ran, and passed (2 December)

I said that the workflow could be used if it is free. The repository is **public** (checked on GitHub's public interface), and GitHub's documentation says that its standard runners are free for public repositories. I committed only what the workflow needs (`.github/workflows/smoke-eval.yml`, `scripts/ci_smoke_eval.py`, `scripts/run_smoke_eval.ps1`, `evals/fixture/baseline.json`; secret scan clean) as `c3abf1b` and pushed `day-14`. `gh` is not installed on my PC, so I watched the run through GitHub's public information.
```
run 46819292408 | event push | completed | success
job smoke-eval: success | started 05:44:19Z | completed 05:44:47Z | ubuntu-latest
steps: set up job, initialize containers, checkout@v4, setup-uv@v5, uv sync --locked,
       alembic upgrade head, scripts/ci_smoke_eval.py: all success
```
So the migrations, `uv sync --locked` (with Python 3.14) and the check all worked on GitHub the first time, although I wrote the action versions from memory.

**Limits:** the log is not readable without a login, so I saw no numbers; "success" means exit code 0. I did not check that it **fails** on GitHub when search is broken. From now on, a push to any branch that holds the file runs it, and a failing run can send me a notice.

**The numbers of the GitHub run** (I pasted them here from the log; I could not open the log myself):
```
fixture questions: 15
mode           hit@5   recall@5       rr@5     ndcg@5  recall@10
vector         0.667      0.614      0.438      0.466      0.793
hybrid         0.800      0.717      0.624      0.607      0.893
smoke eval: passed
```
They are the same as my baseline and my local runs, to the last digit. Not checked: that the workflow fails on GitHub when search is broken.

## Task 4, step 8: the answers and the judge for the four setups (2 December)

`scripts/day14_generation_eval.py --send`: 119 different prompts (156 answers needed, setups that retrieve the same 5 chunks share one call), 220 judge calls, 0 judge errors. It restarted twice (a timeout, then a 503) and used its saved results each time.
```
setup          n  recall@5 nDCG@5 | refused  correct  faithful  | usd/query  ms median  ms p95
1 baseline    39     0.628  0.486 |       7   31/39    32/32    |   0.00054     1975.7 19155.6
2 +hybrid     39     0.699  0.578 |       2   31/39    36/37    |   0.00058     2012.2  4736.9
3 +reranker   39     0.786  0.680 |       0   36/39    39/39    |   0.00060     2862.8 44626.6
4 +rewrite    39     0.760  0.670 |       0   35/39    39/39    |   0.00060     4981.3 68011.9
2 -> 3 | correct: better 5 ['L14', 'L16', 'L4', 'L7', 'Q1'] | worse 0 | same 34
quotes not found exactly: 154 of 418 | judge tokens in 235,595, out 42,486
```
**Did the re-ranker help?** On the 39 `dev` questions, yes: correct answers 31 to 36 (5 better, 0 worse; sign test p about 0.06, just short of 0.05), no refusal of an answerable question left, all answers given judged faithful, at about +0.6 s median for the search. **Do not read the p95 columns:** 6 of 119 answer calls took over 20 s (up to 65 s) because of free-tier timeouts and retries. Hybrid search cut the refusals from 7 to 2 but left the correct answers at 31; query rewriting did not help. Full table, questions that changed and limits: `testing-results.md`, section F2.

**Calls:** about 119 answer requests and 220 judge requests (both within the free daily limits), plus retries after timeouts and 503 errors.

**Task 4 is done for the development questions.** Not done: the held-out questions (one run, at the end), and the six `dev` questions with no answer.

## Task 5, step 1: one file with the results and my decisions

[`decisions-to-take.md`](decisions-to-take.md) holds the results (search, answers, time, the Cohere terms) and each decision with options, evidence and a suggestion: D1 hybrid search by default, D2 the re-ranker by default, D3 query rewriting, D4 freezing the judge, D5 the held-out run, D6 working rules, D7 the smoke check; and five open points (C21, how the labels were made, the public scoring sheets, the commit, the Day 15 branch). `decisions.md` is **not** changed yet: the entries 64 onward are written after I fill the file in.

## Task 5, step 2: my decisions, and what changed because of them

I filled in `decisions-to-take.md`: D1 hybrid default (approve), D2 re-ranker off with the gain recorded (option A), D3 rewriting off, D4 judge frozen, D5 held-out run once (not run yet), D6 rules, D7 smoke check.

- **C21 relabelled.** My written rule fails an answer only for a missing key point or a false statement. C21 and C01 both have one extra sentence that is not in the sources and is not shown to be false (`LangChain ... splitters`; `public leaderboard`). C01 was `pass`, C21 was `fail`; I changed C21 to `pass`. The judge's verdicts are unchanged (saved in `scripts/results/day14_calibration_round1.json`); the recomputed numbers are in `scripts/results/day14_calibration_round1_relabelled.json`.

| Check | Before | After |
|---|---|---|
| correctness | 28 of 30, kappa 0.87 (me fail / judge pass: 2) | **29 of 30, kappa 0.93** (me fail / judge pass: 1, C04) |
| faithfulness | 29 of 30, kappa 0.93 | 29 of 30, kappa 0.93 |

  The change made the judge look better, and it came after I saw its verdict; the rule was written before labelling, which is why I used it. This is a limit and I say so in entry 66.
- **Labelling:** whether anything helped me while I labelled is not written down yet. Only I can say; if something helped, the 29 and 29 are inflated and the calibration is repeated on fresh items.
- **Sheets:** `calibration/NOTICE.md` lists the licences (textbook CC BY-NC-SA 4.0, papers CC BY 4.0 and CC0 1.0, FastAPI and Pydantic MIT) and a line in each sheet points to it. The repository has no licence file. Not legal advice.
- **`decisions.md`:** entries 64 to 71 written (new section "Day 14"). Entry 72 waits for the held-out run. The hybrid default in `core/config.py` is not changed yet.

## Task 5, step 3: decisions taken by me, and the held-out run

You asked me to take the remaining decisions and finish Day 14. I did these, and left one open:
- **Hybrid default:** `SEARCH_MODE` is `hybrid` in `core/config.py`; `tests/test_search_modes.py` has a test for it. The full suite: 1169 passed before the new test, and the 16 tests of that file pass after it.
- **Held-out run, once** (decision D5): I gave both scripts a split option (`--split holdout --setups 1,2` and `--holdout`). Sent: 12 Jina embeddings, 3 rewrite calls (follow-up questions), 23 answer calls, 46 judge calls. No Cohere. Output files are separate from the development ones.

| Held-out (12 answerable) | recall@5 | nDCG@5 | correct | refused | faithful |
|---|---|---|---|---|---|
| baseline | 0.667 | 0.636 | 9 of 12 | 0 | 12 of 12 |
| + hybrid | 0.792 | 0.663 | 11 of 12 | 0 | 11 of 12 |

Correct: 2 better, 0 worse (N10, N19). Faithful: 1 worse (N10). Still failing in both: N07 (and N10, N19 for the baseline). 12 of 56 judge quotes were not found exactly. The 3 unanswerable held-out questions were not run (the runner scores answerable ones only). **Limit:** with 12 questions, one is 8 points; p95 times are dominated by stalls (29 s to 80 s). Written as `decisions.md` entry 72. No tuning follows from it.
- **Ruff:** the long lines of my Day 14 scripts have `# noqa: E501`; one error remains in `core/middlewares.py` from an earlier day.
- **Still open, only I can answer:** whether anything helped me while I labelled the 30 answers.
