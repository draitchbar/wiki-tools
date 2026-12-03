"""decode_download.py: turn a reader's base64 download into a file in the
wiki's source cache (docs/adr.md, 4).

  wiki.py decode-download [--raw] <key> "<input file>" "<path below the folder>"
                                         (decode-download.sh is a shim)

With --raw, <input file> is already the file itself (Claude Code saves a
reader's binary download as raw bytes, e.g. tool-results/*.bin) and is
copied unchanged; nothing is decoded. Without it, the input is base64.
There is no guessing: a raw text file can be valid base64.

A relative <input file> is a path below the wiki's top folder or, if no
such file is there, below the key's cache folder
(~/.cache/wiki-sources/<wiki>/<key>/); `.` and `..` segments are refused,
a leading ./ is dropped. An absolute one (`/x`, `~/x` taken literally,
`C:/x`) is taken as it is.

<input file> is either plain base64 (written with Write; line breaks and
spaces are ignored) or a tool result Claude Code saved to disk because it
was too large: JSON with a "content" field, possibly nested as a JSON
string inside another JSON value (e.g. [{"type": "text", "text":
"{\"content\": \"...\"}"}]). The longest "content" string wins. A file
that isn't valid JSON but has a "content": field (cut off, say) is read as
the bash version did: the longest run of base64 characters after it,
backslashes dropped. The decoded file goes to
~/.cache/wiki-sources/<wiki>/<key>/<path below the folder>, never anywhere
else, and is overwritten if it exists.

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
import json
import os
import re
import shutil
import sys

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import sourcelib

USAGE = 'usage: decode-download.sh [--raw] <key> "<input file>" "<path below the folder>"'
_B64 = re.compile(r"[A-Za-z0-9+/]*=*", re.ASCII)
_SPACE = re.compile(r"\s+")
_CONTENT = re.compile(r'content\\*"\s*:\s*\\*"([A-Za-z0-9+/=\\]*)')
_DRIVE = re.compile(r"[A-Za-z]:", re.ASCII)


class Die(Exception):
    pass


def _contents(v: object, out: list[str]) -> None:
    """Every string under a "content" key, also inside JSON held in strings."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k == "content" and isinstance(x, str):
                out.append(x)
            _contents(x, out)
    elif isinstance(v, list):
        for x in v:
            _contents(x, out)
    elif isinstance(v, str):
        s = v.strip()
        if s[:1] in ("{", "[") and "content" in s:
            try:
                _contents(json.loads(s), out)
            except ValueError:
                pass


def find_b64(text: str) -> str:
    """The base64 text in an input file ("" if none)."""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, (dict, list)):
        found: list[str] = []
        _contents(data, found)
        return max((_SPACE.sub("", c) for c in found), key=len, default="")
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


def _emit(stream: str, s: str) -> None:
    """One line as bytes, LF only; stdout flushed before stderr."""
    data = s.encode("utf-8", errors="surrogateescape") + b"\n"
    if stream == "out":
        sys.stdout.buffer.write(data)
        return
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(data)
    sys.stderr.buffer.flush()


def _nat(p: str) -> str:
    """p as Python opens it; Die on a Git Bash mount path (Windows)."""
    try:
        return sourcelib.native(p)
    except sourcelib.GitBashPath as e:
        raise Die(str(e)) from None


def _segments_ok(rel: str) -> bool:
    s = "/%s/" % rel
    return s != "//" and "/./" not in s and "/../" not in s


def run(argv: list[str]) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    raw = argv[:1] == ["--raw"]
    if raw:
        argv = argv[1:]
    if len(argv) != 3:
        raise Die(USAGE)
    key, inp, rel = argv
    root = sourcelib.toplevel(None)
    if not root:
        raise Die("not inside a git repo; run from a wiki.")
    if not contract.NAME_RE.fullmatch(key):
        raise Die("invalid instance key '%s'" % key)
    if not os.path.isfile("%s/%s.md" % (contract.instance_dir(root), key)):
        raise Die("no instance '%s' in this wiki." % key)
    def cache() -> str:
        h = contract._home()
        if not h:
            raise Die("HOME is not set.")
        return "%s/.cache/wiki-sources/%s/%s" % (h, root.rsplit("/", 1)[-1], key)
    if not contract.is_abs(inp):
        irel = inp.replace("\\", "/")
        while irel.startswith("./"):
            irel = irel[2:]
        if not _segments_ok(irel):
            raise Die("the input file must be a path below the wiki or the cache folder of %s, "
                      "without '.' or '..' segments." % key)
        inp = "%s/%s" % (root, irel)
        if not os.path.isfile(_nat(inp)):
            inp = "%s/%s" % (cache(), irel)
        if not os.path.isfile(_nat(inp)):
            raise Die("no input file '%s' below the wiki or the cache folder of %s" % (irel, key))
    if not os.path.isfile(_nat(inp)):
        raise Die("no input file '%s'" % inp)

    rel = re.sub("/+", "/", rel.replace("\\", "/"))
    if rel.startswith("./"):
        rel = rel[2:]
    if not rel or rel.startswith("/") or _DRIVE.match(rel):
        raise Die("the target must be a relative path below the source folder, e.g. 'Projects/plan.drawio'.")
    if contract.has_dots("/" + rel):
        raise Die("'.' and '..' are not allowed in the target path.")

    dest = "%s/%s" % (cache(), rel)
    d = dest.rsplit("/", 1)[0]
    try:
        os.makedirs(_nat(d), exist_ok=True)
    except OSError:
        raise Die("cannot create %s" % d) from None
    if raw:
        try:
            shutil.copyfile(_nat(inp), _nat(dest))
            n = os.path.getsize(_nat(dest))
        except OSError:
            raise Die("cannot copy '%s' to %s" % (inp, dest)) from None
        _emit("out", "decode-download: wrote %s (%d bytes, copied as is)" % (dest, n))
        return 0
    rc, n = decode(_nat(inp), _nat(dest))
    if rc == 4:
        raise Die("no base64 content found in '%s'." % inp)
    if rc == 5:
        raise Die("'%s' isn't base64 (or a saved result with a \"content\" field); if it is the file "
                  "itself (raw bytes, e.g. a .bin tool result), use --raw." % inp)
    if rc == 6:
        raise Die("base64 decoding failed for '%s'." % inp)
    _emit("out", "decode-download: wrote %s (%d bytes)" % (dest, n))
    return 0


def main(argv: list[str]) -> int:
    try:
        rc = run(argv)
    except Die as e:
        _emit("err", "decode-download: %s" % e)
        rc = 1
    except Exception as e:  # never a half-told failure
        _emit("err", "decode-download: internal error: %s: %s" % (type(e).__name__, e))
        rc = 1
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
