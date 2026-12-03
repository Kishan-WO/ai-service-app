# Full-Text Search Guide: tsvector, ts_rank, GIN, BM25 and rank-bm25

These five terms are often mentioned together, but they are **not alternatives to each other**. They live at different layers of a search system. The biggest source of confusion is thinking you must "choose one". You usually combine several.

## 1. The Big Picture

A search system has four jobs:

| Job | What it does | Tool from this guide |
|-----|--------------|----------------------|
| **Represent** text | Turn raw text into searchable tokens | `tsvector` |
| **Find** candidates fast | Quickly locate documents containing the query terms | `GIN index` |
| **Score** candidates | Decide which matches are most relevant | `ts_rank` / `ts_rank_cd` / `BM25` |
| **Implement** the scoring outside the DB | Rank documents in Python code | `rank-bm25` |

In one sentence each:

- **tsvector**: a PostgreSQL *data type* that stores a document as a sorted list of normalized words (lexemes).
- **GIN index**: a PostgreSQL *index type* that makes searching tsvector columns fast.
- **ts_rank**: a PostgreSQL *function* that gives a relevance score to a match.
- **BM25**: a *ranking algorithm (formula)* used by most modern search engines.
- **rank-bm25**: a *Python library* that implements BM25 (and variants) in memory.

```
Raw text
   │  to_tsvector()
   ▼
tsvector  ──(indexed by)──►  GIN index   ──►  fast candidate lookup
   │
   ▼
Candidates  ──►  ts_rank / ts_rank_cd  (built in Postgres)
            ──►  BM25                  (extension, or Python via rank-bm25)
   │
   ▼
Ranked results
```

## 2. tsvector

### What it is

`tsvector` is a PostgreSQL data type that holds a preprocessed document. Postgres does the following when you call `to_tsvector`:

1. **Tokenizes** the text into words.
2. **Removes stop words** (like "the", "a", "is").
3. **Stems** words to a root form (running → run).
4. **Stores positions** of each word.

```sql
SELECT to_tsvector('english', 'The quick brown foxes were running quickly');
```

Result (roughly):

```
'brown':3 'fox':4 'quick':2,7 'run':6
```

Notice: "The" and "were" were dropped, "foxes" became "fox", and "quick" appears at positions 2 and 7 (since "quickly" stems to "quick").

### tsquery: the other half

You search a tsvector using a `tsquery`:

```sql
SELECT to_tsvector('english', 'The quick brown foxes')
       @@ to_tsquery('english', 'fox & quick');
-- true
```

Operators in a tsquery: `&` (AND), `|` (OR), `!` (NOT), `<->` (followed by, for phrases). Friendlier parsers also exist: `plainto_tsquery`, `phraseto_tsquery`, and `websearch_to_tsquery` (supports Google-like syntax).

### Typical setup

Store the tsvector in a generated column so it stays in sync:

```sql
CREATE TABLE articles (
  id     bigserial PRIMARY KEY,
  title  text,
  body   text,
  search tsvector GENERATED ALWAYS AS (
           setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
           setweight(to_tsvector('english', coalesce(body,  '')), 'B')
         ) STORED
);
```

`setweight` labels words with importance (A highest, D lowest). Here, a title match counts more than a body match.

### Key takeaway

tsvector is **only a storage format**. By itself it does not make search fast and does not rank anything.

## 3. tsvector and tsquery: Syntax Reference

A quick reference for the functions and operators you will use most often.

### tsvector syntax

**Create one from text**

```sql
to_tsvector([config,] text)

SELECT to_tsvector('english', 'The quick brown fox');
-- 'brown':3 'fox':4 'quick':2
```

Always pass the config (`'english'`). Without it, Postgres uses the database default, which can differ between servers and break your index.

**Literal form.** A tsvector is written as `'lexeme':positions`, with an optional weight letter:

```sql
SELECT 'fox:4A quick:2B'::tsvector;
```

Writing the literal directly skips stemming and stop-word removal.

**Common functions and operators**

