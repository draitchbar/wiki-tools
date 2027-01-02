"""wrapperlib.py: the shared checks for a source type's Python wrapper,
and how it starts a program and picks a gh account.

A wrapper is a type's script listed in its contract's `scripts:`, standard
(<plugin>/sources/<type>/<name>.py) or a wiki's own
(.claude/sources/types/<type>/<name>.py), run only as

  {wiki} run <type> <name>.py <key> ...

`wiki.py run` starts it as `<py> -I -S -X utf8 <wrapper> ...`, never
imports it, and sets WIKI_PLUGIN_SCRIPTS (ENV) to the plugin's scripts
folder, this module's, overwriting any inherited value; a bash wrapper
gets the variable too. -I leaves that folder off sys.path, so a wrapper
starts with this idiom, never inserting an empty string:

  d = os.environ.get("WIKI_PLUGIN_SCRIPTS")
  if not d:
      sys.exit("<type>: run it as {wiki} run <type> <name>.py ...")
  sys.path.insert(0, d)
  import wrapperlib

and imports nothing else of the plugin's: the modules behind this one
(contract, sourcelib) may change or split. A wrapper may also import
modules of its own type folder (never listed in `scripts:`), after
putting that folder on sys.path itself, as -I leaves it off. The public names below are an
interface wikis depend on: keep them, their arguments and their messages;
add, don't change. A standard type's read.py is the model wrapper.

  ENV                 "WIKI_PLUGIN_SCRIPTS"
  Refused(msg)        a refusal; main() prints "<label>: <msg>" on stderr,
                      exit 1
  main(label, body, argv) -> int
                      body(argv)'s exit code, or 1 on Refused; label
                      (the type) prefixes note()'s lines. The wrapper ends
                      with `sys.exit(wrapperlib.main("<type>", _main,
                      sys.argv[1:]))`
  out(line)           a line on stdout: UTF-8, any byte kept, LF only
  note(line)          "<label>: <line>" on stderr, stdout flushed first
  instance(key, type_) -> Instance
                      the wiki around the working directory, key's
                      instance file there, of type type_, validating;
                      else Refused: "not inside a git repo; run from a
                      wiki.", "invalid instance key '<k>'", "no instance
                      '<k>' (<file>).", "instance '<k>' is not a <type>
                      instance.", "instance file <file> doesn't validate;
                      run /wiki:init to check it."
  Instance            .root (the wiki's top folder), .wiki (its name),
                      .key, .file (the instance file); .field(name) -> str
                      and .values(name) -> list[str], the instance's
                      frontmatter; .frontmatter() -> list[str], its lines
                      as those two read them; .roots(pick=None) -> list[Root], its
                      `roots:` expanded (~/, \\ -> /) and native, numbered
                      from 1; with pick, only root <pick>, else Refused
                      ("--root=<n>: instance '<k>' has <m> root(s).");
                      a `~/` root with neither HOME nor USERPROFILE
                      set is Refused: "HOME is not set."
  Root                .n (1-based), .path (a root it can't convert, a Git
                      Bash path on Windows, stays as written and so never
                      exists), .is_file(), .shown_self() (`.` for a
                      folder, its name for a file root)
  segments(arg) -> list[str]
                      a relative path's segments below a root ([] is the
                      root, `.`): `\\` -> `/`, then leading `./` dropped,
                      then repeated and trailing `/` folded. Refused, on
                      every platform: an empty path; a path starting with
                      `/` or `~/` (so also `\\x`, `\\\\srv\\share`, `~\\x`); a
                      `.` or `..` segment left after that. On Windows
                      only, also a segment starting with `<letter>:`
                      (C:x, C:/x, a/C:/x: a drive or an NTFS stream);
                      elsewhere `a:b.txt` and `C:x` are plain names.
                      Join segments with `/`, never os.path.join
  has_dots(p) -> bool a segment of p is `.` or `..`
  resolve(inst, arg, root=None) -> (n, root, path, shown)
                      the one match of a relative path below the
                      instance's roots (root: a --root=<n> pick): the
                      literal path first; if no root holds it, each
                      segment an fnmatch pattern (`*`, `?`, `[...]`,
                      case-sensitive). n and root are the root's number
                      and path, shown the path below it (shown_self() for
                      the root itself). Refused when nothing or several
                      match, or `.` with several roots
  absolute(inst, arg, root=None) -> (n, root, path, shown) | None
                      None if arg isn't absolute (/x, ~/x, C:/x); else
                      the older rule: taken literally, under a root, and
                      existing, shown as the path itself; Refused
                      otherwise ("HOME is not set." for a `~/` path
                      with neither HOME nor USERPROFILE set)
  is_link(path) -> bool
                      a symbolic link, or a junction on Windows
  linked_part(root, path) -> str
                      the first part of path below root that is a link or
                      junction, as a path below root; "" if none. The
                      read-only promise: never list, read or copy through
                      one (resolve() and absolute() don't check it; the
                      wrapper does, per operation)
  native(p) -> str    a path as Python opens it: /c/x -> C:/x on Windows;
                      another Git Bash path is Refused
  cache_path(inst, rel) -> str
                      <home>/.cache/wiki-sources/<wiki>/<key>/<rel>
                      (`\\` -> `/` in rel), its folder made. Refused: rel
                      empty, starting with `/` or `~/`, with a `.` or `..`
                      segment, or on Windows with a segment starting
                      `<letter>:` (segments()'s messages, naming the
                      cache folder); "HOME is not set." (neither
                      HOME nor USERPROFILE); "cannot create <folder>"
  sort_key(s) -> bytes
                      C-locale order (LC_ALL=C sort)
  tool(name) -> str | None
                      a program on PATH as its absolute path: start it by
                      that, never by name. None if missing, or found only
                      in the current folder
  run(argv, env, data=b"", timeout=None) -> (exit, out, err)
                      argv with exactly env and data on stdin, no shell.
                      Refused: "<argv[0]> can't be run: <why>"; with a
                      timeout, in seconds, "<argv[0]> did not finish within
                      <n> s." once it is killed (a program it started
                      itself, as a batch file does, may run on; one that
                      ended but left such a child holding its output is
                      refused too). data then goes through a temporary
                      file: never a secret
  LOGIN               the pattern of a GitHub login, for fullmatch
  gh_env(**extra) -> dict[str, str]
                      the environment for gh: the caller's without GH_HOST,
                      GH_REPO, GH_TOKEN and GITHUB_TOKEN, extra set over it
  gh_token(gh, user) -> str
                      the token gh (a path from tool()) holds for user on
                      github.com, "" if none. Check user with LOGIN first. Pass the token
                      on in gh_env(GH_TOKEN=...) only; never print it or
                      put it in an argument
  pick_account(gh, users) -> (user, token) | None
                      the first of users (checked with LOGIN) with a
                      token; the active account is never switched
"""

