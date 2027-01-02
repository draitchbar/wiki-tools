"""decode_download.py: turn a reader's base64 download into a file in the
wiki's source cache (docs/adr.md, 4).

  wiki.py decode-download [--raw] <key> "<input file>" "<path below the folder>"

With --raw, <input file> is already the file itself (Claude Code saves a
reader's binary download as raw bytes, e.g. tool-results/*.bin) and is
copied unchanged; nothing is decoded. Without it, the input is base64.
There is no guessing: a raw text file can be valid base64.

Any positional may be '@<file>' (sourcelib.at_file): the value is the
first line of <file>, a relative path below the wiki or the key's cache
folder (for <key>: below the wiki), for a value the call form can't carry
(Claude's absolute tool-results/*.bin path, a name with ( ) ' & !, a
leading /); it is then checked as below.

A relative <input file> is a path below the wiki's top folder or, if no
such file is there, below the key's cache folder
(~/.cache/wiki-sources/<wiki>/<key>/); `.` and `..` segments are refused,
a leading ./ is dropped. An absolute one (`/x`, `~/x` taken literally,
`C:/x`) is taken as it is. Copilot CLI's saved tool output (a result
over about 20 KB, written to <temp>/<ms>-copilot-tool-output-<32 hex>.txt
or, since 1.0.129 at the latest, to <temp>/copilot-<uuid>/ under that name,
and deleted when the session ends) is passed by that bare name: if neither
folder has it, it is read from the temp folder (TMPDIR, TEMP, TMP, then
Python's temp folder, /tmp on POSIX), only a file of that name directly
in it or in such a copilot-<uuid> folder (no link out or to another name);
nothing else is ever read from there.

<input file> is either plain base64 (written with Write; line breaks and
spaces are ignored) or a tool result Claude Code or Copilot CLI saved to
disk because it was too large: JSON with a "content" or "base64Content" field, possibly
nested as a JSON string inside another JSON value (e.g. [{"type": "text",
"text": "{\"content\": \"...\"}"}]). The longest such string wins. A file
that isn't valid JSON but has such a field (cut off, say) is read as
the bash version did: the longest run of base64 characters after it,
backslashes dropped. The decoded file goes to
~/.cache/wiki-sources/<wiki>/<key>/<path below the folder>, never anywhere
else, and is overwritten if it exists. On every system each of : ? " * < > |
in that path, which Windows refuses in a name, becomes -.

Every failure: `decode-download: <message>` on stderr, exit 1 (an internal
error too). Success: `decode-download: wrote <dest> (<n> bytes)` on stdout,
exit 0. Paths in messages stay as the caller gave them; one built from the
home folder is spelled as Python spells it (Windows: C:/Users/..., not Git
Bash's /c/Users/...); with neither HOME nor USERPROFILE set, it is
refused. On Windows a Git Bash mount path (/tmp/...) is refused: pass it
as `pwd -W` prints it.

Run it from inside a wiki (any directory of its git repo).
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import json
import os
import re
import shutil
import tempfile

from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib
from wikiplugin.shared.sourcelib import Die

# Names for the annotations only (never evaluated): nothing to import at run time.
TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterator

USAGE = ("usage: {wiki} decode-download [--raw] <key> '<input file>' '<path below the folder>' "
         "(any may be '@<file>')")
_B64 = re.compile(r"[A-Za-z0-9+/]*=*", re.ASCII)
_SPACE = re.compile(r"\s+")
_KEYS = ("content", "base64Content")
_CONTENT = re.compile(r'(?:base64C|c)ontent\\*"\s*:\s*\\*"([A-Za-z0-9+/=\\]*)')
_WINDOWS_REFUSES = re.compile(r'[:?"*<>|]')
_DRIVE = re.compile(r"[A-Za-z]:", re.ASCII)
_SAVED = re.compile(r"[0-9]+-copilot-tool-output-[0-9a-fA-F]{32}\.txt", re.ASCII)
_SESSION = re.compile(r"copilot-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", re.ASCII)


def _contents(v: object) -> Iterator[str]:
    """Every string under a "content" or "base64Content" key, also inside
    JSON held in strings."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k in _KEYS and isinstance(x, str):
                yield x
            yield from _contents(x)
    elif isinstance(v, list):
        for x in v:
            yield from _contents(x)
    elif isinstance(v, str):
        s = v.strip()
        if s[:1] in ("{", "[") and any(k in s for k in _KEYS):
            with contextlib.suppress(ValueError):
                yield from _contents(json.loads(s))


