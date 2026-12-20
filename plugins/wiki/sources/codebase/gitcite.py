"""gitcite.py: git.py's citation checks: verify and drift of one citation
`<path>#L<x>-L<y> @<sha>`, and verify-all and drift-all of every citation in
a file. A sibling module of the type's folder (docs/adr.md, 4): never run,
never in the contract's `scripts:`; git.py imports it.

verify: `ok: <path>#L<x>-L<y> @<sha12>`, or `broken: ...` (exit 1) when the
file is missing at the SHA or shorter than the range. drift compares the
range with the instance's ref: `unchanged`, `changed-elsewhere`, `moved
L<x'>-L<y'>`, `changed-overlap`, `renamed <path>` or `deleted`, each
followed by `(<ref> @<sha12>)`.
"""

from __future__ import annotations

import os
import re
from collections import Counter

import wrapperlib
from gitrepo import Repo, err, lines, rng
from wrapperlib import Refused, out

CITE_MAX = 300
_CITE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*#L[0-9]{1,7}(?:-L[0-9]{1,7})? @[0-9a-f]{7,40}", re.ASCII)
_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/ -]*", re.ASCII)
_BATCH_LINE = re.compile(r"([0-9a-f]+) blob [0-9]+", re.ASCII)


def file_oid(r: Repo, sha: str, p: str) -> str | None:
    """The blob's object id if <sha>:<path> is a file (one git call).
    batch-check reads lines: a path with an LF or ending in CR names no
    file here, as for rev-parse."""
    if p.endswith("\r") or "\n" in p:
        return None
    o = r.g("cat-file", "--batch-check", data=("%s:%s\n" % (sha, p)).encode("utf-8", "surrogateescape"))[1]
    m = _BATCH_LINE.fullmatch(o.decode("utf-8", "surrogateescape").rstrip("\n"))
    return m.group(1) if m else None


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


def check(r: Repo, op: str, rev: str, path: str, span: str) -> tuple[str, bool]:
    """(result line, ok) of verify or drift; Refused as the op refuses."""
    sha = r.rev(rev)
    p = r.path_ok(path)
    x, y = rng(span)
    oid = file_oid(r, sha, p)
    if oid is None:
        return "broken: %s does not exist at %s" % (p, sha[:12]), False
    rc, o, e = r.g("cat-file", "blob", "%s:%s" % (sha, p))
    err(e)
    total = len(lines(o))
    if y > total:
        return "broken: %s has %d lines at %s, the citation ends at L%d" % (p, total, sha[:12], y), False
    if op == "verify":
        return "ok: %s#L%d-L%d @%s" % (p, x, y, sha[:12]), True
    rsha = r.rev("ref")
    at = "(%s @%s)" % (r.iref, rsha[:12])
    new = r.out1("rev-parse", "--verify", "--quiet", "%s:%s" % (rsha, p)) or ""
    if new == oid:
        return "unchanged " + at, True
    if not new:
        rc, o, e = r.g("diff", "--no-ext-diff", "--no-textconv", "-M", "--name-status", sha, rsha, "--", r.here)
        err(e)
        to = next((f[2] for f in (ln.split("\t") for ln in lines(o))
                   if len(f) > 2 and f[0].startswith("R") and f[1] == p), "")
        return ("renamed %s %s" % (to, at) if to else "deleted " + at), True
    rc, o, e = r.g("diff", "--no-ext-diff", "--no-textconv", "-U0", sha, rsha, "--", p)
    err(e)
    return "%s %s" % (drift_of(x, y, [h for h in lines(o) if h.startswith("@@")]), at), True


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


def all_(r: Repo, op: str, args: list[str]) -> int:
    """Every citation <path>#L<x>[-L<y>] @<sha> in a file, checked one by
    one, each in a clone that has its SHA (_clone)."""
    f = args[0]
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
    cites = list(dict.fromkeys(_CITE.findall(body)))
    if not cites:
        out("no citations found in %s" % pf)
        return 0
    if len(cites) > CITE_MAX:
        raise Refused("%d citations in %s; at most %d per call." % (len(cites), pf, CITE_MAX))
    bad, kinds, clones = 0, Counter[str](), dict[str, Repo]()
    for c in cites:
        p, span, sha = c.split("#", 1)[0], c.split(" @", 1)[0].split("#", 1)[1], c.rsplit("@", 1)[1]
        try:
            res, ok = check(_clone(r, sha, clones), op, sha, p, span)
        except Refused as e:
            res, ok = str(e), False
        bad += not ok
        kind = re.split("[ :]", res, maxsplit=1)[0]
        kinds[kind] += 1
        # Only what needs attention, unless --all.
        if kind not in ("ok", "unchanged") or len(args) == 2:
            out("%s -> %s" % (c, res))
    out("%d citations: %s" % (len(cites), ", ".join(
        "%d %s" % (kinds[k], k) for k in sorted(kinds, key=wrapperlib.sort_key))))
    if op == "drift":
        out("compared with %s as of the last fetch; fetch first (an agent) if that is old." % r.iref)
        r.fetch_note()
    return 1 if bad else 0
