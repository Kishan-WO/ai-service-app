"""The tool registry (Day 16, task 1)."""

import asyncio
import time
from typing import Annotated, Any, Literal

import pytest
from pydantic import Field

from ai_service.services.tools.registry import ToolRegistry


@pytest.fixture
def registry() -> ToolRegistry:
    tools = ToolRegistry()

    @tools.tool()
    def get_weather(
        city: Annotated[str, Field(min_length=2, description="City name, for example Surat")],
        unit: Literal["celsius", "fahrenheit"] = "celsius",
    ) -> dict[str, str]:
        """Current weather for one city. Use it only for weather questions."""
        return {"city": city, "unit": unit}

    @tools.tool()
    async def search_docs(query: str, ctx: Any) -> str:
        """Search the organisation's own documents."""
        return f"{ctx}:{query}"

    return tools


def test_schema_comes_from_the_function(registry: ToolRegistry) -> None:
    weather = registry.schemas()[0]

    assert weather["name"] == "get_weather"
    assert weather["description"].startswith("Current weather")
    assert weather["parameters"]["required"] == ["city"]
    assert weather["parameters"]["additionalProperties"] is False
    assert weather["parameters"]["properties"]["unit"]["enum"] == ["celsius", "fahrenheit"]


def test_context_is_never_in_the_schema(registry: ToolRegistry) -> None:
    search = registry.schemas()[1]

    assert list(search["parameters"]["properties"]) == ["query"]


async def test_valid_call(registry: ToolRegistry) -> None:
    outcome = await registry.execute("get_weather", {"city": "Surat"})

    assert outcome.ok
    assert outcome.result == {"city": "Surat", "unit": "celsius"}


async def test_context_comes_from_our_code(registry: ToolRegistry) -> None:
    outcome = await registry.execute("search_docs", {"query": "leave"}, ctx="tenant-1")

    assert outcome.result == "tenant-1:leave"


async def test_model_cannot_choose_the_context(registry: ToolRegistry) -> None:
    outcome = await registry.execute(
        "search_docs", {"query": "leave", "ctx": "tenant-2"}, ctx="tenant-1"
    )

    assert not outcome.ok
    assert outcome.error == "invalid arguments"


@pytest.mark.parametrize(
    ("arguments", "field"),
    [
        ({}, "city"),
        ({"city": 5}, "city"),
        ({"city": "Surat", "unit": "kelvin"}, "unit"),
        ({"city": "Surat", "path": "../../etc"}, "path"),
    ],
)
async def test_bad_arguments(registry: ToolRegistry, arguments: dict[str, Any], field: str) -> None:
    outcome = await registry.execute("get_weather", arguments)

    assert outcome.error == "invalid arguments"
    assert outcome.hint is not None and field in outcome.hint


async def test_unknown_tool_lists_the_real_ones(registry: ToolRegistry) -> None:
    outcome = await registry.execute("delete_everything", {})

    assert not outcome.ok
    assert outcome.hint is not None and "get_weather" in outcome.hint


@pytest.mark.parametrize("kind", ["async", "sync"])
async def test_slow_tool_times_out(kind: str) -> None:
    tools = ToolRegistry()

    if kind == "async":

        @tools.tool(timeout=0.01)
        async def slow_async() -> None:
            """Too slow."""
            await asyncio.sleep(1)

    else:

        @tools.tool(timeout=0.01)
        def slow_sync() -> None:
            """Too slow."""
            time.sleep(0.2)

    outcome = await tools.execute(f"slow_{kind}", {})

    assert outcome.error == "tool timed out"


async def test_failure_hides_the_real_error() -> None:
    tools = ToolRegistry()

    @tools.tool()
    def broken() -> None:
        """Always fails."""
        raise RuntimeError("password=secret")

    outcome = await tools.execute("broken", {})

    assert outcome.error == "tool failed"
    assert "secret" not in f"{outcome.error} {outcome.hint}"


def test_duplicate_name_is_refused(registry: ToolRegistry) -> None:
    def get_weather() -> None:
        """Another one."""

    with pytest.raises(ValueError, match="duplicate"):
        registry.tool()(get_weather)


def test_definition_mistakes_fail_at_registration() -> None:
    tools = ToolRegistry()

    def no_docstring(city: str) -> None:
        pass

    def no_type(city) -> None:  # type: ignore[no-untyped-def]
        """Untyped parameter."""

    def open_ended(**anything: str) -> None:
        """Takes anything."""

    for func, message in ((no_docstring, "docstring"), (no_type, "type"), (open_ended, "args")):
        with pytest.raises(ValueError, match=message):
            tools.tool()(func)
