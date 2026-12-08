# Task 1: `services/tools/registry.py`, the tool registry

**File:** `src/ai_service/services/tools/registry.py` (156 lines, new on Day 16)

## The problem it solves
A model cannot run my code. It can only say "call `get_exchange_rate` with these arguments". So I need three things for every tool:

1. a **schema** the model reads, to know the tool and its arguments;
2. a **check** of the arguments it sends back, because they can be wrong or hostile;
3. a **lookup** from the name it sends to the function.

If I wrote these by hand they would drift apart. The registry builds all three from **one typed function**.

Express comparison: it is like a router where you register handlers by name, plus a Zod schema generated from each handler's types.

```text
@registry.tool()  ->  schema (for the model)
                  ->  argument model (for checking)
                  ->  name -> function (for running)
```

## Lines 10 to 21: imports and two constants
| Line | Meaning |
|---|---|
| 11 | `inspect` reads a function's parameters, types and docstring while the program runs |
| 17 | `create_model` makes a Pydantic class at run time; `ValidationError` is what it raises on bad input |
| 19 | One logger for all tools |
| 21 | `ctx` is the reserved parameter name for values that come from my code |

## Lines 24 to 31: `ToolError`
A tool raises this when it **understands** what went wrong ("unknown currency code"). It carries `error` and `hint`, and both are shown to the model, so they must hold nothing secret. Any other exception is treated as unknown and hidden.

## Lines 34 to 49: `Tool`
A frozen dataclass: one registered tool. `schema()` returns `name`, `description` and `parameters`. This shape is **neutral**: each provider adapter will have to translate it (Task 3).

## Lines 52 to 59: `ToolResult`
Every call ends as one of these, success or failure.

| `ok` | Filled |
|---|---|
| `True` | `result` |
| `False` | `error` and `hint` |

## Lines 62 to 82: registering
- `tool(timeout=...)` returns the decorator. `[F: Callable[..., Any]]` is Python's generic syntax: the decorator returns **the same type it received**, so the function can still be called normally and mypy still knows its signature.
- `register` builds the `Tool`, refuses a duplicate name, stores it and returns the function unchanged.
- Mistakes fail **at import time**, so the app cannot start with a broken tool.

## Lines 84 to 124: `execute`, one call from the model
| Lines | Step | On failure |
|---|---|---|
| 88-92 | find the tool by name | `unknown tool`, with the list of real names |
| 94-97 | validate the arguments | `invalid arguments`, with a readable hint |
| 99-101 | build the keyword arguments, and add `ctx` from **my** code | |
| 104 | start the time limit | |
| 105-106 | an `async` tool is awaited | |
| 107-110 | a normal function runs in a thread, so it does not block the event loop | |
| 111-113 | `ToolError`: pass its message to the model | |
| 114-118 | `TimeoutError`: `tool timed out` | |
| 119-122 | anything else: log the full error, tell the model only `tool failed` | |
| 124 | success | |

`execute` never raises for a bad call. The loop (Task 3) can always send something back to the model.

**A limit to remember:** a thread cannot be cancelled. A slow normal function keeps running after its timeout. That is acceptable only because today's tools **read** and do not write.

## Lines 127 to 149: `_build_tool`
| Lines | Meaning |
|---|---|
| 128-131 | name from the function; description from the docstring, which is required because the model chooses by it |
| 135 | `eval_str=True` turns annotations written as text into real types |
| 136-138 | `ctx` is remembered but **left out** of the schema |
| 139-142 | `*args`, `**kwargs` and untyped parameters are refused: no schema can describe them |
| 143-144 | `...` means "required"; otherwise the default is kept |
| 146-148 | `create_model` makes the class; `extra="forbid"` rejects arguments I did not declare |

## Lines 152 to 156: `_readable`
Turns Pydantic's long report into `city: Field required`. Short for the model, and it does not echo the whole input back.

## Why `ctx` matters (the security point)
```text
wrong:  search_docs(query, tenant_id)   the model could ask for another company's documents
right:  search_docs(query)              my code adds the tenant from the login
```
Because of `extra="forbid"`, a model that invents `tenant_id` or `ctx` gets `invalid arguments`.

## Questions to check myself
- What three things does the decorator produce?
- Why must a definition mistake fail at import time?
- Why does the model get `tool failed` instead of the real error?
- Which tools would be unsafe with the thread timeout?