from __future__ import annotations

import contextlib
import fnmatch
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable

from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib, validation
from wikiplugin.shared.sourcelib import home

ENV = "WIKI_PLUGIN_SCRIPTS"
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}", re.ASCII)

_MAGIC = re.compile(r"[*?[]")
_DRIVE_SEG = re.compile(r"[A-Za-z]:")
_MOUNT_POINT = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT: a junction

_label = "wrapper"


class Refused(Exception):  # noqa: N818  # named for what it means: the wrapper refuses
    """A refusal: its message goes to stderr, exit 1."""


def main(label: str, body: Callable[[list[str]], int], argv: list[str]) -> int:
    global _label  # noqa: PLW0603  # one wrapper a process: note()'s prefix
    _label = label
    try:
        return body(argv)
    except Refused as e:
        note(str(e))
        return 1


def _b(s: str) -> bytes:
    """A line as bytes: UTF-8, any byte kept, no CR on Windows."""
    return s.encode("utf-8", errors="surrogateescape") + b"\n"


def out(line: str) -> None:
    sys.stdout.buffer.write(_b(line))


def note(line: str) -> None:
    sys.stdout.flush()
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(_b(_label + ": " + line))
    sys.stderr.buffer.flush()


def native(p: str) -> str:
    try:
        return sourcelib.native(p)
    except sourcelib.GitBashPath as e:
        raise Refused(str(e)) from None


def sort_key(s: str) -> bytes:
    return contract.bytes_key(s)


def has_dots(p: str) -> bool:
    return contract.has_dots(p)


def _is_abs(p: str) -> bool:
    return contract.is_abs(p)


def _home() -> str:
    """The home folder (HOME, else USERPROFILE, slashes); Refused if unset."""
    try:
        return home()
    except sourcelib.Die as e:
        raise Refused(str(e)) from None


