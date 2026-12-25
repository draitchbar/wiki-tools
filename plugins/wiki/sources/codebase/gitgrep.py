"""gitgrep.py: git.py's searches: grep and igrep (their flags, pattern
files, the output with context), files (a search of path names), and the
bulk list a grep leaves out. A sibling module of the type's folder
(docs/adr.md, 4): never run, never in the contract's `scripts:`; git.py
imports it.

grep runs one `git grep --heading` at the SHA: a match prints as
`<path>#L<n>: <text>`, a context line (-A/-B/-C) as `<path>#L<n>- <text>`,
git's `--` between groups is kept; -l prints `<path> @<sha12>` per file. A
path git quotes (a control character or a `"` in it) is printed as git
gives it.

files lists the root's paths at the SHA (`ls-tree -r`, no blob read) and
keeps those a regex finds: Python's `re`, searched in the whole path,
case-sensitive without -i. Its pathspecs are filtered here (ls-tree takes
no wildcards): a path is kept when it is, or lies below, a pathspec
without wildcards, or matches one with them as fnmatch does (`*` crosses
`/`, as in git's plain pathspecs).

The bulk list (per SHA): every file over BULK_MIN bytes gives a pair, its
folder (cut to BULK_DEPTH levels below the instance's root) and its
extension, and a grep leaves the pair out with
`:(exclude,glob)<folder>/**/*.<ext>` (in the root itself `*.<ext>`, that
folder only); the same extension further down a pair's folder is the same
pair. That hides the small files of the extension beside the large ones
too, which the header counts: `(bulk not searched: <n> large and <s> small
files in <m> folders; --bulk searches them)`. A folder's `[ * ?` are
written as bracket classes (a backslash escape fails on Windows); a large
file with no extension, with a glob character in it, or (not on Windows,
where git reads it as a separator) in a folder holding `\\`, is left out
by itself (`:(exclude,literal)<path>`); one whose
name can't be stored (a control character, bytes that are not UTF-8) or
whose folder git.py's path check refuses for another reason stays searched. Pairs are
taken by their large bytes, largest first, while the whole command line
stays under CMD_MAX characters and the exclusions under EXCL_MAX (Windows
fails at 32,767): the rest stay searched, never widened to a folder. A
pair is not left out when one of the call's own pathspecs lies inside its
folder: its part before the first glob character names the folder or a
path below it; for the root's own pair, something in the root itself
(`dump.sql`, `du*`; `*.json` and `app/*` name nothing there). The list is cached
as <cache>/bulk-<sha12>.txt: line 1
`<sha> <sha256 of the rest> <the root's folder>`, then one pair per line
as data
(`<large bytes> <large files> <small files> <glob|literal> <folder>
<extension or path>`, tab-separated), never ready-made pathspecs; a file
that is missing, of another SHA or root, or with a wrong hash or a line
that doesn't check is rebuilt (agents can write the cache).
"""

from __future__ import annotations

import contextlib
import fnmatch
import hashlib
import os
import re
from typing import NamedTuple

import wrapperlib
from gitrepo import Repo, cut, err, lines, text
from wrapperlib import Refused, out

GREP_CAP = 200     # printed lines
FILES_CAP = 500
CONTEXT_MAX = 10
SPECS_MAX = 10
BULK_MIN = 1 << 20  # bytes: a file over this is bulk
BULK_DEPTH = 5
CMD_MAX = 30000     # characters of git's whole command line
EXCL_MAX = 20000    # of them, the bulk exclusions

# A flag of an op: what its value is, "" for none (git.py's normalising
# pass pulls them out of the arguments wherever they stand), and how a
# refusal names the op's flags.
Opt = tuple[str, str, int]  # (flag, its value or "", how many other arguments stood before it)
GREP_FLAGS = {"-i": "", "-l": "", "-n": "", "-w": "", "-F": "", "--bulk": "", "-A": "a number of lines",
              "-B": "a number of lines", "-C": "a number of lines", "-x": "a path", "-e": "a regex"}
FILES_FLAGS = {"-i": "", "-e": "a regex"}
GREP = (GREP_FLAGS, "-i -l -n -w -F, -A/-B/-C <n>, -x '<path>', --bulk and -e '<regex>'")
FILES = (FILES_FLAGS, "-i and -e '<regex>'")

_PATFILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*", re.ASCII)
_HIT = re.compile(r"([0-9]+)([:-])(.*)", re.ASCII | re.DOTALL)
_GLOB = re.compile(r"[*?[]")
_EXT = re.compile(r"[^/\\*?[]+")
_BACKSLASH = os.name != "nt"  # a `\\` in a name is a character, not a separator


# --- the arguments -------------------------------------------------------------

def _split(op: str, args: list[str], opts: list[Opt]) -> tuple[list[str], list[str]]:
    """(the regexes, the pathspecs) of `<rev> '<regex>' [pathspec ...]` or
    `<rev> -e '<regex>' ... [pathspec ...]`: with a -e, every argument after
    <rev> is a pathspec, as in git."""
    pats = [v for f, v, _ in opts if f == "-e"]
    late = [args[n - 1] for f, _, n in opts if f == "-e" and n > 1]
    if late:
        raise Refused("-e after '%s': '%s' takes every -e before the pathspecs, and with a -e every other "
                      "argument after <rev> is a pathspec." % (late[0], op))
    if not pats and len(args) < 2:
        raise Refused("'%s' takes a regex after <rev>: '<regex>', or -e '<regex>' (several)." % op)
    pats, rest = (pats, args[1:]) if pats else ([args[1]], args[2:])
    if len(pats) > 20:
        raise Refused("at most 20 -e patterns.")
    return pats, rest


def _sized(pats: list[str]) -> list[str]:
    if any(not p or len(p) > 500 for p in pats):
        raise Refused("the regex must be 1 to 500 characters.")
    return pats


def _specs(r: Repo, rest: list[str]) -> list[str]:
    """Pathspecs: up to SPECS_MAX, searched together; none, or `.`, is the root."""
    if len(rest) > SPECS_MAX:
        raise Refused("at most %d pathspecs." % SPECS_MAX)
    return [r.here if a == "." else r.path_ok(a, glob=True) for a in rest] or [r.here]


def _patterns(r: Repo, op: str, args: list[str], opts: list[Opt]) -> tuple[list[str], str, list[str]]:
    """(patterns, how they are shown, pathspec arguments) of a grep."""
    pats, rest = _split(op, args, opts)
    shown = ""
    if pats[0].startswith("@") and not any(f == "-e" for f, _, _ in opts):
        pats, shown = _patfile(r, pats[0])
    return _sized(pats), shown, rest


def _patfile(r: Repo, arg: str) -> tuple[list[str], str]:
    pf = arg[1:]
    if not _PATFILE.fullmatch(pf):
        raise Refused("'%s': a pattern file is @<path below %s/> (letters, digits, . _ - /); for a regex "
                      "starting with @, use -e." % (arg, r.cshow))
    if wrapperlib.has_dots(pf):
        raise Refused("'.' and '..' are not allowed in a pattern file path.")
    f = r.cached(pf)
    if not os.path.isfile(f):
        raise Refused("pattern file '%s/%s' not found (a leading @ names a pattern file; for a regex "
                      "starting with @, use -e)." % (r.cshow, pf))
    pats: list[str] = []
    with open(f, "rb") as fh:
        for row in lines(fh.read()):
            ln = row.removesuffix("\r")
            if not ln:
                continue
            if len(ln) > 500:
                raise Refused("pattern file line %d is longer than 500 characters." % (len(pats) + 1))
            if len(pats) >= 20:
                raise Refused("a pattern file holds at most 20 patterns.")
            pats.append(ln)
    if not pats:
        raise Refused("pattern file '%s/%s' has no patterns." % (r.cshow, pf))
    return pats, "%d patterns from %s: " % (len(pats), pf)


def _context(opts: list[Opt]) -> list[str]:
    got: list[str] = []
    for f, v, _ in opts:
        if f in ("-A", "-B", "-C"):
            if not re.fullmatch(r"[0-9]{1,2}", v, re.ASCII) or int(v) > CONTEXT_MAX:
                raise Refused("'%s': %s takes a number of lines from 0 to %d (at most %d lines of context; "
                              "for more, show the range)." % (v, f, CONTEXT_MAX, CONTEXT_MAX))
            got += [f, str(int(v))]
    return got


def _excluded(r: Repo, opts: list[Opt]) -> list[str]:
    xs = [v for f, v, _ in opts if f == "-x"]
    if len(xs) > SPECS_MAX:
        raise Refused("at most %d -x exclusions." % SPECS_MAX)
    return [r.path_ok(x, glob=True) for x in xs]


