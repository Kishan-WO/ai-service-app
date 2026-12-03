# Golden dataset, review batch 3: Day 9 questions L1 to L5

**State: reviewed. I approved all five as drafted, with choice A for L4** (1 December 2026). They are in `evals/golden.jsonl`.

Day 9 saved only the question and the correct **documents**. The expected answers, key points, quotes and categories below are **new**, drafted from the document text, for me to edit. The questions are unchanged. The ids are `L` and the Day 9 number.

Under **My decision** I write `approve`, `change: ...` or `reject: ...`.

**How to read "Source":** when there are two sources, **both** are needed for full recall.

---

## L1 (lookup, English)
**Question:** How do I define a path parameter in FastAPI?

**Expected answer:** Declare it in the path with the same syntax that Python format strings use. Its value is passed to the function as the argument with the same name.

**Key points:** the syntax of Python format strings; the value arrives as the function argument of the same name.

**Source:** `fastapi-docs/tutorial/path-params.md`, two sources
> You can declare path "parameters" or "variables" with the same syntax used by Python format strings

> The value of the path parameter `item_id` will be passed to your function as the argument `item_id`.

**Note:** the answer does not ask for curly braces or a code example, because the opening text does not show them (see the finding below).

**My decision:** approve

---

## L2 (multi_chunk, English)
**Question:** How do I validate request body fields with Pydantic?

**Expected answer:** Declare the request body as a Pydantic model. To add validation and metadata to a field of the model, use Pydantic's `Field`.

**Key points:** a Pydantic model for the request body; `Field` for the validation of a field.

**Sources:** two sources, in two documents
> `fastapi-docs/tutorial/body.md`: To declare a **request** body, you use [Pydantic](https://pydantic.dev/docs/) models

> `fastapi-docs/tutorial/body-fields.md`: you can declare validation and metadata inside of Pydantic models using Pydantic's `Field`.

**A change from Day 9:** Day 9 listed both documents as correct. Here **both are needed**, because one gives the model and the other gives the validation of single fields. If I think `Field` alone answers the question, I keep only the second source.

**My decision:** approve

---

## L3 (lookup, English)
**Question:** What is dependency injection in FastAPI?

**Expected answer:** A way for the code (here the path operation functions) to declare the things it needs, called dependencies. FastAPI then does what is needed to provide them to the code.

**Key points:** the code declares what it needs; FastAPI provides (injects) it.

**Source:** `fastapi-docs/tutorial/dependencies/index.md`, two sources
> there is a way for your code (in this case, your *path operation functions*) to declare things that it requires to work and use: "dependencies".

> will take care of doing whatever is needed to provide your code with those needed dependencies ("inject" the dependencies).

**My decision:** approve

---

## L4 (lookup, English): has a choice for me
**Question:** How do I return a streaming response from a FastAPI route?

**Expected answer:** Set `response_class=StreamingResponse` on the path operation, and use `yield` to send each chunk of data.

**Key points:** `response_class=StreamingResponse`; `yield` for each chunk.

**Source:** `fastapi-docs/advanced/stream-data.md`
> If you declare a `response_class=StreamingResponse` in your *path operation function*, you can use `yield` to send each chunk of data in turn.

**The problem:** `fastapi-docs/advanced/custom-response.md` (chunk 13 today) also answers, in another way: a `StreamingResponse` takes a generator and streams the response body. The same chunk advises to follow the style of **Stream Data** instead.

My dataset can give two quotes as alternatives only **inside one document**.

| Choice | What it means |
|---|---|
| **A** (suggested) | need only the Stream Data quote, the way that page and the tip recommend. A search that returns only the other chunk is scored as a miss |
| **B** | let alternatives come from different documents. This changes the dataset format and `metrics.py` |

**My decision (and A or B):** approve, A

---

## L5 (lookup, English)
**Question:** How do I write an async endpoint in FastAPI?

**Expected answer:** Declare the path operation function with `async def`, for example when it calls a library with `await`. `await` can be used only inside functions created with `async def`.

**Key points:** declare it with `async def`; `await` only inside `async def`.

**Source:** `fastapi-docs/async.md`, two sources
> Then, declare your *path operation functions* with `async def` like:

> You can only use `await` inside of functions created with `async def`.

**My decision:** approve

---

## A finding about my documents
Some pages **announce code and then have none**. For example `path-params.md` says "with the same syntax used by Python format strings:" and the next line is more text.

| Document (all its chunks together) | `@app.` found |
|---|---|
| `tutorial/path-params.md` | 0 (and no `def `) |
| `tutorial/body.md` | 0 (and no `class ...(BaseModel)`) |
| `advanced/stream-data.md` | 0 |
| `async.md` | 3 |
| all FastAPI chunks | in 19 of 1,234 |

Some code is there (for example 3 `Depends(` in the dependencies page), so not all of it is gone. The last row is only a count: not every chunk should have this code.

**My guess, not checked:** these pages pull their code from separate files, and those files were not part of what I loaded.

**What it can affect:** answers to "how do I..." questions may have no code from the sources. A correct answer from these documents can then be only in words, and the judge of task 3 should not demand code that the sources do not have.

I am **not** changing the corpus now: new text would change the chunks that the earlier results were measured on.

## Limits
- I read the opening chunks of each document and the passages I quote, not every chunk.
- A quote shows where an answer is. Other chunks may answer the question too; I find those when I read the misses of the first real run.
