"""expand_saved.py: a tool result a client saved as one long line of JSON,
written indented to the key's cache folder for reading by line ranges
(docs/adr.md, 4).

  wiki.py expand-saved <key> "<saved file>"

Either argument may be '@<file>' (sourcelib.at_file), as for
decode-download. <saved file> is found exactly as decode-download finds
its input (decode_download.input_file): a relative path below the wiki's
top folder, else below the key's cache folder
(~/.cache/wiki-sources/<wiki>/<key>/), `.` and `..` segments refused;
Copilot CLI's saved tool output (<ms>-copilot-tool-output-<32 hex>.txt,
deleted when the session ends) by that bare name from the temp folder;
an absolute path as it is.

The file (UTF-8, a byte order mark allowed) is parsed as JSON. Every
string value that, stripped, starts with `{` or `[` and parses as an
object or an array is replaced by the parsed value, recursively; other
strings (scalars too) stay strings. Nothing else is known of the result:
no source's or client's fields. The value is written indented, one key or
item per line (UTF-8, LF; U+2028, U+2029 and U+0085 written as \\u
escapes, so every viewer sees the same lines; a character UTF-8 can't hold
written as `?`), to <cache>/saved/<input file name without its
extension>.json, overwritten if it exists.

Copies older than a day are deleted by the next `expand-saved` run for the
key: once the input is read, parsed or not, each run deletes the regular
files *.json (not links) directly in saved/ last changed over 24 hours ago
(errors ignored). saved/, if there, must be that folder itself (not a link
or a junction out of the cache folder), and the output file not a link:
else the run is refused and nothing changes.

A file that isn't JSON is refused and nothing is written (saved/ isn't
made). Every failure: `expand-saved: <message>` on stderr, exit 1 (an
internal error too), or 3 for a Git Bash mount path a shared helper meets
before the input's own checks (sourcelib.run_main). Success:
`expand-saved: wrote <dest> (<n> lines, longest <m> characters)` on
stdout, exit 0; a line longer than a file viewer shows is cut there, so
the longest is given.

Run it from inside a wiki (any directory of its git repo).
"""

from __future__ import annotations

import json
import os
import sys
import time

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decode_download
import sourcelib
from sourcelib import Die

USAGE = "usage: {wiki} expand-saved <key> '<saved file>' (either may be '@<file>')"
MAX_AGE = 24 * 3600
# Line breaks to some viewers, kept inside JSON strings by json.dumps.
_BREAKS = {" ": "\\u2028", " ": "\\u2029", "\u0085": "\\u0085"}  # noqa: RUF001  # the line breaks it escapes, as themselves


def expand(v: object) -> object:
    """v with every string holding a JSON object or array replaced by its
    value, recursively."""
    if isinstance(v, dict):
        return {k: expand(x) for k, x in v.items()}
    if isinstance(v, list):
        return [expand(x) for x in v]
    if isinstance(v, str) and v.strip()[:1] in ("{", "["):
        try:
            parsed = json.loads(v)
        except ValueError:
            return v
        return expand(parsed) if isinstance(parsed, (dict, list)) else v
    return v


def read(src: str) -> str:
    """src's text (native path), a byte order mark dropped."""
    with open(src, encoding="utf-8-sig", errors="replace") as fh:
        return fh.read()


def parse(text: str) -> tuple[bool, object]:
    """(True, the JSON value in text, expanded) or (False, None) if it
    isn't JSON."""
    try:
        return True, expand(json.loads(text))
    except ValueError:
        return False, None


def prune(folder: str, now: float) -> None:
    """Delete the regular files *.json (not links) directly in folder
    (native path) last changed over MAX_AGE before now; errors ignored."""
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return
    for e in entries:
        try:
            if (e.name.endswith(".json") and e.is_file(follow_symlinks=False)
                    and e.stat(follow_symlinks=False).st_mtime < now - MAX_AGE):
                os.remove(e.path)
        except OSError:
            pass


def indented(v: object) -> str:
    """v as indented JSON text, ending in a newline."""
    text = json.dumps(v, indent=1, ensure_ascii=False) + "\n"
    for c, esc in _BREAKS.items():
        text = text.replace(c, esc)
    return text


def write_indented(v: object, dest: str) -> tuple[int, int]:
    """Write v indented to dest (native path): (lines, longest line's
    characters)."""
    text = indented(v)
    with open(dest, "w", encoding="utf-8", errors="replace", newline="\n") as fh:
        fh.write(text)
    return text.count("\n"), max(len(ln) for ln in text.split("\n"))


def saved_name(inp: str) -> str:
    """The output's file name: inp's last part (after `/` or a backslash),
    its extension dropped, then .json."""
    return os.path.splitext(inp.replace("\\", "/").rsplit("/", 1)[-1])[0] + ".json"


def own_folder(cache: str, folder: str) -> bool:
    """False if folder (native) exists but isn't cache's saved/ itself
    (a link, or resolving elsewhere)."""
    if not os.path.lexists(folder):
        return True
    want = os.path.join(os.path.realpath(cache), "saved")
    return not os.path.islink(folder) and os.path.normcase(os.path.realpath(folder)) == os.path.normcase(want)


def _main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise Die(USAGE)
    root, key = decode_download.wiki_key(argv[0])
    given = sourcelib.at_file(root, key, argv[1])
    inp = decode_download.input_file(root, key, given, "expand-saved")
    text = read(decode_download.nat(inp))
    cache = sourcelib.cache_dir(root, key)
    folder = cache + "/saved"
    dest = "%s/%s" % (folder, saved_name(inp))
    if not own_folder(decode_download.nat(cache), decode_download.nat(folder)):
        raise Die("%s is a link or leads out of the cache folder of %s; nothing changed." % (folder, key))
    prune(decode_download.nat(folder), time.time())
    ok, v = parse(text)
    if not ok:
        raise Die("'%s' isn't JSON; nothing written." % given)
    try:
        os.makedirs(decode_download.nat(folder), exist_ok=True)
    except OSError:
        raise Die("cannot create %s" % folder) from None
    if os.path.islink(decode_download.nat(dest)):
        raise Die("%s is a link; nothing written." % dest)
    try:
        n, longest = write_indented(v, decode_download.nat(dest))
    except OSError:
        raise Die("cannot write %s" % dest) from None
    sourcelib.out("expand-saved: wrote %s (%d lines, longest %d characters)" % (dest, n, longest))
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("expand-saved", _main, argv, internal=1)  # never a half-told failure


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
