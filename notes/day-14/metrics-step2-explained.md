# `new_spans`, hit@k, recall@k, precision@k, reciprocal rank (MRR)

Task 2, step 2. Read [`metrics-base-terms.md`](metrics-base-terms.md) first: it explains `Span`, `Chunk` and `covers`.

Search gives a **ranked list** of chunks. These functions say how good that list is.

| Function | The question it answers |
|---|---|
| `new_spans` | at each rank, how much **new** needed text arrived? (the helper) |
| `hit_at_k` | did **anything** needed arrive? |
| `recall_at_k` | **how much** of what I need arrived? |
| `precision_at_k` | **how much of the list** was useful? |
| `reciprocal_rank` | **how high** is the first useful result? |

**k** means "look only at the first k results". My app returns 5 by default.

## The example I use
A question needs **3 facts** (3 spans):

1. Bananas are yellow.
2. Limes are green.
3. Plums are purple.

Search returned 5 chunks:

| Rank | Chunk text | Useful? |
|---|---|---|
| 1 | Cars have four wheels. | no |
| 2 | Bananas are yellow. | **yes**, fact 1 |
| 3 | Again: Bananas are yellow. | no, a **repeat** |
| 4 | Limes are green. | **yes**, fact 2 |
| 5 | The sky is blue. | no |

Fact 3 never arrived.

## 1. `new_spans`: the helper
```python
def new_spans(chunks, spans, k) -> list[int]:
    ...
    found: set[int] = set()
    counts: list[int] = []
    for chunk in chunks[:k]:
        fresh = {i for i, span in enumerate(spans) if i not in found and covers(chunk, span)}
        found |= fresh
        counts.append(len(fresh))
    return counts
```
It walks down the list and counts, for each result, the facts that **no higher result** brought.

```
new_spans = [0, 1, 0, 1, 0]
```
- `chunks[:k]`: only the first k results.
- `found`: the facts I already have. It keeps their **positions** in the list of spans.
- `fresh`: the facts this chunk brings for the first time.
- `found |= fresh`: add the new ones to `found`.

**Rank 3 gets 0** although its text is correct, because rank 2 already brought that fact. Without this rule, the same fact would be counted twice, and recall could even go above 1.

One chunk can bring **more than one** fact; then its number is 2 or more.

It also stops on two wrong inputs:
- `k` smaller than 1;
- **no spans.** A question with no answer in the documents has nothing to find, so a retrieval score has no meaning. Giving it 0 would pull the average down for no reason. I will check those questions by their **refusal**.
```
ValueError: a question without spans has no retrieval score
```

All four metrics below use this list.

## 2. `hit_at_k`: did anything arrive?
```python
return float(any(new_spans(chunks, spans, k)))
```
`any` is true if **one** number in the list is not 0. The result is `1.0` or `0.0`.

```
hit@1 = 0.0    (rank 1 is about cars)
hit@3 = 1.0
hit@5 = 1.0
```
**Its weakness:** 1 fact of 3 and 3 facts of 3 both give 1.0.

## 3. `recall_at_k`: how much of the need arrived?
```
recall = new facts found in the first k  /  all facts needed
```
```
recall@1 = 0 / 3 = 0.0
recall@3 = 1 / 3 = 0.3333
recall@5 = 2 / 3 = 0.6667
```
Recall **cannot go down** when k grows, because a longer list never loses a fact.

**Its weakness:** it does not care **where** the facts are, or how much noise came with them.

## 4. `precision_at_k`: how much of the list was useful?
```
precision = useful results in the first k  /  k
```
A result is **useful** if its number in `new_spans` is more than 0.
```
precision@1 = 0 / 1 = 0.0
precision@3 = 1 / 3 = 0.3333
precision@5 = 2 / 5 = 0.4
```
Three things to remember:
- It counts **results**, not facts. A chunk with 2 new facts is still **one** useful result.
- A **repeat** is not useful here. This is my choice; another definition could count it.
- It always divides by **k**, even if search returned fewer results. With only 2 results, both useful, precision@5 is `2 / 5 = 0.4`, not 1.0.

**A limit:** if only one chunk can be useful, precision@5 can be **at most 0.2**, even with perfect search. So I use it to compare two setups, not as a mark out of 100.

## 5. `reciprocal_rank`: how high is the first useful result?
```
reciprocal rank = 1 / rank of the first useful result      (0 if there is none in the first k)
```
| First useful result at rank | Score |
|---|---|
| 1 | 1.0 |
| 2 | 0.5 |
| 3 | 0.3333 |
| 5 | 0.2 |
| none | 0.0 |

In my example the first useful result is at rank 2:
```
reciprocal rank@1 = 0.0
reciprocal rank@3 = 0.5
reciprocal rank@5 = 0.5
```
In the code, `enumerate(..., start=1)` makes the ranks start at **1**, not 0.

### MRR
**MRR = Mean Reciprocal Rank:** the **average** of the reciprocal rank over many questions.
```
question A: first useful at rank 1  ->  1.0
question B: first useful at rank 2  ->  0.5
question C: nothing useful          ->  0.0

MRR = (1.0 + 0.5 + 0.0) / 3 = 0.5
```
My function gives the score for **one** question. The average will be made later, by the code that runs all the questions.

**Its weakness:** it looks only at the **first** useful result. It cannot tell if the other facts are at rank 2 or missing.

## All together: the same facts, a better order
I move the two useful chunks to the top:

| | Order A (above) | Order B (useful ones first) |
|---|---|---|
| `new_spans` | `[0, 1, 0, 1, 0]` | `[1, 1, 0, 0, 0]` |
| hit@5 | 1.0 | 1.0 |
| recall@5 | 0.6667 | 0.6667 |
| precision@5 | 0.4 | 0.4 |
| reciprocal rank@5 | **0.5** | **1.0** |

Order B is better, but **hit, recall and precision do not change**, because the same facts are inside the top 5. Reciprocal rank sees the change, but only for the **first** useful result. **nDCG** (not built yet) looks at the position of every useful result.

## Which number tells me what
| If I see | It may mean |
|---|---|
| low recall@5, high recall@50 | the text is found but ranked too low: a re-ranker may help |
| low recall even at @50 | search does not find the text: a re-ranker cannot help |
| high recall, low MRR | the text arrives, but not at the top |
| low precision, high recall | the answer is there with much noise around it |

These are hints. I still read the missed questions to know the reason.

## Quick check
- Why does the repeat at rank 3 count as 0?
- A question needs 4 facts and the top 5 bring 1. What are hit@5 and recall@5?
- Search returns 3 results, all useful, and k = 5. What is precision@5?
- Two lists have the same recall@5. How can their reciprocal rank be different?
- Why is a question with no answer left out of these scores?

*The numbers in this note are from running my step 2 code on this example.*
