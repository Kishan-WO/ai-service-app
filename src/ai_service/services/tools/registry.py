"""The tool registry (Day 16, task 1).

`@registry.tool()` on a typed function gives three things from one source: the schema the model
reads, the model that validates the arguments it sends back, and a lookup by name.

The model only ever chooses the arguments in the schema. Anything that must come from our own
code (tenant, user, permissions) arrives in a parameter called `ctx`, which is never listed.
"""

import asyncio
import inspect
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

logger = logging.getLogger("ai_service.tools")

CONTEXT_PARAMETER = "ctx"
# a name or value that came from the model is never written to a log at any length
MAX_LOGGED_CHARACTERS = 40


class ToolError(Exception):
    """A tool failed in a way it understands. Both texts are shown to the model, so they must
    hold nothing secret."""

    def __init__(self, error: str, hint: str) -> None:
        super().__init__(error)
        self.error = error
        self.hint = hint


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    func: Callable[..., Any]
    args_model: type[BaseModel]
    timeout: float
    takes_context: bool
    # arguments whose value may be written to logs; every other value is only measured
    loggable: frozenset[str] = frozenset()

    def schema(self) -> dict[str, Any]:
        """The neutral shape; each provider adapter turns it into its own."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.args_model.model_json_schema(),
        }


@dataclass(frozen=True)
class ToolResult:
    """What goes back to the model: either a result, or an error it can act on."""

    ok: bool
    result: Any = None
    error: str | None = None
    hint: str | None = None


class ToolSet(Protocol):
    """What the tool loop needs. ToolRegistry offers it, and so does McpTools."""

    def names(self) -> list[str]: ...

    def schemas(self) -> list[dict[str, Any]]: ...

    def describe_arguments(self, name: str, raw_args: dict[str, Any] | None) -> dict[str, Any]: ...

    async def execute(
        self, name: str, raw_args: dict[str, Any], ctx: object | None = None
    ) -> ToolResult: ...


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def tool[F: Callable[..., Any]](
        self, timeout: float = 10.0, loggable: tuple[str, ...] = ()
    ) -> Callable[[F], F]:
        """Register a function. Mistakes in its definition fail here, at import time."""

        def register(func: F) -> F:
            built = _build_tool(func, timeout, frozenset(loggable))
            if built.name in self._tools:
                raise ValueError(f"duplicate tool: {built.name}")
            self._tools[built.name] = built
            return func

        return register

    def describe_arguments(self, name: str, raw_args: dict[str, Any] | None) -> dict[str, Any]:
        """The arguments of a call as they may be logged. A question or a document name can be
        personal data, so a value is shown only for an argument declared `loggable`. Names the
        model invented are counted, not repeated."""
        if raw_args is None:
            return {"unreadable": True}
        tool = self._tools.get(name)
        declared = tool.args_model.model_fields if tool else {}
        described: dict[str, Any] = {}
        for key, value in raw_args.items():
            if tool is None or key not in declared:
                continue
            if key in tool.loggable:
                described[key] = str(value)[:MAX_LOGGED_CHARACTERS]
            elif isinstance(value, str):
                described[key] = f"<{len(value)} characters>"
            else:
                described[key] = f"<{type(value).__name__}>"
        undeclared = len(raw_args) - len(described)
        if undeclared:
            described["undeclared"] = undeclared
        return described

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.schema() for tool in self._tools.values()]

    async def execute(
        self, name: str, raw_args: dict[str, Any], ctx: object | None = None
    ) -> ToolResult:
        """Validate and run one call. A bad call never raises: the model gets a readable error."""
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(
                ok=False, error=f"unknown tool: {name}", hint=f"use one of {self.names()}"
            )

        try:
            args = tool.args_model.model_validate(raw_args)
        except ValidationError as exc:
            return ToolResult(ok=False, error="invalid arguments", hint=_readable(exc))

        kwargs = {field: getattr(args, field) for field in tool.args_model.model_fields}
        if tool.takes_context:
            kwargs[CONTEXT_PARAMETER] = ctx

        try:
            async with asyncio.timeout(tool.timeout):
                if inspect.iscoroutinefunction(tool.func):
                    value = await tool.func(**kwargs)
                else:
                    # a thread cannot be cancelled: after a timeout it runs on to its end,
                    # so a synchronous tool must be safe to leave behind (read only)
                    value = await asyncio.to_thread(tool.func, **kwargs)
        except ToolError as exc:
            logger.warning("tool %s: %s", name, exc.error)
            return ToolResult(ok=False, error=exc.error, hint=exc.hint)
        except TimeoutError:
            logger.warning("tool %s timed out after %ss", name, tool.timeout)
            return ToolResult(
                ok=False, error="tool timed out", hint="try again or answer without it"
            )
        except Exception:
            # the real error goes to our log only; the model gets no stack trace
            logger.exception("tool %s failed", name)
            return ToolResult(ok=False, error="tool failed", hint="answer without it")

        return ToolResult(ok=True, result=value)


def _build_tool(func: Callable[..., Any], timeout: float, loggable: frozenset[str]) -> Tool:
    name = func.__name__
    description = inspect.getdoc(func)
    if not description:
        raise ValueError(f"tool {name} needs a docstring: the model chooses by it")

    fields: dict[str, Any] = {}
    takes_context = False
    for parameter in inspect.signature(func, eval_str=True).parameters.values():
        if parameter.name == CONTEXT_PARAMETER:
            takes_context = True
            continue
        if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            raise ValueError(f"tool {name} cannot take *args or **kwargs")
        if parameter.annotation is parameter.empty:
            raise ValueError(f"tool {name}: parameter {parameter.name} needs a type")
        default = ... if parameter.default is parameter.empty else parameter.default
        fields[parameter.name] = (parameter.annotation, default)

    args_model: type[BaseModel] = create_model(
        f"{name}_args", __config__=ConfigDict(extra="forbid"), **fields
    )
    unknown = loggable - set(fields)
    if unknown:
        raise ValueError(f"tool {name}: loggable names no argument: {sorted(unknown)}")
    return Tool(name, description, func, args_model, timeout, takes_context, loggable)


def _readable(exc: ValidationError) -> str:
    """`city: Field required` instead of Pydantic's long report (which echoes the input)."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    )