def find_b64(text: str) -> str:
    """The base64 text in an input file ("" if none)."""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, (dict, list)):
        return max((_SPACE.sub("", c) for c in _contents(data)), key=len, default="")
    if _CONTENT.search(text):
        return max((m.group(1).replace("\\", "") for m in _CONTENT.finditer(text)),
                   key=len, default="")
    return _SPACE.sub("", text)


def decode(src: str, dest: str) -> tuple[int, int]:
    """Find the base64 in src and write it decoded to dest (native paths):
    (0, bytes written); (4, 0) no base64 content found; (5, 0) not base64;
    (6, 0) decoding failed (dest removed)."""
    with open(src, "rb") as fh:
        text = fh.read().decode("utf-8", errors="replace")
    b64 = find_b64(text)
    if not b64:
        return 4, 0
    if not _B64.fullmatch(b64):
        return 5, 0
    # Missing "=" padding is accepted, as GNU base64 -d did.
    if len(b64) % 4 and not b64.endswith("="):
        b64 += "=" * (-len(b64) % 4)
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        if os.path.isfile(dest):
            os.remove(dest)
        return 6, 0
    with open(dest, "wb") as fh:
        fh.write(raw)
    return 0, len(raw)


def nat(p: str) -> str:
    """p as Python opens it; Die on a Git Bash mount path (Windows)."""
    try:
        return sourcelib.native(p)
    except sourcelib.GitBashPath as e:
        raise Die(str(e)) from None


def _segments_ok(rel: str) -> bool:
    s = "/%s/" % rel
    return s != "//" and "/./" not in s and "/../" not in s


def _temp_dirs() -> Iterator[str]:
    """The temp folders, as given: TMPDIR, TEMP, TMP, then (only when asked
    for, skipped if it fails) Python's, then /tmp on POSIX."""
    yield from (os.environ[k] for k in ("TMPDIR", "TEMP", "TMP") if os.environ.get(k))
    with contextlib.suppress(OSError):
        yield tempfile.gettempdir()
    if os.name != "nt":
        yield "/tmp"


def _session_dirs(top: str) -> list[str]:
    """Copilot CLI's session folders (copilot-<uuid>) in temp folder top."""
    try:
        return sorted(d for d in os.listdir(top) if _SESSION.fullmatch(d))
    except OSError:
        return []


def saved_output(name: str) -> tuple[str | None, list[str]]:
    """Copilot CLI's saved tool output name, a file of that name directly in
    a temp folder or one of its session folders (resolved, so no link out
    or to another name, and 8.3 names compare), or None; and each temp
    folder looked in, as given, once."""
    tried: list[str] = []
    seen: set[str] = set()
    for d in _temp_dirs():
        top = os.path.realpath(d)
        if os.path.normcase(top) in seen:
            continue
        seen.add(os.path.normcase(top))
        tried.append(d)
        for folder in (top, *(os.path.join(top, s) for s in _session_dirs(top))):
            f = os.path.realpath(os.path.join(folder, name))
            if (os.path.isfile(f) and _SAVED.fullmatch(os.path.basename(f))
                    and os.path.normcase(os.path.dirname(f)) == os.path.normcase(folder)):
                return f, tried
    return None, tried