# --- grep, igrep -----------------------------------------------------------------

def op_grep(r: Repo, args: list[str], opts: list[Opt], op: str) -> int:
    sha = r.rev(args[0])
    has = {f for f, _, _ in opts}
    pats, shown, rest = _patterns(r, op, args, opts)
    specs = _specs(r, rest)
    context, xs = _context(opts), _excluded(r, opts)
    names = "-l" in has
    if names and context:
        raise Refused("-l takes no %s: it prints file names only; leave one of them out." % context[0])
    flags = ["-I", "--no-color", "-F" if "-F" in has else "-E"]
    flags += [f for f, on in (("-i", op == "igrep" or "-i" in has), ("-w", "-w" in has)) if on]
    flags += ["-l"] if names else ["-n", "--heading", *context]
    argv = ["grep", *flags, *[w for p in pats for w in ("-e", p)], sha, "--", *specs,
            *[":(exclude)" + x for x in xs]]
    bulk, note = ([], "") if "--bulk" in has else _bulk(r, sha, specs, argv)
    shown += "|".join(p.replace("\r", "") for p in pats if p.replace("\r", ""))
    out("@%s grep %s in %s%s" % (sha[:12], shown, " ".join(specs), " (not %s)" % " ".join(xs) if xs else ""))
    if note:
        out(note)
    # A heading a file at most doubles git's lines; 1: no match; above it
    # git's error (a regex it can't compile).
    found, more = r.head(GREP_CAP * (1 if names else 2), *argv, *bulk, ok=(0, 1))
    head, path, n = sha + ":", "", 0
    for row in found:
        name = row[len(head):] if row.startswith(head) else row  # noqa: FURB188  # `name is row` below: nothing cut
        if names:
            ln = "%s @%s" % (name, sha[:12])
        elif name is row and (m := _HIT.fullmatch(row)):
            ln = "%s#L%s%s %s" % (path, m.group(1), m.group(2), cut(m.group(3)))
        elif row != "--":  # the file's heading: <sha>:<path>
            path = name
            continue
        else:
            ln = row
        if n == GREP_CAP:
            more = True
            break
        out(ln)
        n += 1
    if not n:
        out("no matches")
    elif more:  # git is stopped there, so the rest is not counted
        out("(more matches not shown; narrow the regex or the path)")
    return 0


# --- files -------------------------------------------------------------------------

def _tree(r: Repo, sha: str, *flags: str) -> list[str]:
    """`ls-tree -r -z` of the root at sha: its entries."""
    rc, o, e = r.g("ls-tree", "-r", "-z", *flags, sha, "--", *([] if r.here == "." else [r.here]))
    if rc:
        err(e)
        raise Refused("git ls-tree failed at %s." % sha[:12])
    return text(o).split("\0")[:-1]


def _below(p: str, folder: str) -> bool:
    return p == folder or p.startswith(folder + "/")


def op_files(r: Repo, args: list[str], opts: list[Opt]) -> int:
    sha = r.rev(args[0])
    pats, rest = _split("files", args, opts)
    if pats[0].startswith("@") and not any(f == "-e" for f, _, _ in opts):
        raise Refused("'%s': files takes no pattern file; give each alternative in its own -e, and a regex that "
                      "starts with @ too: -e '%s'." % (pats[0], pats[0]))
    specs = _specs(r, rest)
    res = []
    for p in _sized(pats):
        try:
            res.append(re.compile(p, re.IGNORECASE if any(f == "-i" for f, _, _ in opts) else 0))
        except (re.error, OverflowError, RecursionError) as e:
            raise Refused("'%s' is not a regex Python's re can compile (%s); files takes Python's regexes, "
                          "not git's." % (p, e)) from None
    plain = [s for s in specs if not _GLOB.search(s)]
    globs = [s for s in specs if _GLOB.search(s)]
    hits = [p for p in _tree(r, sha, "--name-only")
            if (r.here in plain or any(_below(p, s) for s in plain) or any(fnmatch.fnmatchcase(p, s) for s in globs))
            and any(x.search(p) for x in res)]
    out("@%s files %s in %s" % (sha[:12], "|".join(pats), " ".join(specs)))
    for p in hits[:FILES_CAP]:
        out("%s @%s" % (p, sha[:12]))
    if not hits:
        out("no matches")
    elif len(hits) > FILES_CAP:
        out("(%d more not shown; narrow the regex or the path)" % (len(hits) - FILES_CAP))
    return 0


