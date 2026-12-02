# Notes: the Langfuse tracing module (Day 15), line by line

The file is a small wrapper around Langfuse. Its main design rule: **tracing must never break the app**.

How to read these notes:
- Facts about the file come from the code you pasted.
- **(general knowledge)** = standard Langfuse facts that are not shown in this file; I wrote them from memory and did
  not check them against the Langfuse docs.
- **(inference)** = my reading of the code; the file does not state it.
- I have **not** opened the code that *uses* this tracer, so I cannot say which stages get spans or where `flush` is
  called. I also did not look up the file's path in the repo.

---

## 1. What Langfuse and tracing are

**(general knowledge)**

Langfuse is a tool for watching what an LLM app does. You send it records of what happened, and its dashboard shows
them: each request, the stages inside it, inputs and outputs, how long each took, and where an error happened.

| Term | Meaning | Example in your app |
|---|---|---|
| **Trace** | One whole request, start to end | One `POST /search` call |
| **Span** (also called an observation) | One stage inside the trace | `retrieval`, then `embedding`, then `llm_call` |
| **`as_type`** | What kind of stage it is, so the dashboard can group it | `"span"` (default), `"retriever"`, others such as a generation (an LLM call) |
| **Public key / secret key** | Your project's login for Langfuse | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` |
| **Base URL** | Where Langfuse runs (their cloud or your own server) | `LANGFUSE_BASE_URL` |

The docstring's "one trace for each request, one span for each stage" means: one trace per request, with a span inside
it for each step.

---

## 2. The module docstring

```
Tracing fails open. It is off when LANGFUSE_ENABLED is false or a key is missing, and every call
into the SDK is wrapped: an error is logged once and then ignored.
```

- **"Fails open"** = if tracing breaks, the app **keeps working**. (Failing closed would mean a Langfuse outage makes
  requests fail.)
- Tracing is **off** when `LANGFUSE_ENABLED` is false or a key is missing.
- Every call into the SDK is wrapped in `try/except`; an error is logged **once**, then ignored.

```
The SDK sends spans from a background thread, so a slow or unreachable Langfuse does not slow a request.
```

The SDK collects spans and sends them from another thread, so a request does not wait for Langfuse. The file only
states this; I did not check the SDK.

Usage example from the docstring:

```python
tracer = get_tracer()
with tracer.span("retrieval", as_type="retriever", input={"query": q}) as span:
    found = await search(q)
    span.update(output={"chunk_ids": [c.id for c in found]})
```

Open a span named `retrieval` with its input, do the work, attach the output. When the `with` block ends, the span
ends and is sent.

---

## 3. Imports

```python
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any
from ai_service.core.config import Settings, get_settings
```

| Import | Used for |
|---|---|
| `logging` | writing the warnings |
| `Iterator` | a type hint for `span()` |
| `contextmanager` | turns a function into something usable with `with` |
| `lru_cache` | remembers a function's result so it runs once |
| `Any` | "any type"; used for Langfuse objects because the SDK is not imported at the top |
| `Settings`, `get_settings` | the Langfuse configuration |

**`langfuse` is not imported at the top.** It is imported inside `build_client` (section 7).

---

## 4. Warn only once

```python
logger = logging.getLogger("ai_service.tracing")
_warned: set[str] = set()

def _warn_once(what: str) -> None:
    if what not in _warned:
        _warned.add(what)
        logger.warning("tracing: %s failed; ignoring it (shown once)", what, exc_info=True)
```

- `_warned` is a set of the failure **kinds** already reported (`"span update"`, `"flush"`, ...).
- The first failure of a kind is logged **with the full traceback** (`exc_info=True`); later ones are silent.
- Why: if Langfuse were down, every span of every request would fail. Without this rule the log would fill with the
  same error thousands of times.

---

## 5. The `Span` class: what a stage sees

```python
class Span:
    def __init__(self, inner: Any | None = None) -> None:
        self._inner = inner

    def update(self, **fields: Any) -> None:
        if self._inner is None:
            return
        try:
            self._inner.update(**fields)
        except Exception:
            _warn_once("span update")
```

- `Span` is a thin shell around the real Langfuse span (`inner`).
- If tracing is off, or the span failed to start, `inner` is `None` and **`update` does nothing**. Code that calls
  `span.update(...)` needs no `if tracing_enabled:` checks.
- `update(**fields)` passes any fields through (for example `output=...`).
- If the real update fails, the error is reported once and ignored.

