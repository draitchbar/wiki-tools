"""wc_git.py: how the wiki-context server runs git, and its reads of the wiki.

A Clone (wc_pages.Source) reads the team wiki's clone through git at one
commit, never its work tree: a ref's commit, the served pages of a commit
(one ls-tree, one cat-file --batch, the last SNAPSHOTS_KEPT kept), a page's
last change, ancestry and whether a commit is pushed. git runs by its
absolute path, with an argument list, a cleaned environment and a timeout;
only the subcommands below. A Clone's errors never name the folder (they
reach tool results); open_clone's do (they reach only check's stderr).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from collections import OrderedDict
from typing import NamedTuple

from wc_pages import (
    E_BAD_REF,
    E_NOT_IN_CLONE,
    HEX,
    NOT_IN_CLONE,
    Change,
    Commit,
    Config,
    Snapshot,
    ToolError,
    parse_page,
    served,
)

WINDOWS = sys.platform == "win32"
GIT_TIMEOUT = 10
SNAPSHOTS_KEPT = 4

E_NO_FOLDER = "{folder} is not a folder"
E_NO_GIT = "git not found on PATH: install git"
E_NOT_CLONE = "{folder} is not a git clone: give --wiki the team wiki's clone"
E_NOT_TOP = "{folder} is inside a git clone: give its top, {top}"
E_NO_WIKI = "no wiki/ folder at {ref} ({sha12}) in {name}"
E_NO_WIKI_AT = "no wiki/ folder at {sha12} in {name}"  # a commit other than the config ref's
E_GIT = "git {sub} failed (exit {code})"
E_GIT_SLOW = "git {sub} took over {timeout} s"
E_GIT_START = "git {sub} could not be started"
E_GIT_OLD = "git 2.25 or later is needed: update git"
E_GIT_ODD = "git {sub} gave output this server can't read"
E_MISSING = "blob {obj12} of {path} is missing from this clone (a partial clone?)"

# ToolError.kind from open_clone
NO_FOLDER, NO_GIT, NOT_CLONE, NOT_TOP = "no-folder", "no-git", "not-clone", "not-top"

TIMED_OUT = -1  # Ran.code when git ran past GIT_TIMEOUT
NOT_STARTED = 127  # Ran.code when git could not be started, or its output not collected

_REV = re.compile(r"[A-Za-z0-9._/@^~-]+")
_SHA = re.compile(r"[0-9a-f]{40}")
_DATE = "%cs"  # since git 2.25; an older git prints it as it stands
_FIELD = "%H%x00" + _DATE
# A local copy of wiki_settings.clean_env's rule (this server never imports the core).
_KEEP_GIT = ("GIT_SSL_CAINFO", "GIT_SSL_CAPATH")
_DROP_ENV = ("MSYS2_ARG_CONV_EXCL",)


class Ran(NamedTuple):
    code: int  # git's exit status, TIMED_OUT or NOT_STARTED
    out: bytes
    err: bytes


def clean_env() -> dict[str, str]:
    """os.environ without the inherited GIT_* (but the TLS ones) and
    MSYS2_ARG_CONV_EXCL, with no prompts, replace objects or optional locks,
    and no lazy fetch: a partial clone's missing blob is an error, never a
    fetch that writes to the clone."""
    env = {k: v for k, v in os.environ.items()
           if (not k.upper().startswith("GIT_") or k.upper() in _KEEP_GIT) and k.upper() not in _DROP_ENV}
    return {**env, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_OPTIONAL_LOCKS": "0",
            "GIT_NO_LAZY_FETCH": "1"}


def run(argv: list[str], data: bytes | None = None) -> Ran:
    """argv with the clean environment; stdin data, else none. Returns within
    GIT_TIMEOUT whatever argv does: Windows' cmd\\git.exe is a wrapper, and
    killing it leaves the real git holding the pipes, which subprocess.run
    then waits for. Here a thread of its own waits for them."""
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=clean_env(),
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        return Ran(NOT_STARTED, b"", (e.strerror or str(e)).encode())
    done: list[Ran] = []

    def collect() -> None:
        try:
            out, err = proc.communicate(data)
            done.append(Ran(proc.returncode, out, err))
        except Exception as e:  # noqa: BLE001  (nobody above this thread sees it, and it would read as a timeout)
            done.append(Ran(NOT_STARTED, b"", type(e).__name__.encode()))
            proc.kill()

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    reader.join(GIT_TIMEOUT)
    if done:
        return done[0]
    proc.kill()
    return Ran(TIMED_OUT, b"", b"")


def _first_line(b: bytes) -> str:
    return next(iter(b.decode("utf-8", "replace").strip().splitlines()), "")


def git_error(sub: str, ran: Ran) -> ToolError:
    """E_GIT for a failed, slow or unstartable git <sub>, git's first stderr
    line (or why it couldn't start) as detail."""
    if ran.code == TIMED_OUT:
        return ToolError(E_GIT_SLOW.format(sub=sub, timeout=GIT_TIMEOUT))
    if ran.code == NOT_STARTED:
        return ToolError(E_GIT_START.format(sub=sub), detail=_first_line(ran.err))
    return ToolError(E_GIT.format(sub=sub, code=ran.code), detail=_first_line(ran.err))


def no_wiki(config: Config, sha: str, ref_sha: str | None) -> ToolError:
    """E_NO_WIKI for commit sha: naming config.ref when sha is its commit."""
    if sha == ref_sha:
        return ToolError(E_NO_WIKI.format(ref=config.ref, sha12=sha[:12], name=config.name))
    return ToolError(E_NO_WIKI_AT.format(sha12=sha[:12], name=config.name))


def real_path(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def tool_path(name: str) -> str | None:
    """The program name on PATH, as its absolute path; None if missing or
    found only in the current folder (which Windows searches before PATH)."""
    exe = shutil.which(name)
    if not exe:
        return None
    where = real_path(os.path.dirname(os.path.abspath(exe)))
    on_path = any(p and real_path(p) == where for p in os.environ.get("PATH", "").split(os.pathsep))
    return os.path.abspath(exe) if on_path or where != real_path(os.getcwd()) else None


def git_path() -> str | None:
    return tool_path("git")


def _commit(out: bytes) -> Commit | None:
    """A Commit from `log -1 --format=%H%x00%cs` output."""
    sha, _, date = out.decode("ascii", "replace").strip().partition("\0")
    return Commit(sha, date) if _SHA.fullmatch(sha) else None


def _tree(out: bytes) -> tuple[list[tuple[str, str, str]], dict[str, str]]:
    """`ls-tree -r -z` output: (mode, type, path) entries, and path -> object
    for each; a path that isn't valid UTF-8 is left out."""
    entries, objects = [], {}
    for record in filter(None, out.split(b"\0")):
        meta, _, raw = record.partition(b"\t")
        mode, kind, obj = meta.decode("ascii", "replace").split(" ")[:3]
        try:
            path = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        entries.append((mode, kind, path))
        objects[path] = obj
    return entries, objects


def _blobs(out: bytes, paths: tuple[str, ...]) -> list[str] | ToolError:
    """`cat-file --batch` output of the paths' blobs, decoded; E_MISSING for
    a blob the clone lacks, E_GIT_ODD for output it can't read."""
    texts, at = [], 0
    for path in paths:
        end = out.find(b"\n", at)
        head = out[at:end].split(b" ")
        if end >= 0 and len(head) == 2 and head[1] == b"missing":
            return ToolError(E_MISSING.format(obj12=head[0].decode("ascii", "replace")[:12], path=path))
        if end < 0 or len(head) != 3 or head[1] != b"blob" or not head[2].isdigit():
            return ToolError(E_GIT_ODD.format(sub="cat-file"))
        start = end + 1
        at = start + int(head[2]) + 1
        texts.append(out[start:at - 1].decode("utf-8", "replace"))
    return texts


class Clone:
    """wc_pages.Source over the wiki clone at config.folder (its top)."""

    def __init__(self, config: Config, git: str) -> None:
        self.config = config
        self.git = git
        self._snapshots: OrderedDict[str, Snapshot] = OrderedDict()

    def _git(self, *args: str, data: bytes | None = None) -> Ran:
        return run([self.git, "-C", self.config.folder, "--no-pager", "--literal-pathspecs",
                    "-c", "core.quotepath=off", *args], data)

    def resolve(self, rev: str) -> Commit | ToolError:
        """rev's commit: one process; refused without one when rev could be
        an option, holds other characters or is a range."""
        if rev.startswith("-") or not _REV.fullmatch(rev) or ".." in rev:
            return ToolError(E_BAD_REF.format(ref=rev))
        ran = self._git("log", "-1", "--no-show-signature", f"--format={_FIELD}", f"{rev}^{{commit}}", "--")
        commit = _commit(ran.out) if ran.code == 0 else None
        if commit:
            return ToolError(E_GIT_OLD) if commit.date == _DATE else commit
        if ran.code in (TIMED_OUT, NOT_STARTED):
            return git_error("log", ran)
        if HEX.fullmatch(rev):
            return ToolError(E_NOT_IN_CLONE.format(x=rev), NOT_IN_CLONE, _first_line(ran.err))
        return ToolError(E_BAD_REF.format(ref=rev), detail=_first_line(ran.err))

    def snapshot(self, commit: Commit) -> Snapshot | ToolError:
        """The served pages at commit; the last SNAPSHOTS_KEPT by use are kept."""
        kept = self._snapshots.get(commit.sha)
        if kept is not None:
            self._snapshots.move_to_end(commit.sha)
            return kept
        got = self._read(commit)
        if isinstance(got, Snapshot):
            self._snapshots[commit.sha] = got
            while len(self._snapshots) > SNAPSHOTS_KEPT:
                self._snapshots.popitem(last=False)
        return got

    def _read(self, commit: Commit) -> Snapshot | ToolError:
        ran = self._git("ls-tree", "-r", "-z", "--full-tree", commit.sha, "--", "wiki", "ontology.md")
        if ran.code in (TIMED_OUT, NOT_STARTED):
            return git_error("ls-tree", ran)
        if ran.code != 0:
            return ToolError(E_NOT_IN_CLONE.format(x=commit.sha), NOT_IN_CLONE, _first_line(ran.err))
        entries, objects = _tree(ran.out)
        if not any(path.startswith("wiki/") for _, _, path in entries):
            ref = self.resolve(self.config.ref)
            return no_wiki(self.config, commit.sha, ref.sha if isinstance(ref, Commit) else None)
        paths = served(entries)
        if not paths:
            return Snapshot(commit, {})
        batch = self._git("cat-file", "--batch", data=b"".join(f"{objects[p]}\n".encode() for p in paths))
        texts = _blobs(batch.out, paths) if batch.code == 0 else git_error("cat-file", batch)
        if isinstance(texts, ToolError):
            return texts
        return Snapshot(commit, {p: parse_page(p, t) for p, t in zip(paths, texts, strict=True)})

    def last_changed(self, sha: str, path: str) -> Change | None:
        """The newest commit at or before sha that changed path (a page or a
        folder); None if none, or on any failure."""
        if not _SHA.fullmatch(sha):
            return None
        ran = self._git("log", "-1", "--no-show-signature", f"--format={_FIELD}", sha, "--", path)
        commit = _commit(ran.out) if ran.code == 0 else None
        return Change(commit.sha, commit.date) if commit else None

    def is_ancestor(self, older: str, newer: str) -> bool:
        if older == newer:
            return True
        if not (_SHA.fullmatch(older) and _SHA.fullmatch(newer)):
            return False
        return self._git("merge-base", "--is-ancestor", older, newer).code == 0

    def pushed(self, sha: str) -> bool:
        """Whether a remote-tracking branch contains sha; False on any failure."""
        if not _SHA.fullmatch(sha):
            return False
        ran = self._git("branch", "-r", "--contains", sha)
        return ran.code == 0 and bool(ran.out.strip())


def open_clone(config: Config) -> Clone | ToolError:
    """A Clone when config.folder is a git clone's top; one process."""
    folder = config.folder
    if not os.path.isdir(folder):
        return ToolError(E_NO_FOLDER.format(folder=folder), NO_FOLDER)
    git = git_path()
    if git is None:
        return ToolError(E_NO_GIT, NO_GIT)
    ran = run([git, "-C", folder, "--no-pager", "rev-parse", "--show-toplevel"])
    if ran.code in (TIMED_OUT, NOT_STARTED):
        return git_error("rev-parse", ran)
    top = ran.out.decode("utf-8", "replace").strip()
    if ran.code != 0 or not top:
        return ToolError(E_NOT_CLONE.format(folder=folder), NOT_CLONE, _first_line(ran.err))
    if real_path(top) != real_path(folder):
        return ToolError(E_NOT_TOP.format(folder=folder, top=top), NOT_TOP)
    return Clone(config, git)