# --- the bulk list -------------------------------------------------------------------

class Pair(NamedTuple):
    """A folder and an extension (glob), or one file (literal), left out of a grep."""
    big: int     # bytes of its large files
    nbig: int    # large files
    nsmall: int  # the small files the glob hides with them
    kind: str    # "glob" or "literal"
    folder: str  # from the repository's top folder; the instance's root as r.here
    name: str    # the extension; of a literal, the file's path


def _odd(s: str) -> bool:
    """A name that can't be stored as a line or passed as an argument."""
    return any(c < " " or c == "\x7f" or "\udc80" <= c <= "\udcff" for c in s)


def _folder(r: Repo, path: str) -> str:
    """path's folder, cut to BULK_DEPTH levels below the root."""
    d = path[len(r.pre) + 1 if r.pre else 0:].rpartition("/")[0]
    cutd = "/".join(d.split("/")[:BULK_DEPTH]) if d else ""
    return "/".join(x for x in (r.pre, cutd) if x) or "."


def _ext(path: str) -> str:
    name = path.rpartition("/")[2]
    return name.rpartition(".")[2] if "." in name else ""


def _folder_ok(r: Repo, folder: str) -> bool:
    """A folder a glob pair can name: the root, or what path_ok takes."""
    if folder == r.here:
        return True
    try:
        return not _odd(folder) and r.path_ok(folder, glob=True) == folder
    except Refused:
        return False


def _literal_ok(r: Repo, folder: str) -> bool:
    """A folder whose large files are named one by one: one a glob could
    name, or, where git takes a backslash as a character, one with it."""
    return (_BACKSLASH and "\\" in folder and not _odd(folder)) or _folder_ok(r, folder)


def _build(r: Repo, sha: str) -> list[Pair]:
    blobs: list[tuple[str, int]] = []
    for ent in _tree(r, sha, "-l"):
        meta, _, p = ent.partition("\t")
        m = meta.split()
        if len(m) == 4 and m[1] == "blob" and m[3].isdigit():
            blobs.append((p, int(m[3])))
    # The folders a glob names, per extension.
    named: dict[str, set[str]] = {}
    for p, size in blobs:
        f, e = _folder(r, p), _ext(p)
        if size > BULK_MIN and e and _EXT.fullmatch(e) and not _odd(e) and _folder_ok(r, f):
            named.setdefault(e, set()).add(f)

    def owner(p: str) -> tuple[str, str, str] | None:
        """The glob pair that hides p: the shortest of p's folders named for
        its extension (the root's own glob hides only the root's files)."""
        f, e = _folder(r, p), _ext(p)
        folders = named.get(e, set())
        if f == r.here:
            return ("glob", f, e) if f in folders else None
        parts = f.split("/")
        ups = ("/".join(parts[:i]) for i in range(1, len(parts) + 1))
        return next((("glob", u, e) for u in ups if u in folders and u != r.here), None)

    count: dict[tuple[str, str, str], list[int]] = {}
    for p, size in blobs:
        key = owner(p)
        if key is None and size > BULK_MIN and not _odd(p) and _literal_ok(r, _folder(r, p)):
            key = ("literal", _folder(r, p), p)
        if key is not None:
            c = count.setdefault(key, [0, 0, 0])
            c[0] += size if size > BULK_MIN else 0
            c[1 if size > BULK_MIN else 2] += 1
    return _sorted([Pair(c[0], c[1], c[2], *key) for key, c in count.items()])


def _sorted(pairs: list[Pair]) -> list[Pair]:
    return sorted(pairs, key=lambda p: (-p.big, p.folder, p.name))


def _pair(r: Repo, ln: str) -> Pair | None:
    """A stored line as a checked Pair, None for one that doesn't check."""
    w = ln.split("\t")
    if len(w) != 6 or not all(x.isascii() and x.isdigit() and len(x) < 19 for x in w[:3]) or any(
            _odd(x) for x in w):
        return None
    kind, folder, name = w[3:]
    if kind == "glob":
        ok = bool(_EXT.fullmatch(name)) and _folder_ok(r, folder)
    else:
        ok = (kind == "literal" and name[:1] not in ("", "/") and not wrapperlib.has_dots(name)
              and (not r.pre or name.startswith(r.pre + "/")) and folder == _folder(r, name)
              and _literal_ok(r, folder))
    return Pair(int(w[0]), int(w[1]), int(w[2]), kind, folder, name) if ok else None


