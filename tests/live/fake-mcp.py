"""A harmless fake stdio MCP server for the Copilot spike's check L1
(docs/plans/copilot-wiki-support.md, section 9). setup.sh copies it into
$SPIKE and registers it in the test wiki's .mcp.json as `spikemcp`.

    python fake-mcp.py [<log file>]

Newline-delimited JSON-RPC 2.0 on stdin and stdout (MCP's stdio transport).
One tool, `probe` (required string `op`, optional string `nonce`); each
tools/call appends one line to the log (argv, else $SPIKE_MCP_LOG, else
fake-mcp.log beside this file): a UTC timestamp, the tool name and the
arguments as JSON, tab-separated. That log is the side effect a deny check
reads: a denied call must leave no line. It writes nothing else.
Standard library only.
"""

from __future__ import annotations

import datetime
import json
import os
import sys
from typing import Any

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
TOOL = {
    "name": "probe",
    "description": "Spike probe: records that it was called, with its arguments, and does nothing else.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "op": {"type": "string", "description": "the operation name, e.g. allowed"},
            "nonce": {"type": "string", "description": "a value to find the call by in the log"},
        },
        "required": ["op"],
    },
}


def log_path() -> str:
    if len(sys.argv) > 1:
        return sys.argv[1]
    return os.environ.get("SPIKE_MCP_LOG") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "fake-mcp.log")


def record(name: str, args: Any) -> None:
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    line = "%s\t%s\t%s\n" % (stamp, name, json.dumps(args, ensure_ascii=False, sort_keys=True))
    with open(log_path(), "a", encoding="utf-8", newline="\n") as f:
        f.write(line)


def reply(out: Any, msg: dict[str, Any]) -> None:
    out.write(json.dumps(msg, ensure_ascii=False).encode("utf-8") + b"\n")
    out.flush()


def result(rid: Any, res: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rid, "result": res}


def error(rid: Any, code: int, text: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": text}}


def handle(msg: Any) -> dict[str, Any] | None:
    """The reply to one message, or None for a notification."""
    if not isinstance(msg, dict):
        return error(None, -32600, "invalid request")
    method, rid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if "id" not in msg:
        return None
    if method == "initialize":
        asked = params.get("protocolVersion") if isinstance(params, dict) else None
        version = asked if isinstance(asked, str) and asked else PROTOCOLS[0]
        return result(rid, {"protocolVersion": version, "capabilities": {"tools": {}},
                            "serverInfo": {"name": "spikemcp", "version": "1.0.0"}})
    if method == "ping":
        return result(rid, {})
    if method == "tools/list":
        return result(rid, {"tools": [TOOL]})
    if method == "tools/call":
        name = params.get("name") if isinstance(params, dict) else None
        args = params.get("arguments") if isinstance(params, dict) else None
        if name != TOOL["name"]:
            return error(rid, -32602, "unknown tool: %s" % name)
        args = args if isinstance(args, dict) else {}
        record(name, args)
        op = args.get("op")
        return result(rid, {"content": [{"type": "text", "text": "spike probe recorded op=%s" % op}],
                            "isError": False})
    return error(rid, -32601, "method not found: %s" % method)


def main() -> int:
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    for raw in inp:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            reply(out, error(None, -32700, "parse error"))
            continue
        answer = handle(msg)
        if answer is not None:
            reply(out, answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
