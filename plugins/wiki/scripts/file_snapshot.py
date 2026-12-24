"""file_snapshot.py: `wiki.py file-snapshot` (docs/adr.md, 4).

Compare a folder walk with the previous one, and keep it for the next
run. For a tool-neutral source (access: tools) whose reader lists a
folder without modified times, or writes a version token per item, this
is how new and changed items are found; and also for one whose dates
miss added files (a file copied into a folder that keeps its old
modified time; the time is then the token, kept in the repo state).

  wiki.py file-snapshot <key> compare|save|clear [--merge]

The walk, <cache>/walk.tsv (<cache>: ~/.cache/wiki-sources/<wiki>/<key>),
is this run's rows, written by Claude or the reader: URI<TAB><folder
label>/<path><TAB>size in bytes. The saved state is the last saved walk,
same format: <cache>/files.tsv, or with the contract's `snapshot: repo`
(default `cache`) raw/state/<key>.tsv in the wiki, which is committed
with the ingest. compare prints one line per item that differs, keyed on
the URI (new, changed, moved, removed), sorted by path, then a summary
line, and changes nothing; save replaces the saved state with the walk
and removes walk.tsv; clear removes a stale walk.tsv. The reader is
never called; nothing is written outside the cache folder but the repo
state file (its folder created), and only when its real path lies below
the wiki's and git doesn't ignore it (`git check-ignore`; ignored, or
git failing, is refused, naming the pattern; a pattern file outside the
wiki by its base name only).

Extended rules, with `snapshot: repo` or --merge (without them, exactly
the cache rules above): the third field is a version token (no
whitespace; a size, a hash, `unreadable`), two numbers compared as
numbers, anything else as text; a URI repeated in the walk takes its
last row (counted as repeated); save writes the rows sorted by path.
--merge (compare and save) takes the walk as an update: its rows add or
replace saved rows by URI, saved rows it lacks are kept (counted), never
removed. In a repo state a repeated URI (a git merge of two machines'
rows) is no error: compare reports it `changed (was ?)` when the walk
has it, and its rows are all kept until a walk row replaces them with
one; in files.tsv a repeat is refused (damage). A malformed repo state
is to be restored from git, never deleted.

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
from typing import NamedTuple

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
import reader_checks
import sourcelib
from sourcelib import Die

_SIZE = re.compile(r"[0-9]+", re.ASCII)
_TOKEN = re.compile(r"[^ \t\n\v\f\r]+")
_ABS = re.compile(r"[A-Za-z]:/|/")
OPS = ("compare", "save", "clear")
USAGE = "usage: {wiki} file-snapshot <key> <compare|save|clear> [--merge]"
_BLANK = re.compile(r"[ \t\n\v\f\r]*")


def out(s: str) -> None:
    sourcelib.out(s)


Counts = tuple[int, int, int, int, int]  # new, changed, moved, removed, unchanged


Row = tuple[str, str, str]  # uri, path, size or token


def clean(name: str, path: str, *, tokens: bool = False,
          repeats: bool = False) -> tuple[list[Row], list[str], list[str]]:
    """The file's lines without CRs and blank lines, as (uri, path, size);
    the lines; and a message per bad line (named name). tokens: a version
    token for the size; repeats: a repeated URI is no error."""
    with open(path, "rb") as fh:
        text = fh.read().decode("utf-8", errors="surrogateescape").replace("\r", "")
    lines = [ln for ln in text.split("\n") if not _BLANK.fullmatch(ln)]
    third, what = (_TOKEN, "token") if tokens else (_SIZE, "size")
    rows: list[Row] = []
    seen: set[str] = set()
    bad: list[str] = []
    for i, ln in enumerate(lines, 1):
        f = ln.split("\t")
        if len(f) != 3 or not f[0] or not f[1] or not third.fullmatch(f[2]):
            bad.append("%s line %d is not URI<TAB>path<TAB>%s: %s" % (name, i, what, ln))
            continue
        if f[0] in seen and not repeats:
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
    ok, _ = sourcelib.quietly(reader_checks.validate_instance, root, key, contract.PLUGIN)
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


def by_uri(rows: list[Row]) -> tuple[dict[str, tuple[str, str]], set[str]]:
    """rows as {uri: (path, token)}, a repeated URI's last row winning; and
    the repeated URIs."""
    res: dict[str, tuple[str, str]] = {}
    twice: set[str] = set()
    for uri, path, tok in rows:
        if uri in res:
            twice.add(uri)
        res[uri] = (path, tok)
    return res, twice


def differs(a: str, b: str) -> bool:
    """Two version tokens differ: two numbers as numbers, else as text."""
    if _SIZE.fullmatch(a) and _SIZE.fullmatch(b):
        return int(a) != int(b)
    return a != b


def compare_state(walk: list[Row], snap: list[Row], *, merge: bool = False) -> tuple[list[str], Counts, int, int]:
    """compare under the extended rules: the lines, sorted by path; the
    counts; the saved rows kept (merge: never removed); the walk rows a
    later row of their URI replaced. A URI repeated in snap is `changed
    (was ?)`."""
    new, _ = by_uri(walk)
    old, twice = by_uri(snap)
    res: list[str] = []
    n = c = m = u_ = 0
    for uri, (path, tok) in new.items():
        if uri not in old:
            res.append("new\t%s\t%s" % (path, tok))
            n += 1
        elif uri in twice or differs(tok, old[uri][1]):
            res.append("changed\t%s\t%s (was %s)" % (path, tok, "?" if uri in twice else old[uri][1]))
            c += 1
        elif path != old[uri][0]:
            res.append("moved\t%s\tfrom %s" % (path, old[uri][0]))
            m += 1
        else:
            u_ += 1
    gone = [uri for uri in old if uri not in new]
    removed = [] if merge else ["removed\t%s\t%s" % old[uri] for uri in gone]
    return (sorted(res + removed, key=_key), (n, c, m, len(removed), u_), len(gone) if merge else 0,
            len(walk) - len(new))


def state_lines(walk: list[Row], snap: list[Row], *, merge: bool = False) -> list[str]:
    """What save writes under the extended rules: the walk's rows, one per
    URI; with merge also every snap row of a URI the walk lacks (a
    repeated one's rows all, for a later compare's `(was ?)`); sorted by
    path, then by the whole row."""
    new = by_uri(walk)[0]
    rows = {"%s\t%s\t%s" % (u, p, t) for u, (p, t) in new.items()}
    rows.update("%s\t%s\t%s" % r for r in snap if merge and r[0] not in new)
    return sorted(rows, key=_key)


def snapshot_mode(root: str, key: str) -> str:
    """'repo' or 'cache': key's contract's `snapshot:` (default cache).
    After snapshot_dir, which validates the instance."""
    inst = "%s/%s.md" % (contract.instance_dir(root), key)
    try:
        tc = contract.contract(root, contract.field(inst, "type"), contract.PLUGIN)
    except contract.ContractError as e:
        raise Die("instance '%s': %s" % (key, e)) from None
    return "repo" if contract.field(tc, "snapshot") == "repo" else "cache"


def state_file(root: str, key: str) -> str:
    """root's raw/state/<key>.tsv; Die unless its real path lies below the
    real root (a link raw/state out of the wiki is refused)."""
    path = "%s/raw/state/%s.tsv" % (root, key)
    real, top = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
    try:
        inside = real != top and os.path.commonpath([real, top]) == top
    except ValueError:
        inside = False
    if not inside:
        raise Die("raw/state/%s.tsv lies outside the wiki (a link?); refused." % key)
    return path


def _git(root: str, *args: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", "-C", root, *args], input=stdin, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=False)


def ignore_error(root: str, rel: str) -> str:
    """Why git would leave rel (relative to root) out of a commit, or "":
    `git check-ignore -q` decides (0 ignored, 1 not, else refused); -v -z
    (NUL-separated; -z needs --stdin) only names the pattern, its file by
    its base name when outside root."""
    r = _git(root, "check-ignore", "-q", "--", rel)
    if r.returncode == 1:
        return ""
    if r.returncode != 0:
        return "git check-ignore failed (exit %d) on %s; not saved." % (r.returncode, rel)
    v = _git(root, "check-ignore", "-v", "-z", "--stdin", stdin=rel.encode("utf-8") + b"\0")
    f = v.stdout.decode("utf-8", errors="replace").split("\0")
    src = f[0].replace("\\", "/")
    src = src.rsplit("/", 1)[-1] if _ABS.match(src) else src
    where = " (%s:%s %s)" % (src, f[1], f[2]) if len(f) >= 3 and f[0] else ""
    return ("%s is ignored by git%s, so it can't be committed. Add the lines !raw/state/ and "
            "!raw/state/*.tsv after that pattern; if the pattern ignores the folder raw/ itself (raw/), "
            "change it to raw/* first: git can't re-include a file below an ignored folder." % (rel, where))


def clear(walk: str) -> str:
    """Remove the walk file walk if there; what was done."""
    if not os.path.isfile(walk):
        return "no walk to remove"
    os.remove(walk)
    return "removed the walk %s" % walk


def save(snap: str, lines: list[str]) -> None:
    """Replace snap with lines; Die if it can't be written."""
    try:
        with open(snap + ".new", "wb") as fh:
            fh.write("".join(ln + "\n" for ln in lines).encode("utf-8", errors="surrogateescape"))
        os.replace(snap + ".new", snap)
    except OSError:
        raise Die("cannot write %s" % snap) from None