This is a **null object pattern**: a harmless stand-in with the same methods.

---

## 6. The `Tracer` class

### 6.1 Setup and `enabled`

```python
class Tracer:
    def __init__(self, client: Any | None) -> None:
        self._client = client

    @property
    def enabled(self) -> bool:
        return self._client is not None
```

`client` is the Langfuse client, or `None` when tracing is off. `enabled` lets other code ask "is tracing on?".

### 6.2 `span()`: the main method

```python
@contextmanager
def span(self, name, *, as_type="span", input=None, metadata=None, **fields) -> Iterator[Span]:
```

- `@contextmanager` lets you write `with tracer.span(...) as span:`. Code before `yield` runs when the block
  **starts**; code after it runs when the block **ends**.
- `name` is the stage name; `as_type`, `input`, `metadata` are what Langfuse shows; `**fields` takes extra fields and
  passes them straight through.
- The `*` makes everything after `name` keyword-only (callers must write `as_type="retriever"`).

#### Part 1: start the span

```python
manager = None
inner = None
if self._client is not None:
    try:
        manager = self._client.start_as_current_observation(
            name=name, as_type=as_type, input=input, metadata=metadata, **fields)
        inner = manager.__enter__()
    except Exception:
        _warn_once("start of a span")
        manager = inner = None
```

