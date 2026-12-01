# Golden dataset, review batch 2: categories and key points

**State: reviewed. I approved both, with no changes** (1 December 2026). The 20 earlier questions are in `evals/golden.jsonl`. Their questions, expected answers and quotes are copied from the old files without changes. Two things were **new** and needed my check: the categories and the key points of X1 to X5.

Under **My decision** I write `approve` or the changes.

## 1. Categories
| Category | Rule |
|---|---|
| `table` | the source text is rows of a table |
| `multi_chunk` | not a table, and no single chunk holds all the quotes |
| `lookup` | one chunk holds all the quotes |
| `exact_id` | the question turns on an exact name, code or setting |
| `unanswerable` | the documents do not answer it |

The language (`en`, `hi`, `hinglish`) is a separate field, not a category. "One chunk" and "more than one" are counted on **today's chunks** of `Day 11 Corpus`; another chunking could change it.

| Id | Category | Chunks needed for all quotes | About |
|---|---|---|---|
| Q1 | table | 3 | FastAPI metadata fields |
| Q2 | table | 3 | the Pydantic migration table |
| Q3 | lookup | 1 | the order of two routes |
| Q4 | lookup | 1 | the arguments of `add_task()` |
| Q5 | multi_chunk | 2 | `yield` in a dependency |
| Q6 | multi_chunk | 2 | strict mode, one call and one field |
| Q7 | lookup | 1 | the chunk size study |
| Q8 | table | 1 | a table in an arXiv paper |
| Q9 | lookup | 1 | the steps of heterogeneous catalysis |
| Q10 | lookup | 1 | a half-life question in Hindi |
| X1 to X5 | exact_id | | Day 13's exact-name questions |
| U1 to U5 | unanswerable | | Day 12's questions with no answer |

Q1 and Q2 are also multi-chunk questions. A question has **one** category here, and I chose `table` for them.

**My decision:** approve

## 2. New key points for X1 to X5
Day 13 saved an expected answer but no key points. These are drafted from those answers.

| Id | Question | Expected answer (from Day 13) | New key points |
|---|---|---|---|
| X1 | What does the Pydantic error class-not-fully-defined mean? | A type referenced in an annotation of a Pydantic-validated type (such as a BaseModel subclass or a Pydantic dataclass) is not defined. | a type used in an annotation is not defined |
| X2 | What is the default value of validate_by_name in Pydantic's ConfigDict? | False. | False |
| X3 | Which form fields does OAuth2PasswordRequestForm declare? | username, password, and the optional scope, grant_type, client_id and client_secret. | username; password; optional: scope, grant_type, client_id, client_secret |
| X4 | How many layers and what vector size does granite-encoder-small-multilingual have? | 12 layers and a vector size of 384. | 12 layers; vector size 384 |
| X5 | What does the Henderson-Hasselbalch equation relate? | The pH, the ionization constant of the weak acid (as pKa), and the concentrations of the weak conjugate acid-base pair in a buffered solution. | pH; the ionization constant of the weak acid (pKa); the concentrations of the weak conjugate acid-base pair |

**My decision:** approve

## Things to know
- U1 to U5 keep the absence checks of Day 12. I did not run them again today.
- The two answerable "control" questions of Day 12 are not added.
- Some quotes are short table rows. The same row can be in two overlapping chunks (Q1 and Q2 have such rows). Task 2 must count such a quote **once**, not once for each chunk.
