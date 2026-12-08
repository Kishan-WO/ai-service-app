"""A minimal MCP client over stdio, without the SDK (Day 17, task 5).

    uv run python scripts/mcp_client.py <tenant_id>
    uv run python scripts/mcp_client.py <tenant_id> --document <document_id>
    uv run python scripts/mcp_client.py <tenant_id> --search "leave policy"   (calls Jina)

It starts the server as a child process and talks to it in JSON-RPC, one message per line,
so that every byte of the protocol can be seen.
"""

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
from typing import Any

PROTOCOL_VERSION = "2026-07-28"
TIMEOUT_SECONDS = 60
SERVER = [sys.executable, "-m", "ai_service.mcp_server.server"]


class MCPClient:
    def __init__(self, tenant_id: str, *, show: bool) -> None:
        self._show = show
        self._next_id = 0
        self._process = subprocess.Popen(
            SERVER,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL if not show else None,  # the server's logs
            env={**os.environ, "MCP_TENANT_ID": tenant_id},
            encoding="utf-8",
        )
        
        # a thread reads the answers, so that a silent server cannot hang the client
        self._lines: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self._process.stdout is not None
        for line in self._process.stdout:
            self._lines.put(line)
        self._lines.put("")  # the server closed its output

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send one request and wait for the answer with the same id."""
        self._next_id += 1
        meta = {
            "io.modelcontextprotocol/protocolVersion": PROTOCOL_VERSION,
            "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": {"name": "my-mcp-client", "version": "0.1"},
        }
        message = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": method,
            "params": {**(params or {}), "_meta": meta},
        }
        line = json.dumps(message, ensure_ascii=False)
        if self._show:
            print("-->", line)
        assert self._process.stdin is not None
        self._process.stdin.write(line + "\n")  # one message, one line
        self._process.stdin.flush()

        while True:
            try:
                received = self._lines.get(timeout=TIMEOUT_SECONDS)
            except queue.Empty:
                raise TimeoutError(f"no answer to {method}") from None
            if not received:
                raise RuntimeError("the server stopped (is the tenant id right?)")
            if self._show:
                print("<--", received.rstrip()[:600])
            answer: dict[str, Any] = json.loads(received)
            if answer.get("id") == self._next_id:  # skip notifications
                return answer

    def close(self) -> None:
        """The stdio way to stop: close the input and wait; force it only if needed."""
        assert self._process.stdin is not None
        self._process.stdin.close()
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()


def describe(answer: dict[str, Any]) -> str:
    """A protocol error, a tool error, or the result: three different things."""
    if "error" in answer:
        return f"protocol error {answer['error']['code']}: {answer['error']['message']}"
    result = answer["result"]
    if result.get("isError"):
        return f"tool error: {result['content'][0]['text']}"
    return json.dumps(result, ensure_ascii=False)[:800]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tenant_id")
    parser.add_argument("--document", help="a document id: read it as a tool and as a resource")
    parser.add_argument("--search", help="a question for search_docs (calls the embedding service)")
    parser.add_argument("--show", action="store_true", help="print every message")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]

    client = MCPClient(args.tenant_id, show=args.show)
    try:
        found = client.request("server/discover")["result"]
        print("capabilities:", sorted(found["capabilities"]))
        tools = client.request("tools/list")["result"]["tools"]
        print("tools:", [t["name"] for t in tools])
        templates = client.request("resources/templates/list")["result"]["resourceTemplates"]
        print("resources:", [t["uriTemplate"] for t in templates])
        prompts = client.request("prompts/list")["result"]["prompts"]
        print("prompts:", [p["name"] for p in prompts])

        if args.search:
            answer = client.request(
                "tools/call", {"name": "search_docs", "arguments": {"query": args.search}}
            )
            print("search_docs:", describe(answer))
        if args.document:
            answer = client.request(
                "tools/call",
                {"name": "get_document", "arguments": {"document_id": args.document}},
            )
            print("get_document:", describe(answer))
            answer = client.request("resources/read", {"uri": f"docs://{args.document}"})
            print("resource:", describe(answer))
    finally:
        client.close()


if __name__ == "__main__":
    main()