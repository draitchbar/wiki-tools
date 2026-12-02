"""read.py: read-only access to a local folder outside the wiki.

  {wiki} run local-folder read.py <key> new  [--root=<n>] '<YYYY-MM-DD|never>'
  {wiki} run local-folder read.py <key> list [--root=<n>] '<folder>'
  {wiki} run local-folder read.py <key> info [--root=<n>] '<path>'
  {wiki} run local-folder read.py <key> copy [--root=<n>] '<file>'

Run by `wiki.py run` as `<py> -I -S -X utf8 read.py ...`, never imported
by the plugin; it imports contract and sourcelib from <plugin>/scripts.
Run it from inside a wiki (any directory of its git repo).

Rules (as read.sh, which stays the old form's wrapper until phase 2):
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
  read.sh takes it: matched literally, under a root, and printed absolute.
- Listing lines are `<f|d> <YYYY-MM-DD HH:MM> <bytes> <path>`, sorted by
  path; for a relative path or `new`, the path is below the root, and with
  several roots a line `root <n>: <root>` comes before each root's lines.
- `new` lists the files modified on or after the date (all with never).
- Nothing under a root is ever changed. `copy` puts a copy, modification
  time kept, in ~/.cache/wiki-sources/<wiki>/<key>/<path below root>, where
  the ingest skill reads it, and prints `local-folder: copied to <path>`.

Errors: `local-folder: <message>` on stderr, exit 1.
"""

from __future__ import annotations

import os
import sys

# -I leaves this folder and the plugin's scripts off sys.path.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "scripts"))

import datetime  # noqa: E402
import fnmatch  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402
import time  # noqa: E402

import contract  # noqa: E402
import sourcelib  # noqa: E402

OPS = ("list", "info", "new", "copy")
USAGE = "usage: read.py <key> <list|info|new|copy> [--root=<n>] '<path or date>'"
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_ROOT_OPT = re.compile(r"--root=([0-9]+)", re.ASCII)
_MAGIC = re.compile(r"[*?[]")
_MOUNT_POINT = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT: a junction


class Refused(Exception):
    """A refusal: its message goes to stderr, exit 1."""


def _b(s: str) -> bytes:
    """A line as bytes: UTF-8, any byte kept, no CR on Windows."""
    return s.encode("utf-8", errors="surrogateescape") + b"\n"


def out(s: str) -> None:
    sys.stdout.buffer.write(_b(s))


def note(s: str) -> None:
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(_b("local-folder: " + s))
    sys.stderr.buffer.flush()


def native(p: str) -> str:
    """A path as Python opens it: /c/x -> C:/x on Windows (another Git
    Bash path is refused)."""
    try:
        return sourcelib.native(p)
    except sourcelib.GitBashPath as e:
        raise Refused(str(e)) from None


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
    return (contract._bytes_key(shown),
            "%s %s %d %s" % (_type_char(st.st_mode), when, st.st_size, shown))


def listing(entries: list[tuple[str, str]]) -> list[str]:
    """Listing lines for (path, shown) pairs, sorted by the shown path's
    bytes (LC_ALL=C sort -k5)."""
    got = [x for x in (line(p, s) for p, s in entries) if x is not None]
    return [ln for _, ln in sorted(got)]


def is_link(path: str) -> bool:
    """A symbolic link, or a junction (a mount point) on Windows. Other
    reparse points, such as a OneDrive folder's, are folders."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == _MOUNT_POINT


def linked_part(r: Root, path: str) -> str:
    """The first part of path below root r (or path itself) that is a link
    or a junction, as a path below the root; "" if none."""
    if path == r.path:
        return ""
    parts = path[len(r.path) + 1:].split("/")
    for i in range(len(parts)):
        if is_link(r.path + "/" + "/".join(parts[:i + 1])):
            return "/".join(parts[:i + 1])
    return ""


def below(base: str, name: str) -> str:
    return name if base == "." else base + "/" + name


class Root:
    def __init__(self, n: int, given: str) -> None:
        self.n = n
        self.path = contract.expand(given)
        try:
            self.path = sourcelib.native(self.path)
        except sourcelib.GitBashPath:
            pass  # never exists below; reported as missing

    def is_file(self) -> bool:
        return not os.path.isdir(self.path)

    def shown_self(self) -> str:
        """The root's own path below itself: `.` for a folder, its name for
        a file."""
        return os.path.basename(self.path) if self.is_file() else "."


def relative(arg: str) -> list[str]:
    """The segments of a relative path ([] for the root itself)."""
    if not arg:
        raise Refused("the path is empty; '.' is the root.")
    p = arg.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:].lstrip("/")
    p = re.sub("/+", "/", p).rstrip("/")
    if p in ("", "."):
        return []
    if contract.has_dots(p):
        raise Refused("'.' and '..' are not allowed in paths.")
    return p.split("/")


def matches(r: Root, segs: list[str], glob: bool) -> list[tuple[str, str]]:
    """(path, path below the root) for each match of segs under root r:
    literal, or with each segment an fnmatch pattern."""
    if not os.path.lexists(r.path):
        return []
    if not segs:
        return [(r.path, r.shown_self())]
    if r.is_file():
        name = os.path.basename(r.path)
        ok = len(segs) == 1 and (fnmatch.fnmatchcase(name, segs[0]) if glob else name == segs[0])
        return [(r.path, name)] if ok else []
    if not glob:
        p = r.path + "/" + "/".join(segs)
        return [(p, "/".join(segs))] if os.path.lexists(p) else []
    found = [(r.path, ".")]
    for seg in segs:
        nxt: list[tuple[str, str]] = []
        for p, shown in found:
            if not _MAGIC.search(seg):
                if os.path.lexists(p + "/" + seg):
                    nxt.append((p + "/" + seg, below(shown, seg)))
                continue
            try:
                names = os.listdir(p)
            except OSError:
                continue
            nxt.extend((p + "/" + n, below(shown, n))
                       for n in sorted(names, key=contract._bytes_key) if fnmatch.fnmatchcase(n, seg))
        found = nxt
    return found


def resolve(roots: list[Root], arg: str, several: bool) -> tuple[Root, str, str]:
    """(root, path, path below the root) of the one match of a relative
    path, else Refused."""
    segs = relative(arg)
    if not segs and several:
        raise Refused("'%s' is the root of each of %d roots; add --root=<n>." % (arg, len(roots)))
    hits: list[tuple[Root, str, str]] = []
    for glob in (False, True):
        hits = [(r, p, s) for r in roots for p, s in matches(r, segs, glob)]
        if hits:
            break
    if not hits:
        raise Refused("nothing matches '%s' below the root%s." % (arg, "s" if several else ""))
    if len(hits) > 1:
        shown = ["root %d: %s" % (r.n, s) if several else s for r, _, s in hits[:5]]
        more = " and %d more" % (len(hits) - 5) if len(hits) > 5 else ""
        hint = "; add --root=<n>" if len({r.n for r, _, _ in hits}) > 1 else ""
        raise Refused("'%s' matches %d paths (%s%s); name exactly one%s." % (
            arg, len(hits), ", ".join(shown), more, hint))
    return hits[0]


def resolve_absolute(roots: list[Root], arg: str, key: str) -> tuple[Root, str, str]:
    """read.sh's rule for an absolute path: under a root, literal."""
    if contract.has_dots(arg):
        raise Refused("'.' and '..' are not allowed in paths.")
    path = native(contract.expand(arg))
    for r in roots:
        if path == r.path or path.startswith(r.path + "/"):
            break
    else:
        raise Refused("'%s' is outside the roots of instance '%s'." % (arg, key))
    if not os.path.lexists(path):
        raise Refused("'%s' does not exist." % path)
    return r, path, path


