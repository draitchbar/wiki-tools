"""wc_mcp.py: the MCP protocol the wiki-context server speaks over stdio.

One JSON-RPC message a line, in and out: initialize, ping, tools/list and
tools/call, for whatever Handler it is given; it knows no wiki. A client may
send a newer protocol's probe (server/discover) first: it gets `Method not
found` like any other method, and goes on with initialize. No message ends
the loop; only the end of input or a client that is gone does.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from wc_pages import one_line

NAME = "wiki-context"
PROTOCOLS = ("2025-11-25", "2025-06-18", "2024-11-05")  # the first is the default
MAX_LINE = 1024 * 1024
NAME_CHARS = 100
PARSE, INVALID, NO_METHOD, BAD_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603

_Id = str | int | float


@dataclass(frozen=True)
class Client:
    name: str
    version: str
    protocol: str  # the version agreed


@dataclass(frozen=True)
class Reply:
    text: str
    is_error: bool = False


class Handler(Protocol):
    tools: Sequence[Mapping[str, object]]
    instructions: str
    version: str  # serverInfo's

    def start(self, client: Client) -> None: ...  # never raises
    def call(self, name: str, arguments: object) -> Reply | None: ...  # None: no such tool
    def end(self) -> None: ...  # never raises


class Lines(Protocol):
    def readline(self, limit: int, /) -> bytes: ...


class Out(Protocol):
    def write(self, data: bytes, /) -> object: ...
    def flush(self) -> object: ...


@dataclass(frozen=True)
class _Request:
    id: _Id
    method: str
    params: object


@dataclass(frozen=True)
class _Answer:
    line: bytes  # b"" for a message that gets none
    client: Client | None = None  # initialize's


def _encoded(message: Mapping[str, object]) -> bytes:
    """One line. ASCII, whose escapes also carry half of a surrogate pair."""
    return json.dumps(message, separators=(",", ":")).encode("ascii") + b"\n"


def _result(request: _Request, result: Mapping[str, object]) -> bytes:
    return _encoded({"jsonrpc": "2.0", "id": request.id, "result": result})


def _error(id_: _Id | None, code: int, message: str) -> bytes:
    return _encoded({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}})


def _usable_id(value: object) -> _Id | None:
    """value when it can be a request's id. isfinite is for floats only: it
    raises for a huge integer."""
    if isinstance(value, bool) or (isinstance(value, float) and not math.isfinite(value)):
        return None
    return value if isinstance(value, str | int | float) else None


def _read(line: bytes) -> _Request | bytes:
    """line's request, or the answer to a line that holds none (b"" for a
    notification and for an answer to a request never sent). Decoded first:
    given bytes, json.loads takes UTF-16 too."""
    try:
        message = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError):
        return _error(None, PARSE, "Parse error")
    if isinstance(message, list):
        return _error(None, INVALID, "Batches are not supported")
    if not isinstance(message, dict):
        return _error(None, INVALID, "Invalid request")
    if "method" not in message and ("result" in message or "error" in message):
        return b""
    id_, method = _usable_id(message.get("id")), message.get("method")
    if message.get("jsonrpc") != "2.0" or not isinstance(method, str) or ("id" in message and id_ is None):
        return _error(id_, INVALID, "Invalid request")
    return b"" if id_ is None else _Request(id_, method, message.get("params"))


def _text(of: object, key: str) -> str:
    """of's text at key, "" when it isn't there or isn't one."""
    value = of.get(key) if isinstance(of, dict) else None
    return value if isinstance(value, str) else ""


def _client(params: object) -> Client:
    info = params.get("clientInfo") if isinstance(params, dict) else None
    asked = _text(params, "protocolVersion")
    return Client(_text(info, "name"), _text(info, "version"), asked if asked in PROTOCOLS else PROTOCOLS[0])


def _initialized(request: _Request, handler: Handler) -> _Answer:
    client = _client(request.params)
    return _Answer(_result(request, {
        "protocolVersion": client.protocol, "capabilities": {"tools": {}},
        "serverInfo": {"name": NAME, "version": handler.version}, "instructions": handler.instructions}), client)


def _called(request: _Request, handler: Handler) -> bytes:
    params = request.params
    if not isinstance(params, dict) or not isinstance(name := params.get("name"), str):
        return _error(request.id, BAD_PARAMS, "Invalid params")
    reply = handler.call(name, params.get("arguments"))
    if reply is None:
        return _error(request.id, BAD_PARAMS, f"Unknown tool: {one_line(name[:NAME_CHARS])}")
    return _result(request, {"content": [{"type": "text", "text": reply.text}], "isError": reply.is_error})


def _handled(request: _Request, handler: Handler) -> _Answer:
    match request.method:
        case "initialize":
            return _initialized(request, handler)
        case "ping":
            return _Answer(_result(request, {}))
        case "tools/list":
            return _Answer(_result(request, {"tools": list(handler.tools)}))
        case "tools/call":
            return _Answer(_called(request, handler))
        case _:
            return _Answer(_error(request.id, NO_METHOD, "Method not found"))


def _answer(line: bytes, handler: Handler) -> _Answer:
    request = _read(line)
    if isinstance(request, bytes):
        return _Answer(request)
    try:
        return _handled(request, handler)
    except Exception:  # noqa: BLE001  (one bad message never ends the server)
        return _Answer(_error(request.id, INTERNAL, "Internal error"))


def _too_long(line: bytes, lines: Lines) -> bool:
    """Whether line is only the start of one over MAX_LINE; the rest of it is
    then read and dropped."""
    if len(line) <= MAX_LINE or line.endswith(b"\n"):
        return False
    while (more := lines.readline(MAX_LINE)) and not more.endswith(b"\n"):
        pass
    return True


def _sent(out: Out, line: bytes) -> bool:
    """False when the client is gone (on Windows an EINVAL, no BrokenPipeError)."""
    try:
        out.write(line)
        out.flush()
    except OSError:
        return False
    return True


def serve(lines: Lines, out: Out, handler: Handler) -> bool:
    """Answers each line until the end of input (True) or until the client is
    gone (False). handler.start comes after the reply to the first initialize:
    it may be slow, and must not hold up the handshake."""
    started = False
    try:
        while line := lines.readline(MAX_LINE + 1):
            if _too_long(line, lines):
                answer = _Answer(_error(None, PARSE, "Parse error"))
            else:
                answer = _answer(line, handler) if line.strip() else _Answer(b"")
            if answer.line and not _sent(out, answer.line):
                return False
            if answer.client and not started:
                started = True
                handler.start(answer.client)
        return True
    finally:
        handler.end()