def input_file(root: str, key: str, inp: str, cmd: str = "decode-download") -> str:
    """The input file: a relative inp below the wiki at root, else below
    key's cache folder, then (Copilot CLI's saved tool output, by bare
    name) a temp folder; an absolute one as it is. Die if refused or not a
    file (a saved output gone: run cmd in the same session)."""
    if not contract.is_abs(inp):
        saved = _SAVED.fullmatch(inp)
        irel = inp.replace("\\", "/")
        while irel.startswith("./"):
            irel = irel[2:]
        if not _segments_ok(irel):
            raise Die("the input file must be a path below the wiki or the cache folder of %s, "
                      "without '.' or '..' segments." % key)
        inp = "%s/%s" % (root, irel)
        if not os.path.isfile(nat(inp)):
            inp = "%s/%s" % (sourcelib.cache_dir(root, key), irel)
        if saved and not os.path.isfile(nat(inp)):
            found, tried = saved_output(irel)
            if found is None:
                raise Die("no input file '%s' below the wiki, the cache folder of %s or the temp folder (%s); "
                          "Copilot CLI deletes its saved tool output (<ms>-copilot-tool-output-<32 hex>.txt) "
                          "when the session ends: run %s in the same session"
                          % (irel, key, ", ".join(tried), cmd))
            inp = found
        if not os.path.isfile(nat(inp)):
            raise Die("no input file '%s' below the wiki or the cache folder of %s" % (irel, key))
    if not os.path.isfile(nat(inp)):
        raise Die("no input file '%s'" % inp)
    return inp


def target(root: str, key: str, rel: str) -> str:
    """rel's path below key's cache folder, its names cleaned and its folder
    made; Die if rel isn't a relative path without `.` or `..` segments."""
    rel = re.sub("/+", "/", rel.replace("\\", "/")).removeprefix("./")
    if not rel or rel.startswith("/") or _DRIVE.match(rel):
        raise Die("the target must be a relative path below the source folder, e.g. 'Projects/plan.drawio'.")
    if contract.has_dots("/" + rel):
        raise Die("'.' and '..' are not allowed in the target path.")
    dest = "%s/%s" % (sourcelib.cache_dir(root, key), _WINDOWS_REFUSES.sub("-", rel))
    d = dest.rsplit("/", 1)[0]
    try:
        os.makedirs(nat(d), exist_ok=True)
    except OSError:
        raise Die("cannot create %s" % d) from None
    return dest


def store(inp: str, dest: str, raw: bool) -> int:
    """Write inp to dest, decoded or (raw) copied: the bytes written. Die
    on a failure."""
    if raw:
        try:
            shutil.copyfile(nat(inp), nat(dest))
            return os.path.getsize(nat(dest))
        except OSError:
            raise Die("cannot copy '%s' to %s" % (inp, dest)) from None
    rc, n = decode(nat(inp), nat(dest))
    if rc == 4:
        raise Die("no base64 content found in '%s'." % inp)
    if rc == 5:
        raise Die("'%s' isn't base64 (or a saved result with a \"content\" or \"base64Content\" field); "
                  "if it is the file itself (raw bytes, e.g. a .bin tool result), use --raw." % inp)
    if rc == 6:
        raise Die("base64 decoding failed for '%s'." % inp)
    return n


def wiki_key(arg: str) -> tuple[str, str]:
    """The wiki's top folder (from the current folder) and the instance key
    arg names ('@<file>' allowed); Die outside a git repo, on an invalid
    key or one with no instance in the wiki."""
    root = sourcelib.toplevel(None)
    if not root:
        raise Die("not inside a git repo; run from a wiki.")
    key = sourcelib.at_file(root, "", arg)
    if not contract.NAME_RE.fullmatch(key):
        raise Die("invalid instance key '%s'" % key)
    if not os.path.isfile("%s/%s.md" % (contract.instance_dir(root), key)):
        raise Die("no instance '%s' in this wiki." % key)
    return root, key


def _main(argv: list[str]) -> int:
    raw = argv[:1] == ["--raw"]
    if raw:
        argv = argv[1:]
    if len(argv) != 3:
        raise Die(USAGE)
    root, key = wiki_key(argv[0])
    inp, rel = (sourcelib.at_file(root, key, a) for a in argv[1:])
    inp = input_file(root, key, inp)
    dest = target(root, key, rel)
    n = store(inp, dest, raw)
    sourcelib.out("decode-download: wrote %s (%d bytes%s)" % (dest, n, ", copied as is" if raw else ""))
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("decode-download", _main, argv, internal=1)  # never a half-told failure