def _first(r: Repo, sha: str, rest: bytes) -> bytes:
    """The cache file's first line: what the list was made for, and its hash."""
    return ("%s %s %s" % (sha, hashlib.sha256(rest).hexdigest(), r.here)).encode("utf-8", "surrogateescape")


def _read(r: Repo, sha: str, f: str) -> list[Pair] | None:
    try:
        with open(f, "rb") as fh:
            first, _, rest = fh.read().partition(b"\n")
    except OSError:
        return None
    if first != _first(r, sha, rest) or (rest and not rest.endswith(b"\n")):
        return None
    pairs = [_pair(r, ln) for ln in text(rest).split("\n")[:-1]]
    return _sorted([p for p in pairs if p]) if all(pairs) else None


def _write(r: Repo, sha: str, pairs: list[Pair]) -> None:
    """Saved for the next grep; a failure is ignored (the list is used
    unsaved). Written beside and moved: several agents' first greps race."""
    rest = "".join("%d\t%d\t%d\t%s\t%s\t%s\n" % p for p in pairs).encode("utf-8")
    tmp = ""
    try:
        f = "%s/bulk-%s.txt" % (r.cache(), sha[:12])
        tmp = "%s.%d.tmp" % (f, os.getpid())
        with open(tmp, "wb") as fh:
            fh.write(_first(r, sha, rest) + b"\n" + rest)
        os.replace(tmp, f)
    except (OSError, Refused):
        with contextlib.suppress(OSError):
            os.remove(tmp)


def bulk_list(r: Repo, sha: str) -> list[Pair]:
    """The SHA's bulk pairs, largest first: from the cache, else built and saved."""
    f = r.cached("bulk-%s.txt" % sha[:12])
    pairs = _read(r, sha, f) if f else None
    if pairs is None:
        pairs = _build(r, sha)
        _write(r, sha, pairs)
    return pairs


def exclusion(r: Repo, p: Pair) -> str:
    if p.kind == "literal":
        return ":(exclude,literal)" + p.name
    if p.folder == r.here:  # the root's own files only
        return ":(exclude,glob)%s*.%s" % ("" if r.here == "." else _GLOB.sub(r"[\g<0>]", r.here) + "/", p.name)
    return ":(exclude,glob)%s/**/*.%s" % (_GLOB.sub(r"[\g<0>]", p.folder), p.name)


def _sent(a: str) -> int:
    """An argument's characters on a command line, at most: quoted, a
    space after it, and (Windows) a backslash before each `"` and `\\`."""
    return len(a) + 3 + a.count('"') + a.count("\\")


def _bulk(r: Repo, sha: str, specs: list[str], argv: list[str]) -> tuple[list[str], str]:
    """(the exclusions a grep with these pathspecs and git arguments gets, its header line or "")."""
    # A pathspec's literal part, up to its first glob character. It lies in
    # the root's own pair when it names something in the root itself (no
    # folder: `dump.sql`, `du*`), in another pair when it is the pair's
    # folder or below it; `*.json` and `app/*.json` name nothing in the root.
    lit = [_GLOB.split(s, maxsplit=1)[0] for s in specs if s != r.here]
    at_root = any(o and "/" not in o for o in (x[len(r.pre) + 1 if r.pre else 0:] for x in lit))
    own = [o.rstrip("/") for o in lit]
    size = sum(_sent(a) for a in [r.exe, "-C", r.top, "--no-pager", "-c", "core.quotepath=off", *argv])
    taken: list[Pair] = []
    excl: list[str] = []
    used = 0
    for p in bulk_list(r, sha):
        if at_root if p.folder == r.here else any(_below(o, p.folder) for o in own):
            continue  # the call asks for this folder itself
        x = exclusion(r, p)
        used += _sent(x)
        if used >= EXCL_MAX or size + used >= CMD_MAX:
            break  # the rest, smaller, stay searched
        taken.append(p)
        excl.append(x)
    if not taken:
        return [], ""
    return excl, "(bulk not searched: %d large and %d small files in %d folders; --bulk searches them)" % (
        sum(p.nbig for p in taken), sum(p.nsmall for p in taken), len({p.folder for p in taken}))