| Syntax | What it does |
|--------|--------------|
| `setweight(tsv, 'A')` | Label every word with weight A, B, C or D |
| `tsv1 \|\| tsv2` | Concatenate two tsvectors (positions are shifted) |
| `strip(tsv)` | Remove position and weight info (smaller, but breaks `ts_rank_cd` and phrase search) |
| `length(tsv)` | Number of lexemes |
| `ts_delete(tsv, 'word')` | Remove a lexeme |
| `ts_filter(tsv, '{a,b}')` | Keep only lexemes with those weights |
| `tsvector_to_array(tsv)` | Convert to a text array |
| `array_to_tsvector(arr)` | Convert a text array to a tsvector |
| `unnest(tsv)` | Expand into rows of lexeme, positions and weights |

**Weighted multi-column example**

```sql
setweight(to_tsvector('english', title), 'A') ||
setweight(to_tsvector('english', body),  'B')
```

### tsquery syntax

**Four ways to build a query**

| Function | Behavior | Example input | Result |
|----------|----------|---------------|--------|
| `to_tsquery` | You write the operators yourself; **errors on bad syntax** | `'quick & fox'` | `'quick' & 'fox'` |
| `plainto_tsquery` | Plain text, all words joined with AND | `'quick fox'` | `'quick' & 'fox'` |
| `phraseto_tsquery` | Plain text, words must be adjacent | `'quick fox'` | `'quick' <-> 'fox'` |
| `websearch_to_tsquery` | Google-like syntax, **never errors** | `'"quick fox" -dog'` | `'quick' <-> 'fox' & !'dog'` |

For user-typed search boxes, `websearch_to_tsquery` is usually the safest choice.

**Operators (used in `to_tsquery`)**

| Operator | Meaning | Example |
|----------|---------|---------|
| `&` | AND | `fox & quick` |
| `\|` | OR | `fox \| dog` |
| `!` | NOT | `fox & !dog` |
| `<->` | Followed immediately by | `quick <-> fox` |
| `<N>` | Followed by within N words | `quick <3> fox` |
| `( )` | Grouping | `(fox \| dog) & quick` |
| `:*` | Prefix match | `fox:*` matches fox, foxes, foxhound |
| `:A` | Match only words with weight A | `fox:A` |

Prefix and weight can be combined: `fox:*A`.

**websearch_to_tsquery syntax**

| You type | Meaning |
|----------|---------|
| `quick fox` | AND |
| `"quick fox"` | Phrase |
| `quick or fox` | OR |
| `-dog` | NOT |

**The match operator**

```sql
tsvector @@ tsquery      -- true or false

SELECT to_tsvector('english', 'The quick brown fox')
       @@ to_tsquery('english', 'quick & fox');
-- true
```

`tsquery @@ tsvector` also works (order does not matter).

**Other tsquery helpers**

| Syntax | What it does |
|--------|--------------|
| `q1 && q2` / `q1 \|\| q2` / `!! q` | Combine or negate queries |
| `tsquery_phrase(q1, q2, N)` | Build a phrase query |
| `numnode(q)` | Count nodes in the query |
| `querytree(q)` | Show the part usable by an index |
| `ts_rewrite(q, old, new)` | Substitute terms (basic synonyms) |
| `q1 @> q2` | Does q1 contain q2? |

### Highlighting matches: ts_headline

`ts_headline` highlights matches in the original text for display:

```sql
SELECT ts_headline('english', body, query,
       'StartSel=<b>, StopSel=</b>, MaxWords=30')
FROM articles, websearch_to_tsquery('english', 'quick fox') query;
```

### Typical full pattern

```sql
SELECT id, title, ts_rank(search, q) AS score
FROM articles, websearch_to_tsquery('english', 'quick "brown fox" -dog') q
WHERE search @@ q
ORDER BY score DESC
LIMIT 10;
```

## 4. GIN Index

### What it is

GIN stands for **Generalized Inverted Index**. It works like the index at the back of a book: for each word, it stores the list of documents (rows) that contain it.

```
'fox'   → rows 3, 17, 42
'quick' → rows 3, 8, 42, 90
'run'   → rows 8, 42
```

To find `fox & quick`, Postgres looks up both lists and intersects them: rows 3 and 42. No need to scan the whole table.

### Creating one

```sql
CREATE INDEX articles_search_idx ON articles USING GIN (search);
```

Now this query uses the index:

```sql
SELECT id, title
FROM articles
WHERE search @@ websearch_to_tsquery('english', 'quick fox');
```

### GIN vs GiST

Postgres offers two index types for full-text search:

