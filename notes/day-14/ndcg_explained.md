# nDCG Explained

**nDCG** stands for **Normalized Discounted Cumulative Gain**. It is a score that measures how good a ranked list of results is, such as search results or recommendations.

## The Basic Idea

Imagine you search "best pizza near me" and get 5 results. Some are great, some are mediocre. nDCG answers one question:

> *Did the best results show up near the top?*

A great result at position 1 is worth much more than the same result at position 5, because people rarely scroll far.

## Step 1: Gain (Relevance)

Each result gets a relevance score, usually given by human judges:

| Score | Meaning    |
|-------|------------|
| 3     | Perfect    |
| 2     | Good       |
| 1     | Okay       |
| 0     | Irrelevant |

## Step 2: Cumulative Gain (CG)

Add up the relevance scores. If your 5 results have scores `3, 2, 0, 1, 3`:

```
CG = 3 + 2 + 0 + 1 + 3 = 9
```

**Problem:** this ignores order. The list `0, 1, 2, 3, 3` gives the same total, even though it is a much worse ranking.

## Step 3: Discounted Cumulative Gain (DCG)

Penalize results the lower they appear. Each score is divided by a factor that grows with position:

```
DCG = Σ relevance_i / log2(i + 1)
```

For `3, 2, 0, 1, 3`:

| Position | Relevance | Calculation       | Value |
|----------|-----------|-------------------|-------|
| 1        | 3         | 3 / log2(2) = 3 / 1     | 3.00 |
| 2        | 2         | 2 / log2(3) = 2 / 1.585 | 1.26 |
| 3        | 0         | 0 / log2(4)             | 0.00 |
| 4        | 1         | 1 / log2(5) = 1 / 2.32  | 0.43 |
| 5        | 3         | 3 / log2(6) = 3 / 2.585 | 1.16 |

**DCG ≈ 5.85**

## Step 4: Normalize (nDCG)

DCG values are hard to compare across queries (one query may have many great results available, another may not). So we divide by the **Ideal DCG (IDCG)**, the DCG of the perfectly sorted list.

Ideal order of the same results: `3, 3, 2, 1, 0`

```
IDCG = 3/1 + 3/1.585 + 2/2 + 1/2.32 + 0
     = 3 + 1.89 + 1 + 0.43 + 0
     = 6.32
```

```
nDCG = DCG / IDCG = 5.85 / 6.32 ≈ 0.93
```

## How to Read the Score

- **1.0**: perfect ranking
- **Closer to 0**: worse ranking
- Always between 0 and 1, so you can compare across queries and systems

## What Does `nDCG@10` Mean?

The `@10` is a **cutoff**. It means: calculate nDCG using only the **top 10 results** and ignore everything after that.

### Why use a cutoff?

- Most people only look at the first page of results.
- It is faster to compute.
- It allows fair comparison: "Which system gives better top-10 results?"

### Example

Say a search returns 100 results. For nDCG@10:

1. Take only positions 1 to 10.
2. Calculate DCG for those 10.
3. Divide by the ideal DCG for the best possible top 10.

### Common variants

| Metric   | Looks at        |
|----------|-----------------|
| nDCG@1   | First result only |
| nDCG@5   | Top 5 results   |
| nDCG@10  | Top 10 results  |
| nDCG@20  | Top 20 results  |

In the example above we used 5 results, so that was technically **nDCG@5**.

## Where nDCG Is Used

- Search engines
- Recommender systems (Netflix, Spotify, e-commerce)
- Machine learning ranking models
