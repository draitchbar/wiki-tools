"""save_merge.py: the git glue of save's merge and of its permission refusals.

save.py imports it lazily, at its two call sites; it prints nothing and
returns its warnings for save to print.

resolve_rules (integrate(), on a merge conflict): each unmerged file that has
a rule (merge_rules.py) and is no control file (save.py's _CONTROL, at any
depth: a protected file stays the user's) is read from the working tree as
git left it, with both whole sides from the index (stages :2: and :3:), and
handed to merge_rules.resolve. A file with every hunk resolved is written and
staged (one `git add` for all of them); a file with some resolved is written
with only the rest marked and stays unmerged; any other file (no rule, a
symlink, unreadable, a side missing, nothing resolved, a failed write) is
left exactly as git left it. A file is read only when its path is
printable and it holds a start marker and no \r or \0; a rule that fails
(an exception) leaves its file with a warning. A write goes through a
temporary file `.save-merge-*` in the same folder with the original's mode,
then os.replace; a save killed between the two can leave that file behind
(untracked, safe to delete). Git calls on a conflict: one `cat-file --batch`
for the stages of every file read, one `add` (paths on stdin) when anything
resolved; a failed add leaves those files unmerged, with a warning.

commit_lines (the refusals that print a `look:` line): a
`commit: <short sha> <subject>` line per commit in from..to that changes the
paths needing permission (literal pathspecs, oldest first, at most 20 then
`commit: ... and <n> more`; a subject cut to 200 characters with …), from
one `git rev-list` call with the paths on stdin; none when git fails, the
list is empty or a path holds a newline.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile

import merge_rules
import save

MAX_COMMITS = 20
SUBJECT_MAX = 200  # characters of a commit: line's subject (sync-status cuts paths alike)
_START = re.compile(rb"^<<<<<<< ", re.MULTILINE)


def resolve_rules(g: save.Git, files: list[str]) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """Resolve the rule-shaped hunks of the unmerged files: a file with every
    hunk resolved is written and staged, one with some is written and stays
    unmerged, any other is left as git left it. Returns ((path, rule)
    resolved, paths still unmerged, warnings), each sorted."""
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
    """The working-tree bytes of an unmerged file the rules may touch: one
    with a rule, no control file, a printable path, a regular file (no
    symlink) holding a start marker and no \r or \0; else None, before
    any git call."""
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
    """Each path's index stages :2: and :3: (None: missing), from one
    `cat-file --batch`; {} when there is nothing to read or git fails."""
    if not paths:
        return {}
    specs = [s + p for p in paths for s in (":2:", ":3:")]
    r = g.run("cat-file", "--batch", input="".join(x + "\n" for x in specs).encode("utf-8", "surrogateescape"))
    blobs = _batch(r.stdout, len(specs)) if r.returncode == 0 else None
    if blobs is None:
        return {}
    return {p: (blobs[2 * i], blobs[2 * i + 1]) for i, p in enumerate(paths)}


def _batch(out: bytes, n: int) -> list[bytes | None] | None:
    """n objects of `cat-file --batch` output (None: missing); None when
    the output isn't that."""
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
    """One file: its rule's result, written to full, and the warnings; None
    when the file is left as git left it (also when the rules fail)."""
    try:
        r = merge_rules.resolve(path, data, *sides)
    except Exception as e:  # noqa: BLE001  # a bug in a rule never stops the merge's report
        return None, ["warning: couldn't apply the merge rules to %s (%s); resolve it by hand"
                      % (path, type(e).__name__)]
    if r is None or not write(full, r.data):
        return None, []
    return r, []


def write(full: str, data: bytes) -> bool:
    """data to the file full, through a temporary file beside it with its
    mode; False (and the file as it was) on any error."""
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(full), prefix=".save-merge-")
    except OSError:
        return False
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        shutil.copymode(full, tmp)
        os.replace(tmp, full)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        return False
    return True


def stage(g: save.Git, paths: list[str]) -> str | None:
    """`git add` the resolved files: None, or the warning when it failed."""
    nul = "".join(p + "\0" for p in paths).encode("utf-8", "surrogateescape")
    try:
        r = g.run("--literal-pathspecs", "add", "--pathspec-from-file=-", "--pathspec-file-nul", input=nul)
    except Exception as e:  # noqa: BLE001  # only a warning: git couldn't be started (a Refused, maybe of a second copy of save)
        why = str(getattr(e, "reason", "") or "%s: %s" % (type(e).__name__, e))
    else:
        if r.returncode == 0:
            return None
        why = " ".join(save.output_lines(r.stderr)) or "git add failed"
    return ("warning: couldn't stage %s (%s); stage them with the merge"
            % (save.printable(" ".join(paths)), save.printable(why)))


def commit_lines(g: save.Git, frm: str, to: str, perm: list[str]) -> list[str]:
    """`commit: <short sha> <subject>` per commit in frm..to that changes the
    paths in perm (literal pathspecs), oldest first; at most MAX_COMMITS, then
    `commit: ... and <n> more`; [] when git fails, perm is empty, or a path
    holds \\n or \\r. Subjects through save.printable()."""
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
    # Pairs: `commit <sha>`, then the formatted line.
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
