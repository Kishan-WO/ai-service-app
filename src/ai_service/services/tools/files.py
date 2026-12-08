"""A file reading tool, made to be attacked (Day 16, task 7).

It is NOT one of the tools of /chat. It exists to prove that a path chosen by a model cannot
leave its folder. Two separate walls:
    1. the argument's pattern: no slash, no backslash, no leading dot, only `name.txt`
    2. the resolved path must still be inside the folder (a link inside could point out)
"""

from pathlib import Path
from typing import Annotated

from pydantic import Field

from ai_service.services.tools.registry import ToolError, ToolRegistry

NOTE_NAME = r"^[a-z0-9][a-z0-9_-]{0,40}\.txt$"
MAX_NOTE_CHARACTERS = 2000


def file_registry(root: Path) -> ToolRegistry:
    """The folder comes from our code; the model only names a file in it."""
    registry = ToolRegistry()
    folder = root.resolve()

    @registry.tool(timeout=5)
    def read_note(
        name: Annotated[
            str, Field(pattern=NOTE_NAME, description="File name only, for example menu.txt")
        ],
    ) -> str:
        """Read one text note from the notes folder."""
        return read_inside(folder, name)

    return registry


def read_inside(folder: Path, name: str) -> str:
    """The second wall: it holds even if a name got past the pattern."""
    target = (folder / name).resolve()
    if not target.is_relative_to(folder):
        raise ToolError("that file is outside the notes folder", "use a file name from the folder")
    if not target.is_file():
        raise ToolError("no such note", "check the name")
    return target.read_text(encoding="utf-8")[:MAX_NOTE_CHARACTERS]
