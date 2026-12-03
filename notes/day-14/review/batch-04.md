# Golden dataset, review batch 4: Day 9 questions L6 to L10

**State: reviewed. I changed L6 to `app.add_middleware()` and then approved all five** (1 December 2026). They are in `evals/golden.jsonl`.

As in batch 3: the questions are the Day 9 ones; the expected answers, key points, quotes and categories are **new** drafts from the document text. When there are two sources, **both** are needed for full recall.

Under **My decision** I write `approve`, `change: ...` or `reject: ...`.

---

## L6 (lookup, English): two ways exist
**Question:** How do I add middleware to a FastAPI application?

**Expected answer:** Use `app.add_middleware()`. It takes a middleware class as the first argument, and any other arguments are passed on to the middleware.

**Key points:** `app.add_middleware()`; the middleware class is the first argument.

**Source:** `fastapi-docs/advanced/middleware.md`
> `app.add_middleware()` receives a middleware class as the first argument and any additional arguments to be passed to the middleware.

**The choice:** `fastapi-docs/tutorial/middleware.md` shows another way, the decorator `@app.middleware("http")` on a function. I changed this question to need `app.add_middleware()`, which is for a middleware **class**. A search that returns only the decorator passage is scored as a miss. The tutorial page also **names** `app.add_middleware()`, where it explains the order of several middlewares, but that sentence does not say how to call it.

**My decision:** change: use `app.add_middleware()` (made above). Approved after the change

---

## L7 (lookup, English): the Day 9 document is changed
**Question:** How does Pydantic handle field validation errors?

**Expected answer:** It raises a `ValidationError` when it finds an error in the data it is validating. One exception is raised however many errors there are, and it holds the information about all of them.

**Key points:** raises `ValidationError`; one exception with all the errors.

**Sources:** `pydantic-docs/concepts/models.md`, two sources
> Pydantic will raise a [`ValidationError`][pydantic_core.ValidationError] exception whenever it finds an error in the data it's validating.

> A single exception will be raised regardless of the number of errors found, and that validation error will contain information about all of the errors and how they happened.

**Why it differs from Day 9:** Day 9 listed `errors/validation_errors.md`. That page is a **list of error types** (110 of its 112 chunks hold "This error is raised"). The passage that says how errors are handled is in `models.md`, under "Error handling".

**My decision:** approve

---

## L8 (lookup, English)
**Question:** What is a Pydantic BaseModel and how do I use it?

**Expected answer:** A model is a class that inherits from `BaseModel` and defines its fields as annotated attributes. Data is passed to the model, and after parsing and validation Pydantic guarantees that the fields of the instance have the declared types.

**Key points:** inherit from `BaseModel`; fields are annotated attributes; passed data is validated to the field types.

**Sources:** `pydantic-docs/concepts/models.md`, two sources
> Models are simply classes which inherit from [`BaseModel`][pydantic.main.BaseModel] and define fields as annotated attributes.

> Untrusted data can be passed to a model and, after parsing and validation, Pydantic guarantees that the fields of the resultant model instance will conform to the field types defined on the model.

**My decision:** approve

---

## L9 (lookup, English)
**Question:** How do I use computed fields in Pydantic v2?

**Expected answer:** Use the `@computed_field` decorator on a property (or a cached property). The property is then included when the model or dataclass is serialized.

**Key points:** the `@computed_field` decorator on a property; it is included in serialization.

**Source:** `pydantic-docs/concepts/fields.md`
> decorator can be used to include [properties][property] (or [cached properties][functools.cached_property]) when serializing a model or dataclass.

**About Day 9:** it also listed `models.md`. The matches for `computed_field` that I read there only name it or use it in another subject (3 chunks), so it is not a source here.

**My decision:** approve

---

## L10 (lookup, English): one Day 9 document is nearly empty
**Question:** How do I configure Pydantic settings from environment variables?

**Expected answer:** Import `BaseSettings` and make a subclass of it, like a Pydantic model. When an instance is created, Pydantic reads the environment variables, ignoring upper and lower case.

**Key points:** subclass `BaseSettings`; creating an instance reads the environment variables, case-insensitively.

**Sources:** `fastapi-docs/advanced/settings.md`, two sources
> Import `BaseSettings` from Pydantic and create a sub-class, very much like with a Pydantic model.

> Pydantic will read the environment variables in a case-insensitive way

**About Day 9:** it also listed `pydantic-docs/concepts/pydantic_settings.md`. In my corpus that page is **one chunk of 569 characters** that ends with `{{ pydantic_settings }}`: a short introduction, and a placeholder where the guide should be.

**My decision:** approve

---

## Findings about my documents
1. `pydantic_settings.md` has its introduction and then an unfilled placeholder. A search for `{{ name }}` text matched 15 chunks; some are real template examples (in the FastAPI templates page), so that count is **not** a count of missing pages. `conversion_table.md` also has placeholders where tables should be.
2. `tutorial/middleware.md` has no line that starts with `@app`: the same missing code as in batch 3.

I am not changing the corpus.

## What this means for the Day 9 result
Day 9 counted a **document** as correct. Matching on text is stricter, and for L7 and L10 a listed document does not hold the needed text. The Day 9 numbers and the new ones **cannot be compared directly**.

## Limits
- I read parts of these documents (the openings and the matches of my searches), not every chunk.
- Other chunks may also answer a question. I find those when I read the misses of the first real run.
