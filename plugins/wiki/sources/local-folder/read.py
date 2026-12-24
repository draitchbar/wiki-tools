"""read.py: read-only access to a local folder outside the wiki.

  {wiki} run local-folder read.py <key> new  [--root=<n>] '<YYYY-MM-DD|never>'
  {wiki} run local-folder read.py <key> list [--root=<n>] '<folder>'
  {wiki} run local-folder read.py <key> info [--root=<n>] '<path>'
  {wiki} run local-folder read.py <key> copy [--root=<n>] '<file>'

Run only by `wiki.py run`, as `<py> -I -S -X utf8 read.py ...`, never
imported by the plugin; it imports wrapperlib from the folder `wiki.py run`
names in WIKI_PLUGIN_SCRIPTS (without it, it exits with a message), and
nothing else of the plugin's. The model for a type's Python wrapper.
Run it from inside a wiki (any directory of its git repo).

Rules:
- <key> is a local-folder instance in <wiki>/.claude/sources/instances/.
- A path is relative, below one of the instance's roots: `.` is the root,
  a leading `./` is dropped, `.` and `..` segments are refused. The literal
  name is tried first; if no root holds it, each segment is matched with
  fnmatch (`*`, `?`, `[...]`, case-sensitive), so `?` stands in for a
  character the call form can't carry. list, info and copy need exactly
  one match; with several roots, `--root=<n>` (1 = the first root listed)
  picks one when a path would be ambiguous. A root that is a file is
  addressed as `.` or by its name.
- An absolute path (/x, ~/x, C:/x; /c/x on Windows) is still accepted, as
  the old form took it: matched literally, under a root, and printed
  absolute.
- Listing lines are `<f|d> <YYYY-MM-DD HH:MM> <bytes> <path>`, sorted by
  path; for a relative path or `new`, the path is below the root, and with
  several roots a line `root <n>: <root>` comes before each root's lines.
- `new` lists the files modified on or after the date (all with never).
- Nothing under a root is ever changed, and nothing is listed, read or
  copied through a link or junction. `copy` puts a copy, modification
  time kept, in ~/.cache/wiki-sources/<wiki>/<key>/<path below root>, where
  the ingest skill reads it, and prints `local-folder: copied to <path>`.

Errors: `local-folder: <message>` on stderr, exit 1.
"""

from __future__ import annotations

import os
import sys

d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
if not d:
    sys.exit("local-folder: run it as {wiki} run local-folder read.py ...")
sys.path.insert(0, d)
import datetime  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402
import time  # noqa: E402

import wrapperlib  # noqa: E402
from wrapperlib import Refused, Root, out  # noqa: E402

OPS = ("list", "info", "new", "copy")
USAGE = "usage: read.py <key> <list|info|new|copy> [--root=<n>] '<path or date>'"
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_ROOT_OPT = re.compile(r"--root=([0-9]+)", re.ASCII)


def _type_char(mode: int) -> str:
    """find's %y."""
    for test, c in ((stat.S_ISREG, "f"), (stat.S_ISDIR, "d"), (stat.S_ISLNK, "l"),
                    (stat.S_ISFIFO, "p"), (stat.S_ISSOCK, "s"), (stat.S_ISCHR, "c"),
                    (stat.S_ISBLK, "b")):
        if test(mode):
            return c
    return "U"


def line(path: str, shown: str) -> tuple[bytes, str] | None:
    """(sort key, listing line) for path, None if it is gone."""
    try:
        st = os.lstat(path)
    except OSError:
        return None
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))
    return (wrapperlib.sort_key(shown),
            "%s %s %d %s" % (_type_char(st.st_mode), when, st.st_size, shown))


def listing(entries: list[tuple[str, str]]) -> list[str]:
    """Listing lines for (path, shown) pairs, sorted by the shown path's
    bytes (LC_ALL=C sort -k5)."""
    got = [x for x in (line(p, s) for p, s in entries) if x is not None]
    return [ln for _, ln in sorted(got)]


def below(base: str, name: str) -> str:
    return name if base == "." else base + "/" + name


def _day(arg: str) -> datetime.date | None:
    """arg as a date; None unless it is a real YYYY-MM-DD."""
    if not _DATE.fullmatch(arg):
        return None
    try:
        return datetime.date.fromisoformat(arg)
    except ValueError:
        return None


