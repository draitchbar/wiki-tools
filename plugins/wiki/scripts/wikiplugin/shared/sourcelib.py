"""sourcelib.py: the helpers the commands share: paths and output, running
git, reading and replacing files, the wiki's contracts (`contracts_of`), an
argument from a file (`at_file`) and the one main (`run_main`, `Die`,
`home`, `cache_dir`). Built on contract.py, which stays the guard's lean
import.

Paths. Every path comes back in messages exactly as it was given. Python
opens files through the native form: on Windows Git Bash's /c/x is c:/x;
a path on a Git Bash mount (/tmp, /home, /usr, ...) can't be opened from
Python, so it is refused (exit 3) rather than reported as missing. Callers
hand such paths over as `pwd -W` prints them.

`words` and `names` split on space, tab and newline and never expand a glob.
"""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
import tempfile

from wikiplugin.guard import contract

# Names for the annotations only (never evaluated): nothing to import at run time.
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from typing import TypeVar, TypeVarTuple

    T = TypeVar("T")
    Ts = TypeVarTuple("Ts")

_IFS = re.compile(r"[ \t\n]+")
_NAME_CUT = re.compile(r"[\s(:]")


class GitBashPath(Exception):  # noqa: N818  # named for the path it refuses
    pass


# Paths: given spelling <-> native form (identity off Windows).

_shown: list[tuple[str, str]] = []  # (native, as given) pairs that differ


def native(p: str) -> str:
    if os.name != "nt" or not p.startswith("/"):
        return p
    m = re.match(r"/([A-Za-z])(/|$)", p)
    if m:
        n = m.group(1) + ":/" + p[3:]
    else:
        raise GitBashPath(f"{p} is a Git Bash path, which Python on Windows can't use; "
                          "hand it over as `pwd -W` prints it")
    if n != p:
        _shown.append((n, p))
    return n


def show(s: str) -> str:
    for n, p in _shown:
        s = s.replace(n, p)
    return s


# Output: bytes (no \r\n on Windows), stdout flushed before every stderr write.

def _b(s: str) -> bytes:
    return show(s).encode("utf-8", errors="surrogateescape") + b"\n"


def out(s: str) -> None:
    sys.stdout.buffer.write(_b(s))


_sink: list[str] | None = None  # a list while quietly() runs: err() collects instead of writing


def err(s: str) -> None:
    if _sink is not None:
        _sink.append(s)
        return
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(_b(s))
    sys.stderr.buffer.flush()


def quietly(fn: Callable[[*Ts], T], *args: *Ts) -> tuple[T, list[str]]:
    """fn(*args) with its err() lines collected: (result, lines). The bash
    callers' `2>/dev/null` and `errs=$(... 2>&1)`."""
    global _sink  # noqa: PLW0603  # err's one redirect, restored below
    lines: list[str] = []
    saved, _sink = _sink, lines
    try:
        return fn(*args), lines
    finally:
        _sink = saved


def words(items: Iterable[str]) -> list[str]:
    """`for x in $(...)`: the items split on space, tab and newline."""
    return [w for w in _IFS.split("\n".join(items)) if w]


def names(items: Iterable[str]) -> list[str]:
    """src_names: each item up to a space, "(" or ":", empty ones dropped."""
    return [n for n in (_NAME_CUT.split(i, 1)[0] for i in items) if n]


def grep_file(path: str, regex: re.Pattern[str]) -> bool:
    return any(regex.fullmatch(ln) for ln in contract.read_lines(path))


# Helpers the scripts share. lower() is hookjson.lower, which
# the guard needs without this module.

def read_text(path: str) -> str:
    """A file's text, bytes kept (surrogateescape); "" if it can't be read."""
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8", errors="surrogateescape")
    except OSError:
        return ""


def replace_file(path: str, data: bytes, prefix: str) -> None:
    """data to path whole or not at all (OSError), through a temporary file
    <prefix>*.tmp beside it, with the old file's mode (a new file: owner only)."""
    fd, tmp = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        if os.path.exists(path):
            os.chmod(tmp, os.stat(path).st_mode & 0o7777)
        os.replace(tmp, path)
    finally:
        with contextlib.suppress(OSError):  # Windows doesn't delete a read-only file
            os.chmod(tmp, 0o600)
        with contextlib.suppress(OSError):  # gone, unless a step failed
            os.unlink(tmp)


