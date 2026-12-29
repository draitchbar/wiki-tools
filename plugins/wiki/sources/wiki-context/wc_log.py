"""wc_log.py: the wiki-context server's call log, one JSON object a line.

What each line holds (the records), where the log is (target) and how a line
gets there (append) and back (read). Several servers write one log at once,
so a lock file guards every write and rotation: Windows' append is a seek and
a write, and loses lines without it. A log that can't be written is a reason
returned, never an exception, and a reason never names a path. No line holds
a page's text, and one from outside the server's repositories only that a
call was refused.
"""

from __future__ import annotations

import errno
import json
import os
import re
import sys
import time
import unicodedata
from collections.abc import Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import TYPE_CHECKING

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

if TYPE_CHECKING:
    from collections.abc import Iterator

ENV, OFF = "WIKI_CONTEXT_LOG", "off"
CALLS, SOURCE_CALLS, LOCK = "calls.jsonl", "source-calls.jsonl", "calls.lock"
SOURCE_CLIENT = "wiki-context-source"
UNCONFIGURED = "unconfigured"
MAX_BYTES = 5 * 1024 * 1024
LOCK_WAIT = 1.0  # seconds append waits for a held lock
LOCK_REST = 60.0  # seconds a process doesn't wait after it gave up once
LOCK_RETRY = 0.01  # seconds between two tries
LOCKED = "the log is locked"
TEXT_CHARS, LIST_ITEMS = 200, 20
NAME_CHARS = 80

E_ENV = f"{ENV} is not an absolute folder"
E_NO_HOME = "HOME is not set"
E_SHORT = "only part of the line could be written"

_OLD = ".1"  # the suffix of the file a rotation keeps
_BINARY = getattr(os, "O_BINARY", 0)  # only Windows has it, and needs it to keep "\n"
_PRIVATE_FILE, _PRIVATE_FOLDER = 0o600, 0o700
_HELD = (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK)
_NOT_IN_NAME = re.compile(r"[^\w.-]+")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_DEVICE = re.compile(r"(?:con|nul|aux|prn|(?:com|lpt)[1-9\u00b9\u00b2\u00b3])(?:\..*)?", re.IGNORECASE)


@dataclass(frozen=True)
class Target:
    folder: str  # "" for no log
    why: str = ""  # why there is none; "" when it is off or fine


@dataclass(frozen=True)
class Session:
    id: str  # 8 hex, random per process
    pid: int
    client: str = ""
    client_version: str = ""
    protocol: str = ""


@dataclass(frozen=True)
class Seen:
    """Where a call came from; folder is the same in all a repository's worktrees."""

    folder: str = ""
    branch: str = ""
    head: str = ""


@dataclass(frozen=True)
class Outcome:
    outcome: str  # "ok", "empty" or "error"
    commit: str = ""
    pages: tuple[str, ...] = ()
    tiers: tuple[int, ...] = ()
    cut: bool = False
    error: str = ""
    ms: int = 0


def home(env: Mapping[str, str], windows: bool) -> str:
    """The user's home folder, "" when unset. On Windows USERPROFILE first:
    only some shells set HOME there, and the log is one folder."""
    if windows:
        return (env.get("USERPROFILE") or env.get("HOME") or "").replace("\\", "/")
    return env.get("HOME", "")


def _cut_name(name: str) -> str:
    return name.strip(".- ")[:NAME_CHARS].rstrip(".- ")


def safe_name(name: str) -> str:
    """name as a folder name every system takes."""
    kept = _cut_name(_NOT_IN_NAME.sub("-", unicodedata.normalize("NFC", name)))
    return (_cut_name(f"_{kept}") if _DEVICE.fullmatch(kept) else kept) or UNCONFIGURED


def _is_absolute(folder: str) -> bool:
    """os.path.isabs, but on Windows only with a drive or share: Python 3.13
    stopped calling `/logs` absolute there."""
    return os.path.isabs(folder) and (sys.platform != "win32" or bool(os.path.splitdrive(folder)[0]))


def target(env: Mapping[str, str], name: str) -> Target:
    """The log folder of the wiki called name."""
    given = env.get(ENV, "").strip()
    if given.lower() == OFF:
        return Target("")
    if given:
        return Target(given) if _is_absolute(given) else Target("", E_ENV)
    where = home(env, windows=sys.platform == "win32")
    if not _is_absolute(where):  # a relative one could put the log in the code repository
        return Target("", E_NO_HOME)
    return Target(f"{where}/.cache/wiki-context/{safe_name(name)}")


def file_for(client: str) -> str:
    """The log file for a client: another wiki's reads have their own."""
    return SOURCE_CALLS if client == SOURCE_CLIENT else CALLS


def _cut(text: str) -> str:
    return text if len(text) <= TEXT_CHARS else f"{text[:TEXT_CHARS]}…"


