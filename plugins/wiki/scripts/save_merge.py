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
left exactly as git left it. A write goes through a temporary file in the
same folder with the original's mode, then os.replace. Git calls on a
conflict: two `cat-file` per conflicted file with a rule, one `add` when
anything resolved.

commit_lines (the refusals that print a `look:` line): a
`commit: <short sha> <subject>` line per commit in from..to that changes the
paths needing permission (literal pathspecs, oldest first, at most 20 then
`commit: ... and <n> more`), from one `git rev-list` call with the paths on
stdin; none when git fails, the list is empty or a path holds a newline.
"""

from __future__ import annotations

import os
import shutil
import tempfile

import merge_rules
import save

MAX_COMMITS = 20


def resolve_rules(g: save.Git, files: list[str]) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """Resolve the rule-shaped hunks of the unmerged files: a file with every
    hunk resolved is written and staged, one with some is written and stays
    unmerged, any other is left as git left it. Returns ((path, rule)
    resolved, paths still unmerged, warnings), each sorted."""
    done: list[tuple[str, str]] = []
    left: list[str] = []
    for path in files:
        r = resolve_file(g, path)
        if r is not None and r.left == 0:
            done.append((path, r.rule))
        else:
            left.append(path)
    warns: list[str] = []
    if done:
        w = stage(g, [p for p, _ in done])
        if w is not None:
            warns.append(w)
            left += [p for p, _ in done]
            done = []
    return sorted(done), sorted(left), warns


def resolve_file(g: save.Git, path: str) -> merge_rules.Resolved | None:
    """One unmerged file: its rule's result, written to the working tree;
    None when the file is left as git left it."""
    if merge_rules.rule_for(path) is None or save.is_control(path):
        return None
    full = os.path.join(str(g.root), path)
    if os.path.islink(full) or not os.path.isfile(full):
        return None
    try:
        with open(full, "rb") as f:
            data = f.read()
    except OSError:
        return None
    ours, theirs = g.blob(":2:" + path), g.blob(":3:" + path)
    r = merge_rules.resolve(path, data, ours, theirs)
    if r is None or not write(full, r.data):
        return None
    return r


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
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False
    return True


def stage(g: save.Git, paths: list[str]) -> str | None:
    """`git add` the resolved files: None, or the warning when it failed."""
    r = g.run("--literal-pathspecs", "add", "--", *paths)
    if r.returncode == 0:
        return None
    why = " ".join(save._lines(r.stderr)) or "git add failed"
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
    lines = ["commit: " + save.printable(s) for s in subs[:MAX_COMMITS]]
    if len(subs) > MAX_COMMITS:
        lines.append("commit: ... and %d more" % (len(subs) - MAX_COMMITS))
    return lines
