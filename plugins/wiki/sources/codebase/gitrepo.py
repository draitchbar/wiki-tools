"""gitrepo.py: a codebase instance's clone, for its wrappers (git.py,
gh.py) and gitcite.py: the `roots:` and `gh_user` alternatives, git and gh
run by path with an explicit environment, the argument checks, and the
fetch marker. A sibling module of the type's folder (docs/adr.md, 4): never
run, never in the contract's `scripts:`; it imports only wrapperlib, which
the wrapper has put on sys.path.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import NamedTuple

import wrapperlib
from wrapperlib import Instance, Refused, out

LINE_CAP = 300
WHOLE_CAP = 20000  # characters of text a show with C<n> prints: under a client's output limit
FETCH_MAX_AGE = 7200  # seconds; a fetch-running marker older than this is stale
HEAD_TIMEOUT = 90    # seconds Repo.head lets git run: under a client's 2-minute tool limit (#315)

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}", re.ASCII)
_HEX = re.compile(r"[0-9a-fA-F]{7,40}", re.ASCII)
_RANGE = re.compile(r"L?([0-9]{1,7})(-L?([0-9]{1,7}))?", re.ASCII)
_DRIVE = re.compile(r"[A-Za-z]:", re.ASCII)
_GITHUB = re.compile(r"(https://|ssh://git@|git@)github\.com[:/]([^/]+)/([^/]+)")
NO_COMMIT = "'%s' is not a commit in this clone (fetch first?)."
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}", re.ASCII)
# What the old bash wrapper unset: nothing from the environment that runs programs or pages.
_UNSET = ("GIT_EXTERNAL_DIFF", "GIT_PAGER", "PAGER", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
          "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


def text(b: bytes) -> str:
    return b.decode("utf-8", "surrogateescape")


def lines(b: bytes) -> list[str]:
    """Output lines as awk reads them: a last line without a newline too."""
    return text(b).split("\n")[:-1] if b.endswith(b"\n") else text(b).split("\n") if b else []


def err(b: bytes) -> None:
    """A child's stderr, after our stdout."""
    if b:
        sys.stdout.flush()
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(b)
        sys.stderr.buffer.flush()


def run(argv: list[str], env: dict[str, str], data: bytes = b"") -> tuple[int, bytes, bytes]:
    """argv with env (never os.environ's changes), stdin data: (exit, out, err)."""
    try:
        r = subprocess.run(argv, env=env, input=data, capture_output=True, check=False)
    except OSError as e:
        raise Refused("%s can't be run: %s" % (argv[0], e.strerror)) from None
    return r.returncode, r.stdout, r.stderr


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


def git_tool() -> str:
    """git on PATH; on Windows only a .exe (a git.cmd or .bat would hand
    the arguments, regexes included, to cmd.exe)."""
    git = tool("git")
    if not git:
        raise Refused("git not found on PATH.")
    if os.name == "nt" and not git.lower().endswith(".exe"):
        raise Refused("git on PATH is %s, not a program (.exe); put Git for Windows' git.exe first on PATH."
                      % git)
    return git


def git_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in _UNSET}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env.update(extra or {})
    return env


def github_repo(url: str) -> str:
    """owner/repo of a GitHub remote URL, else ""."""
    m = _GITHUB.fullmatch(url)
    if not m:
        return ""
    return (m.group(2) + "/" + m.group(3)).removesuffix(".git")


_GH_DROP = ("GH_HOST", "GH_REPO", "GITHUB_TOKEN", "GH_TOKEN")


def gh_env(**extra: str) -> dict[str, str]:
    """The environment for gh: none of the caller's host, repository or
    token variables (as the old bash wrapper unset them), extra set over it."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in _GH_DROP}
    env.update(extra)
    return env


def gh_token(gh: str, user: str) -> str:
    """`gh auth token -u <user>` (local, never gh auth status), "" if none."""
    rc, o, _ = run([gh, "auth", "token", "-u", user], gh_env(GH_PROMPT_DISABLED="1"))
    return text(o).strip() if rc == 0 else ""


def pick_account(gh: str, users: list[str]) -> tuple[str, str] | None:
    """The first of the instance's gh_user alternatives with a token, and the token."""
    for u in users:
        tok = gh_token(gh, u)
        if tok:
            return u, tok
    return None


