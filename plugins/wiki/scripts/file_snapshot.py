"""file_snapshot.py: the work of scripts/file-snapshot.sh (docs/adr.md, 4).

Compare a folder walk with the previous one, and keep it for the next
run. For a tool-neutral source (access: tools) whose reader lists a
folder without modified times, this is how new and changed files are
found; a reader that gives modified times doesn't need it.

  file_snapshot.py <key> compare|save     (through file-snapshot.sh)

Files, in ~/.cache/wiki-sources/<wiki>/<key>/: walk.tsv (this run's walk,
written by Claude: URI<TAB><folder label>/<path><TAB>size in bytes) and
files.tsv (the last saved walk, same format). compare prints one line per
file that differs, keyed on the URI (new, changed, moved, removed), sorted
by path, then a summary line, and changes nothing; save replaces files.tsv
with walk.tsv and removes walk.tsv. Nothing outside that cache folder is
read or written; the reader is never called.

<key> is an instance of an access: tools type (standard or local). On
Windows, paths in messages are spelled as Python spells them
(C:/Users/...), not as Git Bash does (/c/Users/...); with neither HOME
nor USERPROFILE set, it is refused. Exit 1 on a refusal, 3 on a Git Bash
path Python can't open or an internal error.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import sourcelib
from sourcelib import Die

_SIZE = re.compile(r"[0-9]+", re.ASCII)
_BLANK = re.compile(r"[ \t\n\v\f\r]*")


def out(s: str) -> None:
    sourcelib.out(s)


Counts = tuple[int, int, int, int, int]  # new, changed, moved, removed, unchanged


def clean(name: str, path: str) -> tuple[list[tuple[str, str, str]], list[str], list[str]]:
    """The file's lines without CRs and blank lines, as (uri, path, size);
    the lines; and a message per bad line (named name)."""
    with open(path, "rb") as fh:
        text = fh.read().decode("utf-8", errors="surrogateescape").replace("\r", "")
    lines = [ln for ln in text.split("\n") if not _BLANK.fullmatch(ln)]
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    bad: list[str] = []
    for i, ln in enumerate(lines, 1):
        f = ln.split("\t")
        if len(f) != 3 or not f[0] or not f[1] or not _SIZE.fullmatch(f[2]):
            bad.append("%s line %d is not URI<TAB>path<TAB>size: %s" % (name, i, ln))
            continue
        if f[0] in seen:
            bad.append("%s line %d repeats URI %s" % (name, i, f[0]))
        seen.add(f[0])
        rows.append((f[0], f[1], f[2]))
    return rows, lines, bad


def _key(line: str) -> tuple[bytes, bytes]:
    b = line.encode("utf-8", errors="surrogateescape")
    return (b.split(b"\t")[1] if b.count(b"\t") >= 1 else b"", b)


def snapshot_dir(root: str, key: str) -> str:
    """The cache folder of key's walk.tsv and files.tsv; Die unless key is
    a validating instance of an access: tools type in the wiki at root."""
    if not any(contract.NAME_RE.fullmatch(ln) for ln in key.split("\n")):
        raise Die("invalid instance key '%s'" % key)
    inst = "%s/%s.md" % (contract.instance_dir(root), key)
    if not os.path.isfile(inst):
        raise Die("no instance '%s' (%s)." % (key, inst))
    try:
        tc = contract.contract(root, contract.field(inst, "type"), contract.PLUGIN)
    except contract.ContractError as e:
        raise Die("instance '%s': %s" % (key, e)) from None
    if contract.field(tc, "access") != "tools":
        raise Die("instance '%s' is not of a tool-neutral type (access: tools)." % key)
    ok, _ = sourcelib.quietly(sourcelib.validate_instance, root, key, contract.PLUGIN)
    if not ok:
        raise Die("instance file %s doesn't validate; run /wiki:init to check it." % inst)
    return sourcelib.cache_dir(root, key)


def compare(walk: list[tuple[str, str, str]], snap: list[tuple[str, str, str]]) -> tuple[list[str], Counts]:
    """One line per file that differs between the snapshot and the walk,
    keyed on the URI, sorted by path; and the counts."""
    old = {u: (p, s) for u, p, s in snap}
    seen: set[str] = set()
    res: list[str] = []
    n = c = m = u_ = 0
    for uri, path, size in walk:
        seen.add(uri)
        if uri not in old:
            res.append("new\t%s\t%s" % (path, size))
            n += 1
        elif int(size) != int(old[uri][1]):
            res.append("changed\t%s\t%s (was %s)" % (path, size, old[uri][1]))
            c += 1
        elif path != old[uri][0]:
            res.append("moved\t%s\tfrom %s" % (path, old[uri][0]))
            m += 1
        else:
            u_ += 1
    gone = ["removed\t%s\t%s" % (path, size) for uri, (path, size) in old.items() if uri not in seen]
    return sorted(res + gone, key=_key), (n, c, m, len(gone), u_)


def save(snap: str, lines: list[str]) -> None:
    """Replace snap with lines; Die if it can't be written."""
    try:
        with open(snap + ".new", "wb") as fh:
            fh.write("".join(ln + "\n" for ln in lines).encode("utf-8", errors="surrogateescape"))
        os.replace(snap + ".new", snap)
    except OSError:
        raise Die("cannot write %s" % snap) from None


def _read(name: str, path: str, fix: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    """clean(name, path), its bad lines on stderr, then Die(fix) if any."""
    rows, lines, bad = clean(name, path)
    for b in bad:
        sourcelib.err(b)
    if bad:
        raise Die(fix)
    return rows, lines


def _main(argv: list[str]) -> int:
    if len(argv) != 2:
        raise Die("usage: file-snapshot.sh <key> <compare|save>")
    key, op = argv
    if op not in ("compare", "save"):
        raise Die("operation '%s' is not allowed; ops are: compare save" % op)
    r = subprocess.run(["git", "-C", os.getcwd(), "rev-parse", "--show-toplevel"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    root = r.stdout.decode("utf-8", errors="surrogateescape").rstrip("\n")
    if r.returncode != 0 or not root:
        raise Die("not inside a git repo; run from a wiki.")
    d = snapshot_dir(root, key)
    walk, snap = d + "/walk.tsv", d + "/files.tsv"
    if not os.path.isfile(walk):
        raise Die("no walk file %s; write this run's folder walk there first." % walk)
    wrows, wlines = _read("walk.tsv", walk, "fix %s and run it again." % walk)
    if not wlines:
        out("file-snapshot: WARNING: walk.tsv is empty; a failed listing is more likely than an emptied "
            "library. Check the walk before saving.")
    if op == "save":
        save(snap, wlines)
        os.remove(walk)
        out("file-snapshot: saved %d files to %s" % (len(wlines), snap))
        return 0
    srows: list[tuple[str, str, str]] = []
    if os.path.isfile(snap):
        srows, _ = _read("files.tsv", snap,
                         "%s is malformed; delete it to start over (every file then counts as new)." % snap)
    else:
        out("file-snapshot: no files.tsv yet; every file is new.")
    res, counts = compare(wrows, srows)
    for ln in res:
        out(ln)
    out("file-snapshot: summary: %d new, %d changed, %d moved, %d removed, %d unchanged" % counts)
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("file-snapshot", _main, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