| | GIN | GiST |
|---|-----|------|
| Search speed | **Faster** | Slower (lossy, rechecks rows) |
| Index size | Larger | Smaller |
| Build time | Slower | Faster |
| Update cost | Higher | Lower |
| Best for | Mostly-read data, large text collections | Heavy writes, small collections |

For most search use cases, **GIN is the default choice**.

### Things to know

- **Writes are more expensive.** GIN uses a "pending list" (`fastupdate`) to batch inserts, which speeds up writes but can slow reads until it is flushed.
- **GIN does not help ranking.** It only speeds up the *matching* step (`@@`). Ranking is computed afterwards on the matching rows.
- **Position info is not in the index.** For phrase queries or `ts_rank_cd`, Postgres rechecks the actual tsvector of candidate rows.

### Key takeaway

GIN answers: *"Which documents match?"* It does not answer: *"Which match is best?"*

## 5. ts_rank and ts_rank_cd

### What they are

Built-in PostgreSQL functions that give a **relevance score** to a tsvector/tsquery match.

```sql
SELECT id, title,
       ts_rank(search, query) AS score
FROM articles,
     websearch_to_tsquery('english', 'quick fox') AS query
WHERE search @@ query
ORDER BY score DESC
LIMIT 10;
```

### ts_rank: frequency based

Scores a document based on **how often** the query terms appear, with optional weights (A/B/C/D labels) and length normalization.

### ts_rank_cd: cover density

"CD" means **cover density**. It also considers **how close together** the query terms are. Documents where terms appear near each other score higher. It needs position info in the tsvector (so it fails to give useful scores if you stripped positions).

### Weights

By default, labels D, C, B, A are weighted `{0.1, 0.2, 0.4, 1.0}`. You can override them:

```sql
ts_rank('{0.1, 0.2, 0.5, 1.0}', search, query)
```

### Normalization option

An optional integer flag controls length normalization. Examples of flags: `0` (ignore length), `1` (divide by 1 + log of length), `2` (divide by length), `32` (rescale to 0..1). Flags can be combined with `|`.

```sql
ts_rank(search, query, 1 | 32)
```

### Important limitations

- **No global statistics.** ts_rank does not know how rare a word is across the whole collection. There is **no IDF** (inverse document frequency) component. A match on "database" (common) counts the same as a match on "sharding" (rare), apart from your manual weights.
- **Cannot use an index.** The score must be computed for every matching row, then sorted. On queries matching hundreds of thousands of rows, this becomes slow.
- **Basic length handling.** Normalization options exist but are fairly crude compared to BM25's.

### Key takeaway

ts_rank is a **simple, built-in, "good enough" ranker**. It is great for getting started, but not state-of-the-art for relevance.

## 6. BM25

### What it is

BM25 (Best Matching 25) is a **ranking function** from the probabilistic information retrieval family. It is the default scoring algorithm in Lucene, Elasticsearch, OpenSearch and Solr, and a standard baseline in search research.

### The formula

For a query Q with terms q₁ … qₙ and a document D:

```
score(D, Q) = Σ  IDF(qᵢ) × [ f(qᵢ, D) × (k1 + 1) ] / [ f(qᵢ, D) + k1 × (1 − b + b × |D| / avgdl) ]
```

Where:

| Symbol | Meaning |
|--------|---------|
| `f(qᵢ, D)` | How many times term qᵢ appears in document D (term frequency) |
| `\|D\|` | Length of document D |
| `avgdl` | Average document length in the collection |
| `k1` | Controls **term frequency saturation** (typical: 1.2 to 2.0) |
| `b` | Controls **length normalization** (typical: 0.75; 0 = none, 1 = full) |
| `IDF(qᵢ)` | How rare the term is across the collection |

A commonly used IDF form:

```
IDF(q) = ln( (N − n(q) + 0.5) / (n(q) + 0.5) + 1 )
```

where `N` is the number of documents and `n(q)` is the number of documents containing q.

### The three ideas that make BM25 good

1. **IDF: rare words matter more.** Matching "sharding" is worth far more than matching "database".
2. **Term frequency saturation.** The 1st occurrence of a word adds a lot; the 10th adds little; the 50th adds almost nothing. This stops keyword stuffing from dominating. Controlled by `k1`.
3. **Length normalization.** A word appearing 3 times in a 50-word document is a stronger signal than 3 times in a 5,000-word document. Controlled by `b`.

