# `Span`, `Chunk`, `flat`, `covers`

These are the four building blocks of `src/ai_service/evals/metrics.py` (task 2, step 1). They answer one small question: **did this search result bring the text that my question needs?** The metrics (recall, nDCG and the others) are built on that answer.

| Term | What it is | In one line |
|---|---|---|
| `Span` | class | what I **need** |
| `Chunk` | class | what search **gave back** |
| `flat` | function | makes spaces and line breaks equal |
| `covers` | function | does this chunk have what I need? |

## The example I use
Question: **"Which fruit is yellow?"** The correct information is this sentence in the document `fruit.md`:
```
A ripe banana is yellow.
```

## 1. `Span`: what I need
```python
@dataclass(frozen=True)
class Span:
    document: str
    quotes: tuple[str, ...]
```
- `document`: the file the text must come from.
- `quotes`: the exact text I look for. **Any one** of them is enough.

```python
span = Span(document="fruit.md", quotes=("A ripe banana is yellow.",))
```

**Why no chunk id?** Chunk ids change when I split the documents again. The document name and the sentence stay the same (unless the document or its cleaning changes).

**Why more than one quote?** Sometimes the same fact is written in two places. My question X4 has this: a sentence in the paper, and also a table.
```python
Span(
    "arxiv-papers/2605.13521.pdf",
    ("with 12 layers, a vector size of 384", "Embedding size 384 768 Layers 12 22"),
)
```
If a chunk has **either** one, this need is met.

If a question needs **two different** facts, I make **two spans**, not two quotes in one span.

| I write | Meaning |
|---|---|
| one `Span` with 2 quotes | quote 1 **or** quote 2 |
| two `Span`s | fact 1 **and** fact 2 |

**A small trap:** with one quote, the comma is needed.
```python
("x",)   # a tuple with one quote
("x")    # only the string "x", not a tuple
```
Without the comma, `covers` reads the string **letter by letter**. I tried it on the chunk `Cars have four wheels.`, which says nothing about bananas:

| I wrote | Result |
|---|---|
| `("banana")` | **True**, which is wrong: the letter `a` is in the chunk |
| `("banana",)` | `False`, which is correct |
| `("a banana")` | `ValueError`: the space between the words becomes an empty quote |

So a one-word quote without the comma gives a **silent wrong match**. This is the dangerous case.

## 2. `Chunk`: what search gave back
```python
@dataclass(frozen=True)
class Chunk:
    document: str
    text: str
```
One search result: the file it came from, and its text.

```python
chunk = Chunk(document="fruit.md", text="Fruit facts.\nA ripe banana\nis   yellow. It is sweet.")
```
It has only these two fields, because matching needs only these two.

### About `@dataclass(frozen=True)`
- `@dataclass` writes the usual class code for me (for example `__init__`).
- `frozen=True` means I **cannot change** the object after I make it:
```
span.document = "other.md"
FrozenInstanceError: cannot assign to field 'document'
```
So an expected answer cannot be changed by mistake while it is being scored.

For a JavaScript reader: it is a little like a typed object with `readonly` fields. The difference is that Python really raises an error when the code runs.

## 3. `flat`: equal spaces and line breaks
```python
def flat(text: str) -> str:
    return " ".join(text.split())
```
- `text.split()` cuts the text into words. It removes all spaces, tabs and line breaks.
- `" ".join(...)` puts the words back with **one** space between them.

```
input:  "The   yellow\n\nfruit \t is ripe.  "
output: "The yellow fruit is ripe."
```

**Why I need it:** the chunk above has a line break and extra spaces inside the sentence. A plain check fails, although a person sees the same sentence:
```
span.quotes[0] in chunk.text            -> False
covers(chunk, span)   (uses flat)       -> True
```

## 4. `covers`: does this chunk have what I need?
```python
def covers(chunk: Chunk, span: Span) -> bool:
    quotes = [flat(quote) for quote in span.quotes]
    if not quotes or "" in quotes:
        raise ValueError("a span needs quotes that are not empty")
    if chunk.document != span.document:
        return False
    text = flat(chunk.text)
    return any(quote in text for quote in quotes)
```
Step by step:
1. **Clean the quotes** with `flat`.
2. **Stop on a bad span:** no quotes, or an empty quote. In Python, `"" in "any text"` is `True`, so an empty quote would match **every** chunk and give a false good score. An error is better.
3. **Wrong document:** the answer is `False`, even if the sentence is the same.
4. **Clean the chunk text** with `flat`.
5. **`any(...)`:** `True` if at least **one** quote is in the text.

### Four chunks, same span
| Chunk | Document | Text | `covers` | Why |
|---|---|---|---|---|
| a | `fruit.md` | `Fruit facts.\nA ripe banana\nis   yellow. It is sweet.` | **True** | right document, and the sentence is there after `flat` |
| b | `cars.md` | `A ripe banana is yellow.` | **False** | wrong document |
| c | `fruit.md` | `A ripe banana is` | **False** | the sentence is cut; half is not enough |
| d | `fruit.md` | `a ripe banana is yellow.` | **False** | `a` is not `A`: capital letters must be the same |

And for an empty quote:
```
ValueError: a span needs quotes that are not empty
```

## How they work together
```
golden question  ->  Span   (what I need)
search result    ->  Chunk  (what I got)
                       |
              covers(chunk, span)    uses flat on both texts
                       |
                  True / False       ->  the metrics count these
```

## What this cannot do
- It matches **words, not meaning**. "Bananas are yellow when ripe" does **not** match my quote.
- A quote **cut between two chunks** counts as not found (chunk c). So I keep quotes short.
- It only changes spaces and line breaks. Other differences (capital letters, punctuation, a different quote mark) stop the match.
- `covers` does not know about **repeats**. If two chunks hold the same sentence, it says `True` for both. The next code must count that need only **once**.

## Quick check
- What is the difference between one span with two quotes and two spans?
- Why does `covers` raise an error for an empty quote?
- Why is the sentence from `cars.md` not a match?
- Which function makes a line break inside a sentence harmless?

*The outputs in this note are from running the step 1 code on these examples.*