def _expand(p: str) -> str:
    """contract.expand, refusing a `~/` path when the home folder is unset."""
    if p.replace("\\", "/").startswith("~/"):
        _home()
    return contract.expand(p)


class Root:
    def __init__(self, n: int, given: str) -> None:
        self.n = n
        self.path = _expand(given)
        with contextlib.suppress(sourcelib.GitBashPath):  # never exists below; reported as missing
            self.path = sourcelib.native(self.path)

    def is_file(self) -> bool:
        return not os.path.isdir(self.path)

    def shown_self(self) -> str:
        return os.path.basename(self.path) if self.is_file() else "."


class Instance:
    def __init__(self, root: str, key: str, file: str) -> None:
        self.root = root
        self.wiki = root.rstrip("/").rsplit("/", 1)[-1]
        self.key = key
        self.file = file

    def field(self, name: str) -> str:
        return contract.field(self.file, name)

    def values(self, name: str) -> list[str]:
        return contract.values(self.file, name)

    def frontmatter(self) -> list[str]:
        return contract.fm(self.file)

    def roots(self, pick: int | None = None) -> list[Root]:
        roots = [Root(i + 1, v) for i, v in enumerate(self.values("roots"))]
        if pick is None:
            return roots
        if not 1 <= pick <= len(roots):
            raise Refused("--root=%d: instance '%s' has %d root%s." % (
                pick, self.key, len(roots), "" if len(roots) == 1 else "s"))
        return [roots[pick - 1]]


def instance(key: str, type_: str) -> Instance:
    root = sourcelib.toplevel(None)
    if not root:
        raise Refused("not inside a git repo; run from a wiki.")
    if not contract.NAME_RE.fullmatch(key):
        raise Refused("invalid instance key '%s'" % key)
    file = "%s/%s.md" % (contract.instance_dir(root), key)
    if not os.path.isfile(file):
        raise Refused("no instance '%s' (%s)." % (key, file))
    if contract.field(file, "type") != type_:
        raise Refused("instance '%s' is not a %s instance." % (key, type_))
    ok, _ = sourcelib.quietly(validation.validate_instance, root, key, None)
    if not ok:
        raise Refused("instance file %s doesn't validate; run /wiki:init to check it." % file)
    return Instance(root, key, file)


def segments(arg: str) -> list[str]:
    if not arg:
        raise Refused("the path is empty; '.' is the root.")
    p = arg.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:].lstrip("/")
    _relative_only(p, arg, "the root ('.' is the root)")
    p = re.sub("/+", "/", p).rstrip("/")
    if p in ("", "."):
        return []
    if has_dots(p):
        raise Refused("'.' and '..' are not allowed in paths.")
    return p.split("/")


def _relative_only(p: str, arg: str, where: str) -> None:
    """Refuse p (arg with `/` for `\\`, leading `./` dropped) when it
    starts with `/` or `~/`, or, on Windows, when a segment starts with
    `<letter>:` (a drive, or a stream: NTFS names have no `:`)."""
    if p.startswith(("/", "~/")):
        raise Refused("'%s' is not a relative path; give a path below %s." % (arg, where))
    if os.name == "nt" and any(_DRIVE_SEG.match(s) for s in p.split("/")):
        raise Refused("'%s' names a drive or a stream (a letter and ':'); give a path below %s." % (arg, where))


def _below(base: str, name: str) -> str:
    return name if base == "." else base + "/" + name


def _matches(r: Root, segs: list[str], glob: bool) -> list[tuple[str, str]]:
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
                    nxt.append((p + "/" + seg, _below(shown, seg)))
                continue
            try:
                names = os.listdir(p)
            except OSError:
                continue
            nxt.extend((p + "/" + n, _below(shown, n))
                       for n in sorted(names, key=sort_key) if fnmatch.fnmatchcase(n, seg))
        found = nxt
    return found


def resolve(inst: Instance, arg: str, root: int | None = None) -> tuple[int, str, str, str]:
    roots = inst.roots(root)
    several = len(roots) > 1
    segs = segments(arg)
    if not segs and several:
        raise Refused("'%s' is the root of each of %d roots; add --root=<n>." % (arg, len(roots)))
    hits: list[tuple[Root, str, str]] = []
    for glob in (False, True):
        hits = [(r, p, s) for r in roots for p, s in _matches(r, segs, glob)]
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
    r, p, s = hits[0]
    return r.n, r.path, p, s