### BM25 vs ts_rank

| | ts_rank | BM25 |
|---|---------|------|
| Uses IDF (rarity of term) | No | **Yes** |
| Term frequency saturation | Limited | **Yes (k1)** |
| Length normalization | Basic flags | **Tunable (b), relative to avg length** |
| Needs collection-wide stats | No | **Yes** |
| Built into PostgreSQL | **Yes** | No (needs extension or external code) |
| Relevance quality | Decent | **Generally better** |

### BM25 and PostgreSQL

PostgreSQL has **no native BM25**. Options include:

- Extensions that add BM25 indexing and scoring (for example, ParadeDB's `pg_search`).
- Computing BM25 yourself in SQL using word statistics (possible but cumbersome).
- Using ts_rank in Postgres for candidate retrieval, then re-ranking with BM25 in application code.
- Using a dedicated search engine (Elasticsearch, OpenSearch, Tantivy, etc.).

Check the current docs of any extension you consider, since features change quickly.

### Key takeaway

BM25 is an **algorithm**, not a product. It tells you *how to score*, not *where to run it*.

## 7. rank-bm25 (Python library)

### What it is

`rank-bm25` is a lightweight Python package that implements several BM25 variants **in memory**. Install with `pip install rank-bm25`, import as `rank_bm25`.

### Variants included

- `BM25Okapi`: the standard BM25 (most commonly used)
- `BM25L`: a variant addressing over-penalizing of long documents
- `BM25Plus`: a variant adding a lower bound to term contributions

### Example

```python
from rank_bm25 import BM25Okapi

corpus = [
    "the quick brown fox jumps over the lazy dog",
    "postgres full text search uses tsvector and gin",
    "bm25 is a ranking function used by search engines",
    "foxes are quick and clever animals",
]

# YOU must tokenize. The library does not do it for you.
tokenized_corpus = [doc.lower().split() for doc in corpus]

bm25 = BM25Okapi(tokenized_corpus, k1=1.5, b=0.75)

query = "quick fox".lower().split()

scores = bm25.get_scores(query)          # score for every document
top_docs = bm25.get_top_n(query, corpus, n=2)

print(scores)
print(top_docs)
```

### What the library does and does not do

| Does | Does not |
|------|----------|
| Computes BM25 scores | Tokenize, stem, or remove stop words (you do this) |
| Computes IDF and average length from your corpus | Store anything on disk or persist an index |
| Returns scores for all docs or top N | Scale to millions of documents (it scores every document per query) |
| Supports `k1`, `b` tuning | Update incrementally (you rebuild when the corpus changes) |

### When to use it

- Prototyping and learning
- Small to medium corpora (thousands to low hundreds of thousands of documents)
- Re-ranking a short list of candidates (for example, the top 100 from Postgres)
- Offline experiments and evaluation (pairs nicely with **nDCG**)

### When not to use it

- Large production corpora with low-latency needs
- Data that changes constantly
- When you need filtering, faceting, or persistence (use a search engine or DB extension)

### Key takeaway

rank-bm25 is a **convenient Python implementation of the BM25 formula**, great for experiments and small-scale use, not a database or search server.

## 8. tsvector vs pgvector

The names look similar, but they solve **different problems**. One matches **words**; the other matches **meaning**.

### What pgvector is

`pgvector` is a PostgreSQL **extension** that adds a `vector` data type for storing **embeddings**: lists of numbers (for example, 384 or 1536 floats) produced by a machine learning model. Texts with similar meaning get vectors that are close together in space.

```sql
CREATE EXTENSION vector;

CREATE TABLE articles (
  id        bigserial PRIMARY KEY,
  body      text,
  embedding vector(384)   -- produced by an embedding model, not by Postgres
);
```

You search by **distance** between vectors:

```sql
SELECT id, body
FROM articles
ORDER BY embedding <=> '[0.12, -0.03, ...]'   -- cosine distance to the query vector
LIMIT 10;
```

Common distance operators:

| Operator | Distance |
|----------|----------|
| `<->` | Euclidean (L2) |
| `<=>` | Cosine distance |
| `<#>` | Negative inner product |
| `<+>` | L1 (Manhattan) |

### Indexes for pgvector

pgvector does **not** use GIN. It uses **approximate nearest neighbor (ANN)** indexes:

| Index | Idea | Trade-off |
|-------|------|-----------|
| **HNSW** | Layered graph of neighbors | Better speed/recall, larger and slower to build |
| **IVFFlat** | Clusters vectors, searches nearest clusters | Smaller and faster to build, needs data before building, usually lower recall |

```sql
CREATE INDEX ON articles USING hnsw (embedding vector_cosine_ops);
```

ANN indexes trade a little accuracy for a lot of speed, so results are *approximately* the nearest neighbors, not guaranteed exact.

### Side-by-side

| | tsvector | pgvector (`vector`) |
|---|----------|---------------------|
| **Part of** | Core PostgreSQL | Extension (`CREATE EXTENSION vector`) |
| **Stores** | Normalized words (lexemes) with positions | Embedding: array of floats |
| **Created by** | `to_tsvector()` (built in, rule-based) | An external embedding model (you generate it) |
| **Matches by** | **Exact words** (after stemming) | **Meaning / similarity** |
| **Query type** | `tsquery` with `@@` | Query vector with distance operators |
| **Index** | GIN (or GiST) | HNSW or IVFFlat |
| **Result type** | Match yes/no, then ranked by ts_rank | Ranked by distance, always returns nearest items |
| **Handles synonyms?** | No ("car" does not match "automobile") | **Yes** (similar meaning gives close vectors) |
| **Handles exact terms, IDs, names?** | **Yes, very well** | Weak (rare terms, codes, product IDs can be missed) |
| **Typos** | No | Somewhat tolerant |
| **Cost** | Cheap, no model needed | Needs an embedding model (compute cost, latency) |
| **Storage** | Small | Larger (for example, 1536 floats per row) |
| **Explainable?** | **Yes** (you can see which words matched) | Hard to explain why something matched |
| **Language support** | Needs a language config (stemming rules) | Depends on the embedding model (many are multilingual) |

### Example: where each wins

Query: **"how to fix a flat tire on a bicycle"**

- A document titled *"Repairing a punctured bike wheel"* shares almost no words with the query. **tsvector** may miss it. **pgvector** will likely find it, because the meaning is close.

Query: **"error code ORA-00942"**

- A document containing exactly `ORA-00942` is found easily by **tsvector**. **pgvector** may rank it poorly, because an exact code carries little semantic meaning to an embedding model.

### Do they compete with BM25?

Closer than tsvector is, yes:

- **BM25 / ts_rank** = *lexical* (keyword) ranking, works on words.
- **pgvector similarity** = *semantic* (dense vector) ranking, works on meaning.

Think of it this way: **tsvector + GIN + BM25 = keyword search; pgvector + HNSW = semantic search.**

### Hybrid search: use both

Because their strengths are complementary, many systems run **both** and merge the results:

1. Run a keyword search (tsvector + GIN + ts_rank or BM25) and get a ranked list.
2. Run a vector search (pgvector + HNSW) and get another ranked list.
3. Merge with a method such as **Reciprocal Rank Fusion (RRF)**:

```
RRF score(doc) = Σ  1 / (k + rank_in_list)      (k is often 60)
```

A simplified SQL sketch:

```sql
WITH keyword AS (
  SELECT id, ROW_NUMBER() OVER (ORDER BY ts_rank(search, q) DESC) AS rnk
  FROM articles, websearch_to_tsquery('english', 'flat tire bicycle') q
  WHERE search @@ q
  LIMIT 50
),
semantic AS (
  SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> $1) AS rnk
  FROM articles
  ORDER BY embedding <=> $1
  LIMIT 50
)
SELECT COALESCE(k.id, s.id) AS id,
       COALESCE(1.0 / (60 + k.rnk), 0) + COALESCE(1.0 / (60 + s.rnk), 0) AS rrf_score
FROM keyword k
FULL OUTER JOIN semantic s ON k.id = s.id
ORDER BY rrf_score DESC
LIMIT 10;
```

Here `$1` is the query embedding, computed by your application with the same model used for the stored embeddings.

### Key takeaway

**tsvector** asks *"does this document contain these words?"* **pgvector** asks *"is this document about something similar?"* They are not replacements for each other, and combining them (hybrid search) often gives the best results. Evaluate the combination with **nDCG@10** like any other ranker.

## 9. Side-by-Side Comparison

| | tsvector | GIN index | ts_rank / ts_rank_cd | BM25 | rank-bm25 |
|---|----------|-----------|----------------------|------|-----------|
| **Category** | Data type | Index type | Ranking function | Ranking algorithm | Python library |
| **Lives in** | PostgreSQL | PostgreSQL | PostgreSQL | Concept (many implementations) | Python process |
| **Purpose** | Store processed text | Fast matching | Score matches | Score matches (better) | Run BM25 in Python |
| **Affects speed?** | Indirectly | **Yes, major** | Slows (computed per row) | Depends on implementation | Slow at large scale |
| **Affects relevance?** | Via stemming/weights | No | **Yes** | **Yes** | **Yes** |
| **Uses IDF?** | n/a | n/a | No | Yes | Yes |
| **Persistent?** | Yes (column) | Yes (index) | n/a | n/a | No (in memory) |

## 10. How They Fit Together: Three Common Architectures

### A. Pure PostgreSQL (simple, solid)

```
tsvector column  +  GIN index  +  ts_rank / ts_rank_cd
```

- Easy to set up, no extra infrastructure
- Good for many apps with moderate relevance needs

### B. PostgreSQL + Python re-ranking (hybrid)

```
tsvector + GIN  →  fetch top ~100 candidates  →  rank-bm25 re-rank  →  top 10
```

- Postgres does fast candidate retrieval
- BM25 improves final ordering
- Caveat: BM25 statistics (IDF, average length) computed only over the small candidate set differ from true collection statistics. Consider computing them over the full corpus.

### C. Dedicated BM25 engine or extension

```
Postgres BM25 extension  OR  Elasticsearch / OpenSearch / Tantivy
```

- Best relevance and scale
- More infrastructure to run and maintain

## 11. Decision Guide

| Situation | Suggestion |
|-----------|-----------|
| Learning, small project, already on Postgres | tsvector + GIN + ts_rank |
| Want better relevance but staying in Postgres | Try ts_rank_cd with weights, or a BM25 extension |
| Experimenting or evaluating ranking quality | rank-bm25 + nDCG in a notebook |
| Large corpus, relevance is critical | Dedicated search engine or BM25 extension |
| Need typo tolerance, synonyms, facets | Dedicated search engine |
| Need semantic ("meaning-based") search | Add pgvector embeddings (HNSW index), often combined with BM25 or ts_rank (hybrid search) |

## 12. Measuring Which Is Better: nDCG

You can compare ts_rank vs BM25 objectively:

1. Create a set of test queries.
2. Have people label results with relevance scores (0 to 3).
3. Run each ranker and compute **nDCG@10** for each query.
4. Average across queries and compare.

Higher average nDCG@10 means better ranking for your data.

## 13. Common Misconceptions

| Misconception | Reality |
|---------------|---------|
| "GIN vs BM25, which is better?" | Not comparable. GIN speeds up matching; BM25 scores relevance. |
| "tsvector ranks results." | It only stores text. Ranking is done by ts_rank or similar. |
| "ts_rank is BM25." | It is not. It lacks IDF and BM25's saturation and length model. |
| "rank-bm25 is a search engine." | It is a scoring library with no storage or indexing. |
| "pgvector is just a newer tsvector." | No. tsvector matches words; pgvector matches meaning via embeddings. Different data, different indexes. |
| "pgvector replaces keyword search." | It is weak on exact terms, codes and names. Hybrid search is usually better. |
| "BM25 needs Elasticsearch." | BM25 is just a formula; Elasticsearch is one place it is implemented. |
| "GIN index speeds up ts_rank." | It speeds up the `@@` match, not the rank computation. |

## 14. Quick Cheat Sheet

```
tsvector      = the stored, processed document
tsquery       = the processed search query
@@            = "does this tsvector match this tsquery?"
GIN           = index that makes @@ fast
ts_rank       = built-in score (frequency, weights)
ts_rank_cd    = built-in score (also rewards term proximity)
BM25          = better scoring formula (IDF + saturation + length norm)
rank-bm25     = Python package that computes BM25 in memory
pgvector      = Postgres extension for embeddings (semantic search)
HNSW/IVFFlat  = ANN indexes for pgvector (GIN is for tsvector)
hybrid search = keyword (tsvector/BM25) + semantic (pgvector), merged e.g. with RRF
nDCG@k        = how you measure whether the ranking is actually good
```
