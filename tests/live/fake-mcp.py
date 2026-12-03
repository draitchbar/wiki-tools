"""A harmless fake MCP server for the live checks (tests/live/README.md):
L1 of docs/plans/copilot-wiki-support.md, section 9, and the Copilot-readers
spike (docs/plans/copilot-readers.md, section 4: S1, S2, S6). setup.sh
copies it into $SPIKE and registers it in the test wiki's .mcp.json as
`spikemcp`.

    python fake-mcp.py [<log file> [<label> [<arg>...]]]    stdio
    python fake-mcp.py --http <port> <log file>             HTTP

stdio: newline-delimited JSON-RPC 2.0 on stdin and stdout (MCP's stdio
transport). HTTP: a minimal streamable-HTTP server on 127.0.0.1:<port>
(POST /mcp, JSON replies only) that logs, per request, the Authorization
and X-Spike headers it received (S6: was "${VAR}" in a project .mcp.json's
headers expanded?). The log keeps the header values as received: give it
made-up values only, never a real token.

Two tools, always both in tools/list (L1's `spikemcp` included): `probe`
(required string `op`, optional string `nonce`) and `executeRead`
(`name`, `cloudId`, `inputs`), shaped like the Atlassian dispatcher, so a
capture shows where a dispatcher's `name` sits (S2).
Each tools/call appends one line to the log (argv, else $SPIKE_MCP_LOG,
else fake-mcp.log beside this file): a UTC timestamp, the tool name and
the arguments as JSON, tab-separated. That log is the side effect a deny
check reads: a denied call must leave no line.

With a <label> (several servers in one config, e.g. one per name form for
S1), every line gets the label after the timestamp, and the server also
logs a `start` line (the <arg>s, which show whether "${VAR}" in args was
expanded, and $SPIKE_L6_ECHO, for "${VAR}" in env) and one line per
tools/list. Give each server its own log file: on Windows several
processes appending to one file garble its lines.
Standard library only.
"""

from __future__ import annotations

import datetime
import http.server
import json
import os
import sys
from typing import Any

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
TOOLS = [
    {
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
    },
    {
        "name": "executeRead",
        "description": "Spike dispatcher: runs a named read-only operation (records the call, does nothing else).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "the operation's name"},
                "cloudId": {"type": "string", "description": "the site id"},
                "inputs": {"type": "object", "description": "the operation's inputs"},
            },
            "required": ["name", "cloudId"],
        },
    },
]
NAMES = {t["name"] for t in TOOLS}
LOG = ""
LABEL = ""


def record(*fields: Any) -> None:
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    parts = [stamp] + ([LABEL] if LABEL else [])
    parts += [f if isinstance(f, str) else json.dumps(f, ensure_ascii=False, sort_keys=True)
              for f in fields]
    with open(LOG, "a", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(parts) + "\n")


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
        version = asked if asked in PROTOCOLS else PROTOCOLS[0]
        return result(rid, {"protocolVersion": version, "capabilities": {"tools": {}},
                            "serverInfo": {"name": "spikemcp", "version": "1.0.0"}})
    if method == "ping":
        return result(rid, {})
    if method == "tools/list":
        if LABEL:
            record("tools/list")
        return result(rid, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name") if isinstance(params, dict) else None
        args = params.get("arguments") if isinstance(params, dict) else None
        if name not in NAMES:
            return error(rid, -32602, "unknown tool: %s" % name)
        args = args if isinstance(args, dict) else {}
        record(name, args)
        text = "spike probe recorded op=%s" % args.get("op") if name == "probe" else "spike %s recorded" % name
        return result(rid, {"content": [{"type": "text", "text": text}], "isError": False})
    return error(rid, -32601, "method not found: %s" % method)


def stdio() -> int:
    if LABEL:
        record("start", sys.argv[3:], "SPIKE_L6_ECHO=" + os.environ.get("SPIKE_L6_ECHO", "<unset>"))
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    for raw in inp:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            answer: dict[str, Any] | None = error(None, -32700, "parse error")
        else:
            answer = handle(msg)
        if answer is not None:
            out.write(json.dumps(answer, ensure_ascii=False).encode("utf-8") + b"\n")
            out.flush()
    return 0


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a: Any) -> None:
        pass

    def headers_seen(self) -> list[str]:
        return ["auth=" + self.headers.get("Authorization", "<none>"),
                "x-spike=" + self.headers.get("X-Spike", "<none>")]

    def do_GET(self) -> None:
        record("GET", self.path, *self.headers_seen())
        self.send_response(405)
        self.end_headers()

    def do_DELETE(self) -> None:
        self.send_response(405)
        self.end_headers()

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:
            msg = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            msg = None
        method = msg.get("method") if isinstance(msg, dict) else None
        record("POST", self.path, str(method), *self.headers_seen())
        answer = handle(msg) if not isinstance(msg, list) else None
        if answer is None:
            self.send_response(202)
            self.end_headers()
            return
        data = json.dumps(answer).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if method == "initialize":
            self.send_header("Mcp-Session-Id", "spike-session-1")
        self.end_headers()
        self.wfile.write(data)


def main() -> int:
    global LOG, LABEL
    if sys.argv[1:2] == ["--http"]:
        LOG, LABEL = sys.argv[3], "http"
        record("listen", sys.argv[2])
        http.server.HTTPServer(("127.0.0.1", int(sys.argv[2])), Handler).serve_forever()
        return 0
    LOG = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SPIKE_MCP_LOG") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "fake-mcp.log")
    LABEL = sys.argv[2] if len(sys.argv) > 2 else ""
    return stdio()


if __name__ == "__main__":
    sys.exit(main())