def account_note(users: list[str]) -> str:
    """status's line on the gh account the wrappers would use here, for an
    instance with gh_user: the name only, never the token. A word that
    is no login is said first: gh.py refuses every call until it is gone
    (fetch only leaves it out)."""
    bad = [u for u in users if not LOGIN.fullmatch(u)]
    if bad:
        return ("gh account: none (gh_user '%s' is not a GitHub login: PR and issue operations are off until the "
                "instance file is corrected)" % bad[0])
    gh = tool("gh")
    if not gh:
        return "gh account: none (gh not found on PATH)"
    picked = pick_account(gh, users)
    if picked:
        return ("gh account: %s (the first of gh_user with a token here; for PR and issue operations, and for "
                "fetch with an https GitHub remote)" % picked[0])
    return ("gh account: none (gh has no token for %s; PR and issue operations are off and fetch uses the user's "
            "git credentials; the user runs gh auth login)" % ", ".join(users))


def said(errs: bytes) -> str:
    """What git said went wrong: the first fatal: or error: line of its
    stderr, else its first line, "" if it said nothing."""
    got = lines(errs.replace(b"\r", b""))
    return next((ln for ln in got if ln.startswith(("fatal:", "error:"))), got[0] if got else "")


def _not_here(p: str) -> bool:
    """A root written for another platform: a /home/... (Git Bash or Linux)
    path on Windows, which native() couldn't convert; a C:/... on Linux."""
    return p.startswith("/") if os.name == "nt" else bool(_DRIVE.match(p))


class Picked(NamedTuple):
    root: str
    top: str
    prefix: str
    skipped: list[str]  # '<root> (<why>)' for each item before it that isn't usable
    full: str | None    # the asked SHA's full commit SHA when this root has it, so the caller needn't ask again


def pick_root(inst: Instance, git: str, env: dict[str, str], sha: str | None = None) -> Picked:
    """The first usable `roots:` item: a folder here, inside a git work
    tree; with sha, the first usable one that has it, else the first usable
    one. None usable: Refused."""
    full = None
    skipped: list[tuple[str, str]] = []
    usable: list[tuple[str, str, str, int]] = []
    for i, given in enumerate(inst.values("roots")):
        p = wrapperlib.Root(i + 1, given).path
        rc, o = 1, b""
        if _not_here(p):
            why = "is not a path on this machine"
        elif not os.path.isdir(p):
            why = "is not a folder on this machine"
        else:
            rc, o, _ = run([git, "-C", p, "rev-parse", "--show-toplevel", "--show-prefix"], env)
            why = "is not inside a git work tree"
        if rc != 0:
            skipped.append((p, why))
            continue
        top, _, prefix = text(o).rstrip("\n").partition("\n")
        usable.append((p, top, prefix, len(skipped)))
        if sha is None:
            break
        rc, o, _ = run([git, "-C", top, "rev-parse", "--verify", "--quiet", sha + "^{commit}"], env)
        if rc == 0:
            full = text(o).rstrip("\n")
            break
    else:
        if not usable and len(skipped) == 1:
            raise Refused("root '%s' of '%s' %s." % (skipped[0][0], inst.key, skipped[0][1]))
        if not usable:
            raise Refused("no root of '%s' is usable on this machine: %s." % (
                inst.key, "; ".join("'%s' %s" % s for s in skipped)))
        usable.append(usable[0])  # the SHA is in none: the first usable one
    p, top, prefix, before = usable[-1]
    return Picked(p, top, prefix, ["%s (%s)" % s for s in skipped[:before]], full)


