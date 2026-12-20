"""gitcite.py: git.py's citation checks: verify and drift of one citation
`<path>#L<x>-L<y> @<sha>`, and verify-all and drift-all of every citation in
a file. A sibling module of the type's folder (docs/adr.md, 4): never run,
never in the contract's `scripts:`; git.py imports it.

verify: `ok: <path>#L<x>-L<y> @<sha12>`, with ` (wide: <n> lines)` after it
when the range is over WIDE lines, or `broken: ...` (exit 1) when the file
is missing at the SHA or shorter than the range. drift compares the range
with the instance's ref: `unchanged`, `changed-elsewhere`, `moved
L<x'>-L<y'>`, `changed-overlap`, `renamed <path>` or `deleted`, each
followed by `(<ref> @<sha12>)`.

Git processes: the commits and files of a call are read by one `git
cat-file --batch` per clone (`batch`), whatever the number of citations;
drift adds one rev-parse of the ref per clone and a diff per changed file
and SHA.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from collections import Counter
from typing import IO

import wrapperlib
from gitrepo import NO_COMMIT, Repo, err, lines, rng, text
from wrapperlib import Refused, out

CITE_MAX = 300
WIDE = 60  # lines; a longer cited range is noted as wide
_CITE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*#L[0-9]{1,7}(?:-L[0-9]{1,7})? @[0-9a-f]{7,40}", re.ASCII)
_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/ -]*", re.ASCII)
_HEAD = re.compile(rb"([0-9a-f]+) ([a-z]+) ([0-9]+)")
_NONE = ("", "", 0)


def _answers(src: IO[bytes], names: list[str], got: dict[str, tuple[str, str, int]]) -> bool:
    """cat-file --batch's answers to names, read into got as they come
    (no body is kept); False when the output ends before the last answer
    is whole."""
    for n in names:
        head = src.readline()
        if not head.endswith(b"\n"):
            return False
        m = _HEAD.fullmatch(head[:-1])
        if not m:  # `<name> missing` or `<name> ambiguous`
            continue
        left, nl, last = int(m.group(3)), 0, b"\n"
        while left:
            chunk = src.read(min(left, 1 << 16))
            if not chunk:
                return False
            left, nl, last = left - len(chunk), nl + chunk.count(b"\n"), chunk[-1:]
        if src.read(1) != b"\n":
            return False
        got[n] = text(m.group(1)), text(m.group(2)), nl + (last != b"\n")  # a last line without a newline counts
    return True


def batch(r: Repo, names: list[str]) -> dict[str, tuple[str, str, int]]:
    """(object id, type, lines) of each name git knows, by one `git cat-file
    --batch`. It answers in input order: `<oid> <type> <size>` and size
    bytes of body, a folder (tree) or a tag as well as a blob or a commit,
    so every answer is read by its size; `<name> missing` or `<name>
    ambiguous` gives no entry, and what git says of such a name on stderr
    is dropped (as rev-parse --quiet said nothing). A name is one input
    line: no LF in it, no CR at its end (_Asked.ask). When git fails or
    stops before its last answer is whole (an object it can't read),
    Refused with its first fatal: line, else its first error: line: half
    an answer is never judged."""
    argv = [r.exe, "-C", r.top, "--no-pager", "-c", "core.quotepath=off", "cat-file", "--batch"]
    got = dict[str, tuple[str, str, int]]()
    with tempfile.TemporaryFile() as ask, tempfile.TemporaryFile() as errs:  # files: a full pipe would block git
        ask.write("".join(n + "\n" for n in names).encode("utf-8", "surrogateescape"))
        ask.seek(0)
        try:
            p = subprocess.Popen(argv, env=r.env, stdin=ask, stdout=subprocess.PIPE, stderr=errs)
        except OSError as e:
            raise Refused("%s can't be run: %s" % (argv[0], e.strerror)) from None
        with p:
            whole = p.stdout is not None and _answers(p.stdout, names, got)
        if not whole or p.returncode != 0:
            errs.seek(0)
            said = lines(errs.read().replace(b"\r", b""))
            why = next((ln for pre in ("fatal:", "error:") for ln in said if ln.startswith(pre)),
                       said[0] if said else "")
            raise Refused("git cat-file failed: %s" % (why or "exit code %d" % p.returncode))
    return got


def drift_of(x: int, y: int, hunks: list[str]) -> str:
    """The range Lx-Ly against `@@ -a,b +c,d @@` hunk headers (-U0):
    changed-overlap, moved L<x'>-L<y'> or changed-elsewhere."""
    hit, shift = False, 0
    for h in hunks:
        f = h.split()
        o, n = f[1].split(","), f[2].split(",")
        a, b = int(o[0][1:]), 1 if len(o) == 1 or o[1] == "" else int(o[1])
        d = 1 if len(n) == 1 or n[1] == "" else int(n[1])
        if b == 0:  # lines added after line a
            if x <= a < y:
                hit = True
            elif a < x:
                shift += d
        elif a <= y and a + b - 1 >= x:
            hit = True
        elif a + b - 1 < x:
            shift += d - b
    if hit:
        return "changed-overlap"
    if shift:
        return "moved L%d-L%d" % (x + shift, y + shift)
    return "changed-elsewhere"


_Cite = tuple[str, str, str, int, int, str]  # rev as given and as git takes it, path, x, y, a refusal


class _Asked:
    """One clone's part of a call: the citations' names, asked in one
    batch (each name once), and the answers judged as verify or drift."""

    def __init__(self, r: Repo, op: str) -> None:
        self.r, self.op = r, op
        self.names = dict[str, None]()
        self.got = dict[str, tuple[str, str, int]]()
        self.diffs = dict[tuple[str, ...], list[str]]()
        # For drift, the SHA of the instance's ref here, or the refusal
        # for a citation that gets as far as comparing with it.
        self.ref: str | Refused | None = None
        if op == "drift":
            try:
                self.ref = r.rev("ref")
            except Refused as e:
                self.ref = e

    def ask(self, rev: str, path: str, span: str) -> _Cite:
        """A citation's arguments, checked as verify and drift check them,
        and its names noted for the batch: its commit, its file there and,
        for drift, its file at the ref. Refused for the revision; the
        path's or range's refusal is kept, since it comes after the answer
        on the commit (judge). A path with an LF or ending in CR names no
        file here (the batch reads lines)."""
        name = self.r.rev_name(rev)
        self.names[name + "^{commit}"] = None
        try:
            p = self.r.path_ok(path)
            x, y = rng(span)
        except Refused as e:
            return rev, name, "", 0, 0, str(e)
        if not p.endswith("\r") and "\n" not in p:
            # ^{commit}: a short SHA that is also a tree's is still the commit.
            self.names["%s^{commit}:%s" % (name, p)] = None
            if isinstance(self.ref, str):
                self.names["%s:%s" % (self.ref, p)] = None
        return rev, name, p, x, y, ""

    def read(self) -> None:
        self.got = batch(self.r, list(self.names))

    def diff(self, *args: str) -> list[str]:
        """git diff's output lines, once per arguments."""
        if args not in self.diffs:
            rc, o, e = self.r.g("diff", "--no-ext-diff", "--no-textconv", *args)
            err(e)
            self.diffs[args] = lines(o)
        return self.diffs[args]

    def judge(self, c: _Cite) -> tuple[str, bool, bool]:
        """(result line, ok, wide) of verify or drift from the batch's
        answers; Refused as the op refuses. Anything but a blob (missing, a folder)
        is a file that does not exist."""
        rev, name, p, x, y, bad = c
        sha, kind, _ = self.got.get(name + "^{commit}", _NONE)
        if kind != "commit":
            raise Refused(NO_COMMIT % rev)
        if bad:
            raise Refused(bad)
        oid, kind, total = self.got.get("%s^{commit}:%s" % (name, p), _NONE)
        if kind != "blob":
            return "broken: %s does not exist at %s" % (p, sha[:12]), False, False
        if y > total:
            return "broken: %s has %d lines at %s, the citation ends at L%d" % (p, total, sha[:12], y), False, False
        if self.op == "verify":
            n = y - x + 1
            wide = " (wide: %d lines)" % n if n > WIDE else ""
            return "ok: %s#L%d-L%d @%s%s" % (p, x, y, sha[:12], wide), True, n > WIDE
        ref = self.ref
        if not isinstance(ref, str):
            raise Refused(str(ref))
        at = "(%s @%s)" % (self.r.iref, ref[:12])
        new = self.got.get("%s:%s" % (ref, p), _NONE)[0]
        if new == oid:
            return "unchanged " + at, True, False
        names = [] if new else self.diff("-M", "--name-status", sha, ref, "--", self.r.here)
        status = [ln.split("\t") for ln in names]
        # No object at the ref, but a type change (T): a submodule entry,
        # whose commit this clone doesn't have; compared as a changed file.
        if not new and ["T", p] not in status:
            to = next((f[2] for f in status if len(f) > 2 and f[0].startswith("R") and f[1] == p), "")
            return ("renamed %s %s" % (to, at) if to else "deleted " + at), True, False
        hunks = [h for h in self.diff("-U0", sha, ref, "--", p) if h.startswith("@@")]
        return "%s %s" % (drift_of(x, y, hunks), at), True, False


def check(r: Repo, op: str, rev: str, path: str, span: str) -> tuple[str, bool]:
    """(result line, ok) of verify or drift; Refused as the op refuses."""
    a = _Asked(r, op)
    c = a.ask(rev, path, span)
    a.read()
    return a.judge(c)[:2]


def one(r: Repo, op: str, args: list[str]) -> int:
    line, ok = check(r, op, *args)
    out(line)
    return 0 if ok else 1


def _clone(r: Repo, sha: str, clones: dict[str, Repo]) -> Repo:
    """The clone to check a citation at sha in, as verify and drift pick
    theirs: r, the first usable root, when it has the SHA or is the only
    root; else the first usable root that has it (pick_root), r if none."""
    if sha not in clones:
        here = len(r.inst.values("roots")) < 2 or r.out1("rev-parse", "--verify", "--quiet", sha + "^{commit}")
        clones[sha] = r if here else Repo(r.inst, sha)
    return clones[sha]


def _cites(r: Repo, f: str) -> tuple[str, list[str]]:
    """(the file as named in messages, its distinct citations in order) of
    @<path below the cache> or a path relative to the wiki."""
    pf = f[1:] if f.startswith("@") else f
    if not _FILE.fullmatch(pf):
        raise Refused("'%s': give @<path below %s/> or a path relative to the wiki." % (f, r.cshow))
    if wrapperlib.has_dots(pf):
        raise Refused("'.' and '..' are not allowed in the file path.")
    path = r.cached(pf) if f.startswith("@") else r.inst.root + "/" + pf
    if not os.path.isfile(path):
        raise Refused("'%s' not found." % (path or r.cshow + "/" + pf))
    with open(path, "rb") as fh:
        body = fh.read().replace(b"\r", b"").decode("utf-8", "surrogateescape")
    return pf, list(dict.fromkeys(_CITE.findall(body)))


def _ask(r: Repo, op: str, cites: list[str]) -> list[tuple[str, _Asked | None, _Cite | str]]:
    """Per citation, in the file's order: its clone's batch and its checked
    arguments, or (None, the refusal) when its clone can't be used. Every
    clone is asked first, each name once; the answers are read before this
    returns."""
    clones, asked = dict[str, Repo](), dict[str, _Asked]()
    jobs: list[tuple[str, _Asked | None, _Cite | str]] = []
    for c in cites:
        p, span, sha = c.split("#", 1)[0], c.split(" @", 1)[0].split("#", 1)[1], c.rsplit("@", 1)[1]
        try:
            cr = _clone(r, sha, clones)
            if cr.top not in asked:
                asked[cr.top] = _Asked(cr, op)
            jobs.append((c, asked[cr.top], asked[cr.top].ask(sha, p, span)))
        except Refused as e:
            jobs.append((c, None, str(e)))
    for a in asked.values():
        a.read()
    return jobs


def all_(r: Repo, op: str, args: list[str]) -> int:
    """Every citation <path>#L<x>[-L<y>] @<sha> in a file, each checked as
    verify or drift checks it, in a clone that has its SHA (_clone), from
    one batch per clone."""
    pf, cites = _cites(r, args[0])
    if not cites:
        out("no citations found in %s" % pf)
        return 0
    if len(cites) > CITE_MAX:
        raise Refused("%d citations in %s; at most %d per call." % (len(cites), pf, CITE_MAX))
    jobs = _ask(r, op, cites)
    bad, wide, kinds = 0, 0, Counter[str]()
    for c, asked, pc in jobs:
        try:
            if asked is None or isinstance(pc, str):
                raise Refused(str(pc))
            res, ok, over = asked.judge(pc)
        except Refused as e:
            res, ok, over = str(e), False, False
        bad += not ok
        kind = re.split("[ :]", res, maxsplit=1)[0]
        kinds[kind] += 1
        wide += over  # verify's wide note; the kind stays ok
        # Only what needs attention, unless --all.
        if kind not in ("ok", "unchanged") or over or len(args) == 2:
            out("%s -> %s" % (c, res))
    out("%d citations: %s%s" % (len(cites), ", ".join(
        "%d %s" % (kinds[k], k) for k in sorted(kinds, key=wrapperlib.sort_key)),
        "; %d wide (over %d lines)" % (wide, WIDE) if wide else ""))
    if op == "drift":
        out("compared with %s as of the last fetch; fetch first (an agent) if that is old." % r.iref)
        r.fetch_note()
    return 1 if bad else 0
