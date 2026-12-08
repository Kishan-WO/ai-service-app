# The Day 16 tests (tasks 1 and 2): what each file proves

| File | Tests | Needs network or database? |
|---|---|---|
| `tests/test_tool_registry.py` | 15 | no |
| `tests/test_builtin_tools.py` | 17 | no: both are replaced |

Run them:
```bash
uv run pytest tests/test_tool_registry.py tests/test_builtin_tools.py
```

## `test_tool_registry.py`
| Proves | How |
|---|---|
| the schema comes from the function | name, docstring, required fields, allowed values |
| `ctx` is never shown and cannot be set by the model | schema check, and a call that tries to send it |
| bad arguments are explained | missing, wrong type, value not allowed, extra field |
| unknown tool | the hint lists real tools |
| time limit | one slow `async` tool and one slow normal function |
| errors stay private | a tool raising `password=secret` returns only `tool failed` |
| definition mistakes | duplicate name, no docstring, no type, `**kwargs` |

## `test_builtin_tools.py`
| Proves | How |
|---|---|
| three tools, no trusted value in a schema | reads every schema |
| the search uses the login's tenant | a fake `find_chunks` records what it received |
| long text is cut and says so; empty search | fake results |
| the model cannot choose the tenant | sends `tenant_id` and is refused |
| the time has the Indian offset | parses the result |
| the rate tool: success and five bad answers | `httpx.MockTransport` plays the outside service |
| network failure | the fake transport raises a timeout |
| codes are checked before any request | the fake transport fails the test if it is called |

## What these tests do **not** prove
- that a real model chooses the right tool (Task 5);
- that the provider accepts these schemas;
- that `search_docs` works with the real database and embeddings.