class Repo:
    """The instance's clone: its root, the repository's top folder, the
    root's folder in it, the ref, and git run there."""

    def __init__(self, inst: Instance, sha: str | None = None) -> None:
        self.inst, self.key = inst, inst.key
        git = git_tool()
        self.exe, self.env = git, git_env()
        self.root, self.top, prefix, self.skipped, full = pick_root(inst, git, self.env, sha)
        self._found = {sha: full} if sha and full else {}  # sha as given: its full SHA, when self.top has it
        self.pre = prefix.removesuffix("/")  # "" or "sub/dir"
        self.here = self.pre or "."          # the root as a path
        self.cshow = "~/.cache/wiki-sources/%s/%s" % (inst.wiki, inst.key)  # no user name
        self.iref = inst.field("ref") or self._default_ref()
        self.op = ""  # set by git.py for an operation that takes <rev> first: no_rev's hint

    def g(self, *args: str, data: bytes = b"", env: dict[str, str] | None = None) -> tuple[int, bytes, bytes]:
        return run([self.exe, "-C", self.top, "--no-pager", "-c", "core.quotepath=off", *args],
                   env or self.env, data)

    def head(self, n: int, *args: str, ok: tuple[int, ...] = (0,)) -> tuple[list[str], bool]:
        """The first n lines of git's stdout, and whether there were more:
        git is stopped once it prints line n + 1. When git ends by itself
        with an exit code not in ok (git grep: 1 is no match, above it an
        error such as a regex it can't compile), Refused with its first
        fatal: or error: line, else its first line. A git still running
        after HEAD_TIMEOUT seconds is killed and Refused: a call that
        outlives the client's tool limit would go on in the background."""
        argv = [self.exe, "-C", self.top, "--no-pager", "-c", "core.quotepath=off", *args]
        got: list[str] = []
        with tempfile.TemporaryFile() as errs:  # a file: a full pipe would block git
            try:
                p = subprocess.Popen(argv, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=errs)
            except OSError as e:
                raise Refused("%s can't be run: %s" % (argv[0], e.strerror)) from None
            late: list[bool] = []

            def stop() -> None:  # on the timer's thread, while the loop below blocks on git's output
                if p.poll() is None:
                    late.append(True)
                    p.kill()
            timer = threading.Timer(HEAD_TIMEOUT, stop)
            with p:  # its exit waits for git: killed or not, git is gone when head returns
                timer.start()
                try:
                    for raw in p.stdout or ():
                        if len(got) == n:
                            p.kill()
                            return got, True
                        got.append(text(raw[:-1] if raw.endswith(b"\n") else raw))
                finally:
                    timer.cancel()
            if late:
                raise Refused("git %s stopped after %s s; narrow the pathspec or the regex." % (args[0], HEAD_TIMEOUT))
            if p.returncode not in ok:
                errs.seek(0)
                raise Refused("git %s failed: %s" % (args[0], said(errs.read()) or "exit code %d" % p.returncode))
        return got, False

    def out1(self, *args: str) -> str | None:
        """git's stdout as $(...) gives it (trailing newlines dropped), None on failure."""
        rc, o, _ = self.g(*args)
        return text(o).rstrip("\n") if rc == 0 else None

    def _default_ref(self) -> str:
        """The remote's default branch."""
        r = self.out1("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        if r:
            return r
        for r in ("origin/main", "origin/master"):
            if self.out1("rev-parse", "--verify", "--quiet", r + "^{commit}") is not None:
                return r
        raise Refused("can't tell the default branch; set 'ref' in %s (e.g. origin/main)." % self.inst.file)

    def remote(self) -> str:
        """The ref's remote if the clone has it, else origin."""
        r = self.iref.split("/", 1)[0]
        return r if r in (self.out1("remote") or "").split("\n") else "origin"

    def cache(self) -> str:
        """The instance's cache folder, made if missing (fetch)."""
        return os.path.dirname(wrapperlib.cache_path(self.inst, "x"))

    def cached(self, rel: str) -> str:
        """<cache folder>/rel, the folder never made (status, drift-all and
        pattern files only look); "" (never a file) without a home folder."""
        h = (os.environ.get("HOME") or os.environ.get("USERPROFILE") or "").replace("\\", "/").rstrip("/")
        try:
            return "%s/.cache/wiki-sources/%s/%s/%s" % (wrapperlib.native(h), self.inst.wiki, self.key, rel) if h else ""
        except Refused:
            return ""

    def rev_name(self, arg: str) -> str:
        """A checked revision as git takes it: `ref` is the instance's ref,
        anything else a SHA or a plain ref name."""
        r = self.iref if arg == "ref" else arg
        if not _REF.fullmatch(r):
            raise Refused(self.no_rev(arg, "'%s' is not a SHA or a plain ref name." % arg))
        if "/../" in "/%s/" % r or "/./" in "/%s/" % r or ".." in r:
            raise Refused(self.no_rev(arg, "'%s' is not a plain ref name." % arg))
        return r

    def rev(self, arg: str) -> str:
        """The full commit SHA of a checked revision."""
        name = self.rev_name(arg)
        sha = self._found.get(name) or self.out1("rev-parse", "--verify", "--quiet", name + "^{commit}")
        if not sha:
            raise Refused(self.no_rev(arg, NO_COMMIT % arg))
        return sha

    def no_rev(self, arg: str, why: str) -> str:
        """The refusal of arg as <rev>. An arg that is no hex string, in an
        operation that takes <rev> first, is most likely a pattern or a path
        with the revision left out (#319): why without "(fetch first?)", and
        where the revision goes."""
        if not self.op or arg == "ref" or _HEX.fullmatch(arg):
            return why
        return "%s %s takes <rev> first (the run's pinned SHA), then its arguments; '%s' looks like a path or a " \
               "pattern." % (why.replace(" (fetch first?).", "."), self.op, arg)

    def path_ok(self, p: str, glob: bool = False) -> str:
        """A path relative to the repository's top folder, inside the root."""
        if not p or p[0] in "-:/~" or "\\" in p:
            raise Refused("'%s' must be a path relative to the repository's top folder (no leading -, :, "
                          "/ or ~, no backslashes)." % p)
        if _DRIVE.match(p):
            raise Refused("'%s' must be relative to the repository's top folder." % p)
        if wrapperlib.has_dots(p):
            raise Refused("'.' and '..' are not allowed in paths.")
        p = p.removesuffix("/")
        if not glob and re.search(r"[*?[]", p):
            raise Refused("'%s': wildcards are only allowed in a grep pathspec." % p)
        if self.pre and p != self.pre and not p.startswith(self.pre + "/"):
            raise Refused("'%s' is outside the root of '%s' (%s/)." % (p, self.key, self.pre))
        return p

    def is_blob(self, sha: str, p: str) -> bool:
        return self.out1("cat-file", "-t", "%s:%s" % (sha, p)) == "blob"

    def date(self, sha: str) -> str:
        _rc, o, e = self.g("log", "-1", "--format=%cs", sha)
        err(e)
        return text(o).rstrip("\n")

    def fetch_state(self) -> tuple[int, str, str]:
        """(state, pid, when) of a fetch by this wrapper, from its marker
        <cache>/fetch-running ("<pid> <epoch> <YYYY-MM-DD HH:MM>", removed
        when the fetch ends): 0 one runs (its process is alive and the
        marker is younger than FETCH_MAX_AGE, which guards against a
        reused PID), 1 no marker, 2 stale (killed before removing it)."""
        f = self.cached("fetch-running")
        if not os.path.isfile(f):
            return 1, "", ""
        parts = firstline(f).split(None, 2)
        pid, epoch, when = [*parts, "", "", ""][:3]
        if not (pid + epoch).isascii() or not (pid + epoch).isdigit():
            return 2, pid, when.strip()
        if int(time.time()) - int(epoch) < FETCH_MAX_AGE and alive(int(pid)):
            return 0, pid, when.strip()
        return 2, pid, when.strip()

    def git_path(self, name: str) -> str:
        p = self.out1("rev-parse", "--git-path", name) or name
        return p if p.startswith("/") or _DRIVE.match(p) else self.top + "/" + p

    def fetch_note(self) -> None:
        """When the remote refs were last fetched (status, drift-all).
        FETCH_HEAD only says when something fetched: the user's own git
        fetch touches it too, so it never stands for a fetch by this wrapper;
        it is reported as a fetch from outside only when it is newer than
        this wrapper's last fetch and its last failed one."""
        fh, stamp, failed = self.git_path("FETCH_HEAD"), self.cached("last-fetch"), self.cached("fetch-failed")
        st, pid, when = self.fetch_state()
        if os.path.isfile(stamp):
            out("last fetch: completed " + firstline(stamp))
        elif os.path.isfile(fh):
            out("last fetch: none by git.py")
        else:
            out("last fetch: never")
        # A fetch by git.py that failed touched FETCH_HEAD too: not "outside".
        if st == 1 and os.path.isfile(fh) and newer(fh, stamp) and newer(fh, failed):
            out("remote refs: fetched %s outside git.py (e.g. by the user); the ref above is as of then"
                % time.strftime("%Y-%m-%d %H:%M", time.localtime(os.stat(fh).st_mtime)))
        if st == 0:
            out("fetch: running since %s (pid %s); wait for it, then run status again" % (when, pid))
        elif st == 2:
            out("fetch: one started %s did not complete (its process is gone, or it is over %d hours old); "
                "safe to fetch again" % (when or "?", FETCH_MAX_AGE // 3600))
        if os.path.isfile(failed) and newer(failed, stamp):
            out("fetch: the last attempt failed: " + firstline(failed))


def firstline(f: str) -> str:
    with open(f, "rb") as fh:  # a marker written on Windows ends in CR LF
        return text(fh.readline().rstrip(b"\r\n"))


def newer(a: str, b: str) -> bool:
    """a exists and b is missing or older (test's -nt)."""
    return not os.path.isfile(b) or os.stat(a).st_mtime_ns > os.stat(b).st_mtime_ns


def alive(pid: int) -> bool:
    """kill -0, without os.kill's signal 0, which on Windows terminates.
    A PID outside 1..2^31-1, or any error, is not alive (a stale marker)."""
    if not 1 <= pid <= 2**31 - 1:
        return False
    try:
        if sys.platform == "win32":
            import ctypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            # 0x1000: PROCESS_QUERY_LIMITED_INFORMATION
            h = k.OpenProcess(0x1000, False, pid)  # noqa: FBT003  # a C function: no keywords
            if not h:
                return ctypes.get_last_error() == 5  # access denied: it exists
            code = ctypes.c_ulong()
            ok = k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError, ValueError):
        return False
    return True


def rng(s: str) -> tuple[int, int]:
    """Lx-Ly: (x, y)."""
    m = _RANGE.fullmatch(s)
    if not m:
        raise Refused("'%s' is not a line range Lx-Ly." % s)
    x = int(m.group(1))
    y = int(m.group(3) or m.group(1))
    if x < 1 or y < x:
        raise Refused("'%s': the range must start at 1 or later and not end before it starts." % s)
    return x, y


def cut(t: str) -> str:
    return t[:LINE_CAP] + " …" if len(t) > LINE_CAP else t


def whole(body: list[str], x: int, y: int, c: int, room: int = WHOLE_CAP) -> tuple[list[tuple[int, str]], str]:
    """Lines x to y of body uncut, line x from its character c on, at most
    room characters of text: (number, text) per line, and the range that
    prints the rest (`Lx-Ly C<n>`), "" when nothing is left."""
    rows: list[tuple[int, str]] = []
    for n in range(x, y + 1):
        t = body[n - 1][c - 1:]
        if len(t) > room:
            if room:
                rows.append((n, t[:room] + " …"))
            return rows, "L%d-L%d C%d" % (n, y, c + room)
        rows.append((n, t))
        room, c = room - len(t), 1
    return rows, ""
