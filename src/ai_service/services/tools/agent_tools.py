"""The tools of the agent: the safe ones of /chat, and the risky ones that need an approval.

The two registries stay apart, so a risky tool can never reach /chat by accident. This class only
puts them side by side for the agent, and says which names need a person's approval.
"""

from typing import Any

from ai_service.services.tools.builtin import registry as safe_registry
from ai_service.services.tools.registry import ToolRegistry, ToolResult
from ai_service.services.tools.tickets import RISKY_TOOLS, risky_registry


class AgentTools:
    """It offers the four methods of a ToolSet, plus `needs_approval`."""

    def __init__(self, safe: ToolRegistry, risky: ToolRegistry, needs_approval: frozenset[str]):
        unknown = needs_approval - set(risky.names())
        if unknown:
            raise ValueError(f"needs_approval names a tool that is not risky: {sorted(unknown)}")
        if set(safe.names()) & set(risky.names()):
            raise ValueError("a tool is in both registries")
        self._safe = safe
        self._risky = risky
        self._needs_approval = needs_approval

    def names(self) -> list[str]:
        return [*self._safe.names(), *self._risky.names()]

    def schemas(self) -> list[dict[str, Any]]:
        return [*self._safe.schemas(), *self._risky.schemas()]

    def needs_approval(self, name: str) -> bool:
        return name in self._needs_approval

    def _owner(self, name: str) -> ToolRegistry:
        return self._risky if name in self._risky.names() else self._safe

    def describe_arguments(self, name: str, raw_args: dict[str, Any] | None) -> dict[str, Any]:
        return self._owner(name).describe_arguments(name, raw_args)

    async def execute(
        self, name: str, raw_args: dict[str, Any], ctx: object | None = None
    ) -> ToolResult:
        return await self._owner(name).execute(name, raw_args, ctx)


AGENT_TOOLS = AgentTools(safe_registry, risky_registry, RISKY_TOOLS)