def _read(name: str, path: str, fix: str, *, tokens: bool = False,
          repeats: bool = False) -> tuple[list[Row], list[str]]:
    """clean(name, path), its bad lines on stderr, then Die(fix) if any."""
    rows, lines, bad = clean(name, path, tokens=tokens, repeats=repeats)
    for b in bad:
        sourcelib.err(b)
    if bad:
        raise Die(fix)
    return rows, lines


class Target(NamedTuple):
    """Where the saved state is, and how messages name it."""
    path: str
    name: str  # in bad-line messages
    shown: str  # in save's message
    repo: bool
    none_yet: str
    fix: str


def target(root: str, key: str, d: str, repo: bool) -> Target:
    """The saved state of key (cache folder d): <d>/files.tsv, or with
    repo raw/state/<key>.tsv (state_file)."""
    if not repo:
        snap = d + "/files.tsv"
        return Target(snap, "files.tsv", snap, repo=False, none_yet="no files.tsv yet; every file is new.",
                      fix="%s is malformed; delete it to start over (every file then counts as new)." % snap)
    rel = "raw/state/%s.tsv" % key
    return Target(state_file(root, key), rel, rel, repo=True, none_yet="no saved state %s yet; every row is new." % rel,
                  fix="%s is malformed; restore it from git (git checkout -- %s, or an earlier commit;"
                      " in an unfinished merge, resolve its conflict first)." % (rel, rel))