def absolute(inst: Instance, arg: str, root: int | None = None) -> tuple[int, str, str, str] | None:
    if not _is_abs(arg):
        return None
    roots = inst.roots(root)
    if has_dots(arg):
        raise Refused("'.' and '..' are not allowed in paths.")
    path = native(_expand(arg))
    for r in roots:
        if path == r.path or path.startswith(r.path + "/"):
            break
    else:
        raise Refused("'%s' is outside the roots of instance '%s'." % (arg, inst.key))
    if not os.path.lexists(path):
        raise Refused("'%s' does not exist." % path)
    return r.n, r.path, path, path


def is_link(path: str) -> bool:
    """Other reparse points, such as a OneDrive folder's, are folders."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == _MOUNT_POINT


def linked_part(root: str, path: str) -> str:
    if path == root:
        return ""
    parts = path[len(root) + 1:].split("/")
    for i in range(len(parts)):
        if is_link(root + "/" + "/".join(parts[:i + 1])):
            return "/".join(parts[:i + 1])
    return ""


def cache_path(inst: Instance, rel: str) -> str:
    p = rel.replace("\\", "/")
    if not p:
        raise Refused("the path below the cache folder is empty.")
    _relative_only(p, rel, "the cache folder")
    if has_dots(p):
        raise Refused("'.' and '..' are not allowed in paths.")
    native(_home())  # a Git Bash mount path is refused, named as the home folder
    dest = "%s/%s" % (native(sourcelib.cache_dir(inst.root, inst.key)), p)
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
    except OSError:
        raise Refused("cannot create %s" % os.path.dirname(dest)) from None
    return dest


def _same(p: str) -> str:
    return os.path.normcase(os.path.realpath(p))


def tool(name: str) -> str | None:
    """name on PATH, as its absolute path (B1: run by path, never by name,
    which on Windows searches system folders first); None if missing or
    found only in the current folder (which Windows searches before PATH)."""
    exe = shutil.which(name)
    if not exe:
        return None
    where = _same(os.path.dirname(os.path.abspath(exe)))
    if where == _same(os.getcwd()) and not any(
            p and _same(p) == where for p in os.environ.get("PATH", "").split(os.pathsep)):
        return None
    return os.path.abspath(exe)


def run(argv: list[str], env: dict[str, str], data: bytes = b"",
        timeout: float | None = None) -> tuple[int, bytes, bytes]:
    """argv with env (never os.environ's changes), stdin data: (exit, out, err)."""
    try:
        if timeout is not None:
            return _run_within(argv, env, data, timeout)
        r = subprocess.run(argv, env=env, input=data, capture_output=True, check=False)
    except OSError as e:
        raise Refused("%s can't be run: %s" % (argv[0], e.strerror)) from None
    return r.returncode, r.stdout, r.stderr


def _run_within(argv: list[str], env: dict[str, str], data: bytes, timeout: float) -> tuple[int, bytes, bytes]:
    """run() with a limit that holds. subprocess.run's doesn't on Windows: a
    program that never reads its stdin blocks the write (so stdin is a file
    here), and after the kill it waits for the pipes, which a batch file's
    own child keeps open."""
    with tempfile.TemporaryFile() as sent:
        sent.write(data)
        sent.seek(0)
        p = subprocess.Popen(argv, env=env, stdin=sent, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            o, e = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise Refused("%s did not finish within %g s." % (argv[0], timeout)) from None
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    return p.returncode, o, e


_GH_DROP = ("GH_HOST", "GH_REPO", "GITHUB_TOKEN", "GH_TOKEN")


def gh_env(**extra: str) -> dict[str, str]:
    """The environment for gh: none of the caller's host, repository or
    token variables (as the old bash wrapper unset them), extra set over it."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in _GH_DROP}
    env.update(extra)
    return env


def gh_token(gh: str, user: str) -> str:
    """gh's token for user (local, never gh auth status), "" if none. With
    only another host signed in, gh's default would be that host."""
    rc, o, _ = run([gh, "auth", "token", "--hostname", "github.com", "-u", user], gh_env(GH_PROMPT_DISABLED="1"))
    return o.decode("utf-8", "surrogateescape").strip() if rc == 0 else ""


def pick_account(gh: str, users: list[str]) -> tuple[str, str] | None:
    """The first of the instance's gh_user alternatives with a token, and the token."""
    for u in users:
        tok = gh_token(gh, u)
        if tok:
            return u, tok
    return None