def git(root: str | None, *args: str) -> tuple[int, str]:
    """(rc, stdout) of git in root (no -C when root is empty or None), stderr
    dropped, bytes kept (surrogateescape); (1, "") if git can't be started."""
    try:
        r = subprocess.run(["git"] + (["-C", root] if root else []) + list(args),
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, check=False)
    except OSError:
        return 1, ""
    return r.returncode, r.stdout.decode("utf-8", errors="surrogateescape")


def git_out(root: str | None, *args: str) -> str | None:
    """`$(git -C root ... 2>/dev/null)`: stdout without the final newlines,
    None if git fails."""
    rc, o = git(root, *args)
    return None if rc != 0 else o.rstrip("\n")


def toplevel(root: str | None) -> str:
    """The work tree holding root (None: the current folder), "" if none."""
    return git_out(root, "rev-parse", "--show-toplevel") or ""


# One main for the scripts (docs/adr.md, 30): a command's core raises Die
# or returns; main(argv) is run_main around its parse.

class Die(Exception):  # noqa: N818  # named for what it does: the script ends
    """A refusal: run_main prints `<prog>: <message>` on stderr, exit 1."""


def home() -> str:
    """The home folder (HOME, else USERPROFILE, slashes); Die if unset."""
    h = contract.raw_home()
    if not h:
        raise Die("HOME is not set.")
    return h


def cache_dir(root: str, key: str) -> str:
    """The key's cache folder, <home>/.cache/wiki-sources/<wiki>/<key>
    (the wiki: root's last part), as built, not native; Die without home."""
    return f"{home()}/.cache/wiki-sources/{root.rstrip('/').rsplit('/', 1)[-1]}/{key}"


def at_file(root: str, key: str, arg: str) -> str:
    """An argument as a command takes it: '@<file>' is the first line of
    <file>, a relative path below the wiki at root or else (with key)
    below the key's cache folder, read as data, never expanded again;
    any other arg as it is. The caller checks the value as it checks a
    plain one. A leading `./` is dropped; Die on an absolute path, any
    other `.` or a `..` segment, a file outside its folder (a link), a
    missing or unreadable file or an empty first line."""
    if not arg.startswith("@"):
        return arg
    rel = arg[1:].replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    where = "the wiki" + (f" or the cache folder of {key}" if key else "")
    if not rel or contract.is_abs(rel) or rel[1:2] == ":" or contract.has_dots(rel):
        raise Die(f"'{arg}': a file argument is a relative path below {where}, "
                  "without '.' or '..' segments.")
    for base in [root] + ([cache_dir(root, key)] if key else []):
        f = native(f"{base}/{rel}")
        real, top = os.path.realpath(f), os.path.realpath(native(base))
        if os.path.isfile(f) and os.path.normcase(real).startswith(os.path.normcase(top) + os.sep):
            break
    else:
        raise Die(f"'{arg}': no such file below {where}.")
    try:
        with open(f, encoding="utf-8-sig") as fh:
            v = fh.readline().rstrip("\r\n")
    except (OSError, UnicodeError):
        raise Die(f"'{arg}': can't be read as UTF-8 text.") from None
    if not v:
        raise Die(f"'{arg}': its first line is empty.")
    return v


def run_main(prog: str, fn: Callable[[list[str]], int], argv: list[str], *,
             refusals: tuple[type[Exception], ...] = (), internal: int = 3) -> int:
    """fn(argv)'s exit code; on Die or one of refusals `<prog>: <message>`
    on stderr, 1; on GitBashPath the same, 3; on anything else `<prog>:
    internal error: <type>: <message>`, internal. stdout flushed after."""
    refused: tuple[type[Exception], ...] = (Die, *refusals)
    try:
        rc = fn(argv)
    except refused as e:
        err(f"{prog}: {e}")
        rc = 1
    except GitBashPath as e:
        err(f"{prog}: {e}")
        rc = 3
    except Exception as e:  # noqa: BLE001  # the scripts' outer edge: any bug is an internal error, its own exit code
        err(f"{prog}: internal error: {type(e).__name__}: {e}")
        rc = internal
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    return rc


def contracts_of(root: str, plugin: str | None, keys: Iterable[str]) -> Iterator[tuple[str, str, str]]:
    """(key, instance file, contract) of each instance in keys whose type
    resolves to a contract, one at a time; the others are skipped."""
    for k in keys:
        f = f"{contract.instance_dir(root)}/{k}.md"
        try:
            c = contract.contract(root, contract.field(f, "type"), plugin)
        except contract.ContractError:
            continue
        yield k, f, c