- With tracing on, it asks the client to start an observation (Langfuse's word for a span).
- **(inference from the name)** `start_as_current_observation` suggests the new span becomes the "current" one, so
  spans started inside it become its children.
- It returns a context manager; the code calls `__enter__()` **by hand** to get the real span (`inner`).
- On any failure: warn once, set both to `None`. Then `Span(None)` does nothing and the request continues without
  tracing.
- **(inference)** Why enter by hand instead of a normal `with`? A normal `with` would let an SDK error mix with an
  error from your own code inside the block. By hand, the SDK calls get their own `try/except`, while errors from your
  code pass through untouched.

#### Part 2: run your code

```python
failure = (None, None, None)
try:
    yield Span(inner)
```

- `yield Span(inner)` hands the span to your `with` block; your code runs here.
- `failure = (None, None, None)` is how Python says "no exception".

#### Part 3: if your code raised an error

```python
except BaseException as exc:
    failure = (type(exc), exc, exc.__traceback__)
    if inner is not None:
        try:
            inner.update(level="ERROR", status_message=type(exc).__name__)
        except Exception:
            _warn_once("span update")
    raise
```

- `BaseException` catches **everything**, including things like task cancellation, not only ordinary errors.
- It saves the exception details in `failure`.
- It marks the span as an error: `level="ERROR"`, and `status_message` is only the **type name** (for example
  `ValueError`), **not the message**. This is the same privacy habit as in `ingestion.py`: an error message can contain
  private data.
- `raise` **re-raises the same error**. The docstring says it: tracing never swallows an error. Your own error
  handling still sees it.

#### Part 4: always end the span

```python
finally:
    if manager is not None:
        try:
            manager.__exit__(*failure)
        except Exception:
            _warn_once("end of a span")
```

- `finally` runs whether the block succeeded or failed.
- `manager.__exit__(*failure)` ends the span, passing the error details or `(None, None, None)` so the SDK knows
  whether the block failed. I did not verify how the SDK uses this.
- Failures here are reported once and ignored.

### 6.3 `flush()`

```python
def flush(self) -> None:
    if self._client is not None:
        try:
            self._client.shutdown()
        except Exception:
            _warn_once("flush")
```

Spans are sent by a background thread in batches, so some may still be waiting when the app stops. `flush` calls the
SDK's `shutdown()` so those last spans are sent. It is called when the app stops (per the docstring).
**(inference)** Because it calls `shutdown`, the client probably cannot be used afterwards, so it belongs at the very
end of the app's life.

---

## 7. `build_client`: create the Langfuse client

```python
def build_client(settings: Settings) -> Any | None:
    if not settings.LANGFUSE_ENABLED:
        return None
    if settings.LANGFUSE_PUBLIC_KEY is None or settings.LANGFUSE_SECRET_KEY is None:
        return None
```

Two early exits that return `None` (tracing off), with **no error and no warning**: the switch is off, or a key is
missing.

```python
    try:
        from langfuse import Langfuse
        return Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY.get_secret_value(),
            base_url=settings.LANGFUSE_BASE_URL,
            timeout=settings.LANGFUSE_TIMEOUT_SECONDS,
            sample_rate=settings.LANGFUSE_SAMPLE_RATE,
            environment=settings.ENVIRONMENT,
        )
    except Exception:
        _warn_once("start of the client")
        return None
```

- **`from langfuse import Langfuse` is inside the `try`.** The import only happens when tracing is on, and if the
  package is not installed the `ImportError` is caught and tracing stays off. **(inference)** That is probably the
  intent.
- `get_secret_value()` means the secret key is a `SecretStr` (a pydantic type) that hides its value if the settings
  are printed or logged. It is unwrapped only at the moment it is passed to Langfuse.

| Argument | Meaning |
|---|---|
| `public_key`, `secret_key` | Login for your Langfuse project |
| `base_url` | Where to send the data |
| `timeout` | How long to wait for Langfuse |
| `sample_rate` | Share of traces to send, such as 0.1 for 10% **(general knowledge)** |
| `environment` | A label such as `development` or `production`, to filter in the dashboard |

If creating the client fails, the error is reported once and tracing stays off.

---

## 8. `get_tracer`: one tracer for the whole app

```python
@lru_cache
def get_tracer() -> Tracer:
    return Tracer(build_client(get_settings()))
```

`lru_cache` with no arguments means this runs **once**; every later call returns the same `Tracer`. So there is one
Langfuse client per process and the settings are read only once.

---

## 9. How it all fits together

```
Settings (LANGFUSE_ENABLED, keys, ...)
   │
   ▼
build_client ──► Langfuse client   or   None (off / key missing / error)
   │
   ▼
get_tracer()   (created once)
   │
   ▼
tracer.span("name", ...) ──► Span ──► span.update(output=...)
   │                          └ does nothing if tracing is off or broken
   └ ends the span, marks errors (type name only), re-raises your error
```

---

## 10. The rules this file follows

| Rule | Where it shows |
|---|---|
| Tracing must never break the app | Every SDK call is in `try/except`; failures become one warning |
| Don't flood the logs | `_warn_once` |
| Don't leak private data | Only the exception **type name** goes to Langfuse; the secret key is a `SecretStr` |
| Callers need no `if enabled` checks | `Span` does nothing when `inner` is `None` |
| Never hide your real errors | `span()` re-raises with `raise` |
| No slowdown for requests | Background sending (stated in the docstring, not verified) |

---

## 11. When tracing is off or broken: what happens

| Situation | Result |
|---|---|
| `LANGFUSE_ENABLED` is false | `build_client` returns `None`; `Tracer.enabled` is `False`; every `span()` yields a do-nothing `Span` |
| A key is missing | Same, with no warning |
| `langfuse` not installed, or the client fails to start | One warning ("start of the client"), then the same as above |
| Starting a span fails | One warning ("start of a span"); that span does nothing; the request continues |
| `span.update` fails | One warning ("span update"); ignored |
| Ending a span fails | One warning ("end of a span"); ignored |
| `flush` fails | One warning ("flush"); ignored |
| Your code inside the `with` raises | The span is marked `ERROR` with the type name; **your error is re-raised unchanged** |

---

## 12. Quick reference

| Question | Answer |
|---|---|
| What is Langfuse? | A dashboard for traces of what an LLM app did |
| Trace vs span? | A trace is one request; a span is one stage inside it |
| What does "fails open" mean? | If tracing breaks, the app keeps working |
| Why `_warn_once`? | One failing Langfuse would otherwise write the same error thousands of times |
| Why does `Span.update` check `None`? | So callers never need `if tracing_enabled` |
| What goes to Langfuse when code fails? | `level="ERROR"` and the exception **type name**, no message |
| Is the error hidden? | No: `raise` re-raises it |
| Why import `langfuse` inside `build_client`? | **(inference)** So it is loaded only when tracing is on, and a missing package just turns tracing off |
| Why `get_secret_value()`? | The secret key is a `SecretStr`; it is unwrapped only when handed to Langfuse |
| How many tracers per process? | One (`lru_cache`) |
| Why `flush()`? | So the last batched spans are sent when the app stops |

---

## 13. What was not checked

- Where `get_tracer()` and `span()` are used, and what each span records (inputs, outputs, metadata).
- Where `flush()` is called (the docstring says "when the app stops").
- The Langfuse SDK details: how `start_as_current_observation` nests spans, how `sample_rate` works, how `__exit__`
  uses the error details, and the full list of `as_type` values.
- The values of the `LANGFUSE_*` settings in `core/config.py` and `.env.example`.
