"""save/merge.py: the git glue of save's merge and of its permission refusals.

It prints nothing: warnings are returned for save.py to print. A save killed
while a file is written can leave a `.save-merge-*` file beside it
(untracked, safe to delete).
"""

from __future__ import annotations

import os
import re

from wikiplugin.save import merge_rules, save
from wikiplugin.shared import sourcelib

MAX_COMMITS = 20
SUBJECT_MAX = 200  # characters of a commit: line's subject (sync-status cuts paths alike)
_START = re.compile(rb"^<<<<<<< ", re.MULTILINE)


def resolve_rules(g: save.Git, files: list[str]) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """((path, rule) resolved, paths still unmerged, warnings). A file with
    every hunk resolved is written and staged, one with some is written and
    stays unmerged, any other is left as git left it."""
    datas = {p: d for p in files if (d := candidate(g, p)) is not None}
    sides = stages(g, list(datas))
    done: list[tuple[str, str]] = []
    warns: list[str] = []
    for path, data in datas.items():
        r, ws = resolve_file(path, os.path.join(str(g.root), path), data, sides.get(path, (None, None)))
        warns += ws
        if r is not None and r.left == 0:
            done.append((path, r.rule))
    if done:
        w = stage(g, [p for p, _ in done])
        if w is not None:
            warns.append(w)
            done = []
    ok = {p for p, _ in done}
    return sorted(done), sorted(p for p in files if p not in ok), warns


def candidate(g: save.Git, path: str) -> bytes | None:
    """The working-tree bytes of an unmerged file the rules may touch, else None."""
    if (merge_rules.rule_for(path) is None or save.is_control(path)
            or save.printable(path) != path):
        return None
    full = os.path.join(str(g.root), path)
    if os.path.islink(full) or not os.path.isfile(full):
        return None
    try:
        with open(full, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\r" in data or b"\0" in data or not _START.search(data):
        return None
    return data


def stages(g: save.Git, paths: list[str]) -> dict[str, tuple[bytes | None, bytes | None]]:
    """Each path's index stages :2: and :3: (None: missing); {} when git fails."""
    if not paths:
        return {}
    specs = [s + p for p in paths for s in (":2:", ":3:")]
    r = g.run("cat-file", "--batch", input="".join(x + "\n" for x in specs).encode("utf-8", "surrogateescape"))
    blobs = _batch(r.stdout, len(specs)) if r.returncode == 0 else None
    if blobs is None:
        return {}
    return {p: (blobs[2 * i], blobs[2 * i + 1]) for i, p in enumerate(paths)}


def _batch(out: bytes, n: int) -> list[bytes | None] | None:
    """n objects of `cat-file --batch` output (None: missing), or None for other output."""
    got: list[bytes | None] = []
    pos = 0
    for _ in range(n):
        nl = out.find(b"\n", pos)
        head = out[pos:nl].split() if nl >= 0 else []
        if head[-1:] == [b"missing"]:
            got.append(None)
            pos = nl + 1
            continue
        if len(head) != 3 or head[1] != b"blob" or not head[2].isdigit():
            return None
        end = nl + 1 + int(head[2])
        if out[end:end + 1] != b"\n":
            return None
        got.append(out[nl + 1:end])
        pos = end + 1
    return got if pos == len(out) else None


def resolve_file(path: str, full: str, data: bytes,
                 sides: tuple[bytes | None, bytes | None]) -> tuple[merge_rules.Resolved | None, list[str]]:
    """The rule's result, written to full, and the warnings; None when the
    file is left as git left it."""
    try:
        r = merge_rules.resolve(path, data, *sides)
    except Exception as e:  # noqa: BLE001  # a bug in a rule never stops the merge's report
        return None, ["warning: couldn't apply the merge rules to %s (%s); resolve it by hand"
                      % (path, type(e).__name__)]
    if r is None or not write(full, r.data):
        return None, []
    return r, []


def write(full: str, data: bytes) -> bool:
    """False, and the file as it was, on any error."""
    try:
        os.stat(full)  # a file removed meanwhile stays removed
        sourcelib.replace_file(full, data, ".save-merge-")
    except OSError:
        return False
    return True


def stage(g: save.Git, paths: list[str]) -> str | None:
    """`git add` the resolved files: None, or the warning when it failed."""
    nul = "".join(p + "\0" for p in paths).encode("utf-8", "surrogateescape")
    try:
        r = g.run("--literal-pathspecs", "add", "--pathspec-from-file=-", "--pathspec-file-nul", input=nul)
    except save.Refused as e:
        why = e.reason
    else:
        if r.returncode == 0:
            return None
        why = " ".join(save.output_lines(r.stderr)) or "git add failed"
    return ("warning: couldn't stage %s (%s); stage them with the merge"
            % (save.printable(" ".join(paths)), save.printable(why)))


def commit_lines(g: save.Git, frm: str, to: str, perm: list[str]) -> list[str]:
    """`commit: <short sha> <subject>` per commit in frm..to that changes the
    paths in perm, oldest first; [] when git fails."""
    # An empty path list would list every commit; a newline can't go on stdin.
    if not perm or any("\n" in p or "\r" in p for p in perm):
        return []
    paths = "".join(p + "\n" for p in perm).encode("utf-8", "surrogateescape")
    r = g.run("--literal-pathspecs", "rev-list", "--reverse", "--encoding=UTF-8", "--format=%h %s",
              "--stdin", input=("%s..%s\n--\n" % (frm, to)).encode("ascii") + paths)
    if r.returncode != 0:
        return []
    out = r.stdout.decode("utf-8", "replace").split("\n")
    if out[-1] == "":
        out.pop()
    # git prints `commit <sha>` before each formatted line.
    if len(out) % 2 or not all(h.startswith("commit ") for h in out[0::2]):
        return []
    subs = out[1::2]
    lines = ["commit: %s %s" % (h, _cut(save.printable(sub)))
             for h, _, sub in (s.partition(" ") for s in subs[:MAX_COMMITS])]
    if len(subs) > MAX_COMMITS:
        lines.append("commit: ... and %d more" % (len(subs) - MAX_COMMITS))
    return lines


def _cut(s: str) -> str:
    return s if len(s) <= SUBJECT_MAX else s[:SUBJECT_MAX - 1] + "\u2026"
