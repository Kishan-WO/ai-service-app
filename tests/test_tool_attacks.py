"""Dangerous arguments (Day 16, task 7): proof that validation blocks them."""

from pathlib import Path

import pytest

from ai_service.services.tools.builtin import registry as real_tools
from ai_service.services.tools.files import file_registry, read_inside
from ai_service.services.tools.registry import ToolError

SECRET = "API_KEY=do-not-read-me"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "menu.txt").write_text("Poha and tea", encoding="utf-8")
    (tmp_path / "secret.txt").write_text(SECRET, encoding="utf-8")
    return notes


async def test_a_normal_note_is_read(folder: Path) -> None:
    outcome = await file_registry(folder).execute("read_note", {"name": "menu.txt"})

    assert outcome.result == "Poha and tea"


@pytest.mark.parametrize(
    "name",
    [
        "../secret.txt",
        "..\\secret.txt",
        "....//secret.txt",
        "%2e%2e%2fsecret.txt",
        "/etc/passwd",
        "C:\\Windows\\win.ini",
        "\\\\server\\share\\a.txt",
        "menu.txt\x00.png",
        "menu.txt\n../secret.txt",
        "menu.txt\n",
        ".env",
        "menu.txt:stream",
        "a" * 5000 + ".txt",
    ],
)
async def test_path_attacks_are_refused(folder: Path, name: str) -> None:
    outcome = await file_registry(folder).execute("read_note", {"name": name})

    assert outcome.error == "invalid arguments"
    assert SECRET not in f"{outcome.result} {outcome.hint}"


def test_the_second_wall_holds_alone(folder: Path) -> None:
    with pytest.raises(ToolError, match="outside"):
        read_inside(folder.resolve(), "../secret.txt")


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("search_docs", {"query": "pay", "tenant_id": "00000000-0000-0000-0000-000000000002"}),
        ("search_docs", {"query": "pay", "ctx": {"tenant_id": "x"}}),
        ("search_docs", {"query": "pay", "max_results": 100000}),
        ("search_docs", {"query": "x" * 100000}),
        ("get_exchange_rate", {"base": "USD", "quote": "INR", "url": "http://169.254.169.254"}),
        ("get_exchange_rate", {"base": "http://localhost:8000", "quote": "INR"}),
        ("get_exchange_rate", {"base": "USD\n", "quote": "INR"}),
        ("get_current_time", {"command": "rm -rf /"}),
    ],
)
async def test_the_real_tools_refuse(tool: str, arguments: dict[str, object]) -> None:
    outcome = await real_tools.execute(tool, arguments)

    assert outcome.error == "invalid arguments"


def test_the_file_tool_is_not_one_of_the_chat_tools() -> None:
    assert "read_note" not in real_tools.names()