def parse_args(argv: list[str]) -> tuple[str, str, bool]:
    """(key, op, merge) from argv; Die on a bad command line."""
    if len(argv) not in (2, 3) or argv[2:] not in ([], ["--merge"]):
        raise Die(USAGE)
    key, op = argv[:2]
    if op not in OPS:
        raise Die("operation '%s' is not allowed; ops are: %s" % (op, " ".join(OPS)))
    if op == "clear" and len(argv) == 3:
        raise Die("--merge goes with compare or save, not clear")
    return key, op, len(argv) == 3


def _root() -> str:
    r = subprocess.run(["git", "-C", os.getcwd(), "rev-parse", "--show-toplevel"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
    root = r.stdout.decode("utf-8", errors="surrogateescape").rstrip("\n")
    if r.returncode != 0 or not root:
        raise Die("not inside a git repo; run from a wiki.")
    return root


def write_state(root: str, tg: Target, lines: list[str]) -> None:
    """save(tg.path, lines); a repo state only if git keeps it, its folder
    made. Die if refused or it can't be written."""
    if tg.repo:
        why = ignore_error(root, tg.name)
        if why:
            raise Die(why)
        try:
            os.makedirs(os.path.dirname(tg.path), exist_ok=True)
        except OSError:
            raise Die("cannot create %s" % os.path.dirname(tg.name)) from None
    save(tg.path, lines)


def _main(argv: list[str]) -> int:
    key, op, merge = parse_args(argv)
    root = _root()
    d = snapshot_dir(root, key)
    walk = d + "/walk.tsv"
    if op == "clear":
        out("file-snapshot: " + clear(walk))
        return 0
    tg = target(root, key, d, snapshot_mode(root, key) == "repo")
    ext = tg.repo or merge
    if not os.path.isfile(walk):
        raise Die("no walk file %s; write this run's folder walk there first." % walk)
    wrows, wlines = _read("walk.tsv", walk, "fix %s and run it again." % walk, tokens=ext, repeats=ext)
    if not wlines:
        out("file-snapshot: WARNING: walk.tsv is empty; a failed listing is more likely than an emptied "
            "library. Check the walk before saving.")
    srows: list[Row] = []
    if (op == "compare" or merge) and os.path.isfile(tg.path):
        srows, _ = _read(tg.name, tg.path, tg.fix, tokens=ext, repeats=tg.repo)
    elif op == "compare":
        out("file-snapshot: " + tg.none_yet)
    if op == "save":
        lines = state_lines(wrows, srows, merge=merge) if ext else wlines
        write_state(root, tg, lines)
        os.remove(walk)
        noun = ("row" if len(lines) == 1 else "rows") if tg.repo else "files"
        out("file-snapshot: saved %d %s to %s" % (len(lines), noun, tg.shown))
        return 0
    res, counts, kept, rep = compare_state(wrows, srows, merge=merge) if ext else (*compare(wrows, srows), 0, 0)
    for ln in res:
        out(ln)
    out("file-snapshot: summary: %d new, %d changed, %d moved, %d removed, %d unchanged" % counts
        + (", %d kept" % kept if merge else "") + (", %d repeated" % rep if ext else ""))
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("file-snapshot", _main, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