def _json_type(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return "number"
    return "array" if isinstance(value, (list, tuple)) else "object"


def _cut_item(value: object) -> object:
    if isinstance(value, str):
        return _cut(value)
    return value if isinstance(value, bool) else _json_type(value)


def _cut_argument(value: object) -> object:
    if isinstance(value, (list, tuple)):
        return [_cut_item(item) for item in value[:LIST_ITEMS]]
    return _cut_item(value)


def start_record(time: str, session: Session, seen: Seen, commit: str) -> dict[str, object]:
    return {"event": "start", "time": time, "session": session.id, "pid": session.pid,
            "client": _cut(session.client), "client_version": _cut(session.client_version),
            "protocol": _cut(session.protocol),
            "folder": seen.folder, "branch": seen.branch, "head": seen.head, "commit": commit}


def outside_start(time: str) -> dict[str, object]:
    return {"event": "start", "time": time, "outside": True}


def call_record(time: str, session: Session, seen: Seen, call: tuple[str, Mapping[str, object]],
                outcome: Outcome) -> dict[str, object]:
    """call: the tool and its arguments, only ones the tool has. An error is
    logged up to its first `;`: what follows can list a page's headings."""
    tool, arguments = call
    return {"event": "call", "time": time, "session": session.id, "pid": session.pid, "tool": tool,
            "arguments": {name: _cut_argument(value) for name, value in arguments.items()},
            "folder": seen.folder, "branch": seen.branch, "head": seen.head,
            "commit": outcome.commit, "pages": list(outcome.pages), "tiers": list(outcome.tiers),
            "cut": outcome.cut, "ms": outcome.ms, "outcome": outcome.outcome,
            "error": _cut(outcome.error.partition(";")[0])}


def outside_call(time: str, tool: str) -> dict[str, object]:
    return {"event": "call", "time": time, "tool": tool, "outcome": "error", "outside": True}


def end_record(time: str, session: Session) -> dict[str, object]:
    return {"event": "end", "time": time, "session": session.id, "pid": session.pid}


def _reason(error: OSError) -> str:
    """Why, without the path the exception's own text names."""
    return error.strerror or type(error).__name__


def _lock_once(fd: int) -> None:
    if sys.platform == "win32":
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fd: int) -> None:
    if sys.platform == "win32":
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)


def _try_lock(fd: int) -> str:
    """"" when fd now holds the lock, LOCKED when another does, or the error."""
    try:
        _lock_once(fd)
    except OSError as e:
        return LOCKED if e.errno in _HELD else _reason(e)
    return ""


def _wait_lock(fd: int, wait: float) -> str:
    """_try_lock, again while another holds it, for wait seconds."""
    give_up = time.monotonic() + wait
    while (why := _try_lock(fd)) == LOCKED and time.monotonic() < give_up:
        time.sleep(LOCK_RETRY)
    return why


def _open_lock(folder: str, create: int) -> tuple[int, str]:
    """The lock file's descriptor, or -1 and why not. Apart from locking it:
    on Windows both fail with EACCES, and only a held lock is worth a wait."""
    try:
        return os.open(os.path.join(folder, LOCK), os.O_RDWR | create, _PRIVATE_FILE), ""
    except OSError as e:
        return -1, _reason(e)


@contextmanager
def _locked(folder: str, wait: float, create: int) -> Iterator[str]:
    """"" while this process holds the folder's lock, else why it doesn't."""
    fd, why = _open_lock(folder, create)
    if why:
        yield why
        return
    try:
        why = _wait_lock(fd, wait)
        yield why
    finally:
        if not why:
            with suppress(OSError):  # closing releases it too, on Windows only some time later
                _unlock(fd)
        os.close(fd)


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except FileNotFoundError:
        return 0


def _ends_whole(path: str) -> bool:
    """False when the file's last line has no newline: its write was cut off."""
    if not _size(path):
        return True
    with open(path, "rb") as f:
        f.seek(-1, os.SEEK_END)
        return f.read(1) == b"\n"


def _write(path: str, line: bytes) -> str:
    """line at the end of path, rotated first when it would grow past
    MAX_BYTES; "" or why not. The caller holds the lock."""
    size = _size(path)
    if size and size + len(line) > MAX_BYTES:
        with suppress(OSError):  # a reader has it open: append on
            os.replace(path, path + _OLD)
    data = line if _ends_whole(path) else b"\n" + line
    fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | _BINARY, _PRIVATE_FILE)
    try:
        return "" if os.write(fd, data) == len(data) else E_SHORT
    finally:
        os.close(fd)


def append(folder: str, file: str, record: Mapping[str, object], wait: float = LOCK_WAIT) -> str:
    """record as one line of folder/file; "" or why not, never a path. A lock
    still held after wait seconds (0: one try) loses the line."""
    line = json.dumps(record, separators=(",", ":")).encode("ascii") + b"\n"
    try:
        os.makedirs(folder, mode=_PRIVATE_FOLDER, exist_ok=True)
        with _locked(folder, wait, os.O_CREAT) as why:
            return why or _write(os.path.join(folder, file), line)
    except OSError as e:
        return _reason(e)


def _lines(path: str) -> tuple[list[bytes], int]:
    """The file's lines, and 1 when it is there but can't be read."""
    try:
        with open(path, "rb") as f:
            return [line for line in f.read().split(b"\n") if line], 0
    except FileNotFoundError:
        return [], 0
    except OSError:
        return [], 1


def _record(line: bytes) -> dict[str, object] | None:
    """The line's object, None when it isn't one with an event and a log's time."""
    try:
        found = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(found, dict):
        return None
    event, when = found.get("event"), found.get("time")
    return found if isinstance(event, str) and isinstance(when, str) and _TIME.fullmatch(when) else None


def read(folder: str, file: str) -> tuple[tuple[dict[str, object], ...], int]:
    """folder/file's records, the rotated file's first, and how many lines
    aren't one (a file that can't be read counts as one line). Under the lock,
    so no rotation comes between the two files; without it when it stays held.
    Creates nothing."""
    path = os.path.join(folder, file)
    with _locked(folder, LOCK_WAIT, 0):
        parts = [_lines(path + _OLD), _lines(path)]
    lines = [line for found, _ in parts for line in found]
    records = tuple(record for line in lines if (record := _record(line)) is not None)
    return records, len(lines) - len(records) + sum(failed for _, failed in parts)