def new(roots: list[Root], arg: str, several: bool) -> None:  # noqa: C901, PLR0912  # docs/adr.md, 22
    if arg == "never":
        since: float | None = None
    else:
        d = _day(arg)
        if d is None:
            raise Refused("date must be YYYY-MM-DD or never")
        try:
            since = time.mktime(d.timetuple())
        except (OverflowError, OSError, ValueError):
            # Outside the platform's time range (Windows: before 1970 or
            # far ahead): too early is no lower bound, too late lists nothing.
            since = float("-inf") if d.year < 2000 else float("inf")
    for r in roots:
        if not os.path.lexists(r.path):
            wrapperlib.note("root %s does not exist" % r.path)
            continue
        files: list[tuple[str, str]] = []
        if r.is_file():
            files.append((r.path, r.shown_self()))
        else:
            for folder, dirs, names in os.walk(r.path):
                d0 = folder.replace("\\", "/")
                # find without -L: never into a linked folder (a junction
                # on Windows included, which os.walk follows on 3.11).
                dirs[:] = sorted(x for x in dirs if not wrapperlib.is_link(d0 + "/" + x))
                rel = d0[len(r.path) + 1:] if d0 != r.path else "."
                files.extend((d0 + "/" + n, below(rel, n)) for n in names)
        keep: list[tuple[str, str]] = []
        for p, s in files:
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and (since is None or st.st_mtime >= since):
                keep.append((p, s))
        if several:
            out("root %d: %s" % (r.n, r.path))
        for ln in listing(keep):
            out(ln)


def main(argv: list[str]) -> int:
    return wrapperlib.main("local-folder", _main, argv)


def _main(argv: list[str]) -> int:  # noqa: C901, PLR0912, PLR0915  # docs/adr.md, 22
    pick = None
    if len(argv) == 4:
        m = _ROOT_OPT.fullmatch(argv[2])
        if not m:
            raise Refused(USAGE)
        pick = int(m.group(1))
        argv = argv[:2] + argv[3:]
    if len(argv) != 3:
        raise Refused(USAGE)
    key, op, arg = argv
    if op not in OPS:
        raise Refused("operation '%s' is not allowed; ops are: list info new copy" % op)
    inst = wrapperlib.instance(key, "local-folder")
    roots = inst.roots(pick)
    several = len(roots) > 1

    if op == "new":
        new(roots, arg, several)
        return 0

    hit = wrapperlib.absolute(inst, arg, pick)
    absolute = hit is not None
    n, root, path, shown = hit or wrapperlib.resolve(inst, arg, pick)
    header = "root %d: %s" % (n, root) if several and not absolute else None

    if op == "list":
        link = wrapperlib.linked_part(root, path)
        if link:
            raise Refused("'%s' is a link or junction; list folders below the root itself (use info on it)."
                          % link)
        if not os.path.isdir(path):
            raise Refused("'%s' is not a folder; use info." % shown)
        try:
            names = os.listdir(path)
        except OSError as e:
            raise Refused("cannot list '%s': %s" % (shown, e.strerror)) from None
        lines = listing([(path + "/" + n, below(shown, n)) for n in names])
    elif op == "info":
        # The link itself may be shown; nothing through it.
        link = wrapperlib.linked_part(root, os.path.dirname(path)) if path != root else ""
        if link:
            raise Refused("'%s' is a link or junction; info shows it, not what lies through it." % link)
        lines = listing([(path, shown)])
    else:
        link = wrapperlib.linked_part(root, path)
        if link:
            raise Refused("'%s' is a link or junction; copy only files below the root itself." % link)
        if not os.path.isfile(path):
            raise Refused("'%s' is not a plain file; list folders and copy files one by one." % shown)
        rel = os.path.basename(path) if path == root else path[len(root) + 1:]
        dest = wrapperlib.cache_path(inst, rel)
        try:
            shutil.copy2(path, dest)
        except OSError as e:
            raise Refused("copy failed: %s" % e.strerror) from None
        out("local-folder: copied to %s" % dest)
        return 0
    if header:
        out(header)
    for ln in lines:
        out(ln)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