def new(roots: list[Root], arg: str, several: bool) -> None:
    if arg == "never":
        since: float | None = None
    else:
        try:
            if not _DATE.fullmatch(arg):
                raise ValueError(arg)
            d = datetime.date.fromisoformat(arg)
        except ValueError:
            raise Refused("date must be YYYY-MM-DD or never") from None
        try:
            since = time.mktime(d.timetuple())
        except (OverflowError, OSError, ValueError):
            # Outside the platform's time range (Windows: before 1970 or
            # far ahead): too early is no lower bound, too late lists nothing.
            since = float("-inf") if d.year < 2000 else float("inf")
    for r in roots:
        if not os.path.lexists(r.path):
            note("root %s does not exist" % r.path)
            continue
        files: list[tuple[str, str]] = []
        if r.is_file():
            files.append((r.path, r.shown_self()))
        else:
            for d0, dirs, names in os.walk(r.path):
                d0 = d0.replace("\\", "/")
                # find without -L: never into a linked folder (a junction
                # on Windows included, which os.walk follows on 3.11).
                dirs[:] = sorted(x for x in dirs if not is_link(d0 + "/" + x))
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
    try:
        return _main(argv)
    except Refused as e:
        note(str(e))
        return 1


def _main(argv: list[str]) -> int:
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
    root = sourcelib.toplevel(None)
    if not root:
        raise Refused("not inside a git repo; run from a wiki.")
    wiki = root.rstrip("/").rsplit("/", 1)[-1]
    if not contract.NAME_RE.fullmatch(key):
        raise Refused("invalid instance key '%s'" % key)
    inst = "%s/%s.md" % (contract.instance_dir(root), key)
    if not os.path.isfile(inst):
        raise Refused("no instance '%s' (%s)." % (key, inst))
    if contract.field(inst, "type") != "local-folder":
        raise Refused("instance '%s' is not a local-folder instance." % key)
    ok, _ = sourcelib.quietly(sourcelib.validate_instance, root, key, None)
    if not ok:
        raise Refused("instance file %s doesn't validate; run /wiki:init to check it." % inst)
    roots = [Root(i + 1, v) for i, v in enumerate(contract.values(inst, "roots"))]
    if pick is not None:
        if not 1 <= pick <= len(roots):
            raise Refused("--root=%d: instance '%s' has %d root%s." % (
                pick, key, len(roots), "" if len(roots) == 1 else "s"))
        roots = [roots[pick - 1]]
    several = len(roots) > 1

    if op == "new":
        new(roots, arg, several)
        return 0

    absolute = contract.is_abs(arg)
    if absolute:
        r, path, shown = resolve_absolute(roots, arg, key)
    else:
        r, path, shown = resolve(roots, arg, several)
    header = "root %d: %s" % (r.n, r.path) if several and not absolute else None

    if op == "list":
        link = linked_part(r, path)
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
        link = linked_part(r, os.path.dirname(path)) if path != r.path else ""
        if link:
            raise Refused("'%s' is a link or junction; info shows it, not what lies through it." % link)
        lines = listing([(path, shown)])
    else:
        link = linked_part(r, path)
        if link:
            raise Refused("'%s' is a link or junction; copy only files below the root itself." % link)
        if not os.path.isfile(path):
            raise Refused("'%s' is not a plain file; list folders and copy files one by one." % shown)
        rel = os.path.basename(path) if path == r.path else path[len(r.path) + 1:]
        home = native(contract._home())
        dest = "%s/.cache/wiki-sources/%s/%s/%s" % (home, wiki, key, rel)
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
        except OSError:
            raise Refused("cannot create %s" % os.path.dirname(dest)) from None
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
