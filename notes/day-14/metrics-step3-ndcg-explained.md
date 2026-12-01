# `best_useful_results`, `dcg`, `ndcg_at_k`

Task 2, step 3. Read [`metrics-step2-explained.md`](metrics-step2-explained.md) first.

## Why one more metric
These two lists find the **same** facts. A good search should score higher for **B**.

| Rank | List A | List B |
|---|---|---|
| 1 | noise | **fact 1** |
| 2 | **fact 1** | **fact 2** |
| 3 | fact 1 again | noise |
| 4 | **fact 2** | noise |
| 5 | noise | noise |

The question needs 3 facts. Recall is 0.6667 for **both**. Reciprocal rank looks only at the **first** useful result. **nDCG** looks at the place of **every** useful result.

In one line: **nDCG = how good my order is, compared with the best order possible.** 1.0 is the best, 0 means nothing useful.

## 1. `dcg`: lower places count for less
```python
def dcg(gains):
    return sum(gain / math.log2(rank + 1) for rank, gain in enumerate(gains, start=1))
```
- **gain** is 1 for a useful result (it brings a new fact) and 0 for any other. A repeat gets 0.
- Each gain is **divided** by `log2(rank + 1)`, so the same result is worth less when it is lower.

| Rank | A useful result is worth |
|---|---|
| 1 | 1.0 |
| 2 | 0.6309 |
| 3 | 0.5 |
| 4 | 0.4307 |
| 5 | 0.3869 |

```
List A, gains [0, 1, 0, 1, 0]:  0.6309 + 0.4307 = 1.0616
List B, gains [1, 1, 0, 0, 0]:  1.0    + 0.6309 = 1.6309
```
**DCG** means Discounted Cumulative Gain: gains, made smaller by place, added up.

DCG alone is hard to read: is 1.6 good? So I compare it with the best possible DCG.

## 2. `ndcg_at_k`: compare with the best
```
nDCG = DCG of my list / DCG of the ideal list
```
If three results can be useful, the ideal list has them at ranks 1, 2, 3:
```
ideal = 1.0 + 0.6309 + 0.5 = 2.1309
nDCG of A = 1.0616 / 2.1309 = 0.4982
nDCG of B = 1.6309 / 2.1309 = 0.7654
```
| | List A | List B | Perfect list |
|---|---|---|---|
| gains | `[0,1,0,1,0]` | `[1,1,0,0,0]` | `[1,1,1,0,0]` |
| recall@5 | 0.6667 | 0.6667 | 1.0 |
| **nDCG@5** | **0.4982** | **0.7654** | **1.0** |

## 3. `best_useful_results`: how long is the ideal list's useful part?
This is the part that I decided myself.

**The question:** in one list of k chunks **from my corpus**, how many results could each bring something new?

**Why I need it.** Suppose all 3 facts sit in **one chunk**. The most any search can do is put that chunk at rank 1. Only **one** result can be useful.

| Ideal list built from | nDCG of "that chunk at rank 1" |
|---|---|
| the number of facts (3 useful places) | 0.4693, although search did its best |
| **what the chunks allow** (1 useful place) | **1.0** |

On my questions, the first way made 8 of 18 questions unable to reach 1.00 (measured when the dataset had 18 answerable questions). So I use the second way.

With the same chunk at rank **2**, nDCG is 0.6309: the order still counts.

### How the code finds it
1. For every chunk of the corpus, note **which facts** it holds.
2. Try the possible **orders**, taking a chunk only if it brings a new fact, up to k places.
3. Keep the **longest** run.

`@cache` remembers results that were already worked out, so the same situation is not searched twice.

It **stops with an error** if a fact is in **no** chunk of the corpus. Then the dataset and the corpus do not fit, and any score would be wrong.

### Why not "take the biggest chunk first"?
Facts A and B, and three chunks: `A B`, `A`, `B`.

Taking the biggest first gives an ideal with **one** useful place. But a search that returns `A` and `B` has **two** useful results: its nDCG would be **1.63**. A score above 1 is impossible, so that way is wrong. My function tries the orders and answers **2**.

## 4. The checks inside `ndcg_at_k`
| It stops when | Because |
|---|---|
| `best_useful` is below 1, above k or above the number of facts | such an ideal cannot exist |
| my list has **more** useful results than `best_useful` | the corpus used for the ideal is not the one searched |

## 5. A limit I must remember
When **both** ways exist (one chunk with everything, and three single chunks):
```
only the all-in-one chunk at rank 1:  nDCG 0.4693   recall 1.0
the three single chunks:              nDCG 1.0
```
The all-in-one chunk has **everything**, yet its nDCG is low. So I **always read nDCG together with recall**.

Also: the ideal depends on how the documents are split. **nDCG values from two different chunkings must not be compared.**

## The five metrics together
| Metric | Question it answers |
|---|---|
| hit@k | did anything needed arrive? |
| recall@k | how much of what I need arrived? |
| precision@k | how much of the list was useful? |
| reciprocal rank (MRR is its average) | how high is the first useful result? |
| **nDCG@k** | are **all** the useful results near the top, compared with the best possible? |

## Quick check
- Why do lists A and B have the same recall but different nDCG?
- What does a useful result at rank 3 add to DCG?
- All facts are in one chunk, and it is at rank 1. What is nDCG, and why?
- When can nDCG be low although recall is 1.0?
- Why does the function stop when a fact is in no chunk?

*The numbers in the examples are from running my step 3 code.*
