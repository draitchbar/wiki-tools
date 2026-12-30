"""wc_repo.py: the code repository the wiki-context server runs in.

Whether it is one that --repo names (segments, matches), and what the call
log and absolute file arguments need of it: its folder name, branch, HEAD and
work trees. Read through wc_git.run with rev-parse, config --get-all and
worktree list only: never a command that reads the index (status, diff, ls-files),
which the repository's own settings can make start a program. The origin's
URL may hold a password: only its segments leave find.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import unquote

import wc_git
from wc_pages import ToolError, with_slashes

_SCP = re.compile(r"(?:[^/@]+@)?([^/:]{2,}):(?!//)(.*)", re.DOTALL)  # user@host:path; C:/x is a path
_PORT = re.compile(r":[0-9]+\Z")
_SHA = re.compile(r"[0-9a-f]{40}")
_WORKTREE = "worktree "


@dataclass(frozen=True)
class Place:
    top: str  # the work tree's top, forward slashes
    folder: str  # the repository's folder name, a worktree's main checkout's
    remote: tuple[str, ...]  # segments(origin's URL); () without an origin


@dataclass(frozen=True)
class Head:
    branch: str = ""  # "" when detached or unborn
    sha: str = ""  # 40 hex; "" when unborn or unreadable


def segments(text: str) -> tuple[str, ...]:
    """A URL's, scp-like address' or path's parts, casefolded, the host
    first: git@git.example.com:Example/Shop.git gives git.example.com,
    example, shop. No user, password or port."""
    text = text.strip().replace("\\", "/")
    if "://" in text:
        host, _, path = text.partition("://")[2].partition("/")
        parts = [_PORT.sub("", host.rpartition("@")[2]), *map(unquote, path.split("/"))]
    elif scp := _SCP.fullmatch(text):
        parts = [scp[1], *scp[2].split("/")]
    else:
        parts = text.split("/")
    kept = [part.casefold() for part in parts if part not in ("", ".")]
    return tuple(filter(None, (*kept[:-1], *(last.removesuffix(".git") for last in kept[-1:]))))


def matches(wanted: Sequence[str], place: Place) -> bool:
    """Whether one of the --repo values names place: the last segments of its
    origin, or without an origin its folder (a folder has no owner)."""
    def named(want: tuple[str, ...]) -> bool:
        if not place.remote:
            return want[-1] == place.folder.casefold()
        return place.remote[-len(want):] == want

    return any(named(want) for want in map(segments, wanted) if want)


def folder_name(common_dir: str, windows: bool) -> str:
    """The repository's folder name from its common .git folder: shop for
    /srv/shop/.git, lib for a submodule's /srv/shop/.git/modules/libs/lib."""
    parent, _, name = with_slashes(common_dir, windows).rstrip("/").rpartition("/")
    return (parent.rpartition("/")[2] if name == ".git" else name).removesuffix(".git")


def _git(git: str, folder: str, *args: str) -> wc_git.Ran:
    return wc_git.run([git, "-C", folder, "--no-pager", *args])


def _text(ran: wc_git.Ran) -> str:
    return ran.out.decode("utf-8", "replace").removesuffix("\n")


def find(git: str, cwd: str) -> Place | ToolError | None:
    """The repository whose work tree holds cwd: two processes. None when
    there is none; a ToolError when git was too slow or didn't start."""
    ran = _git(git, cwd, "rev-parse", "--show-toplevel", "--git-common-dir")
    if ran.code in (wc_git.TIMED_OUT, wc_git.NOT_STARTED):
        return wc_git.git_error("rev-parse", ran)
    top, _, common = _text(ran).rpartition("\n")
    if ran.code != 0 or not top:
        return None
    origin = _git(git, top, "config", "--get-all", "remote.origin.url")
    if origin.code in (wc_git.TIMED_OUT, wc_git.NOT_STARTED):
        return wc_git.git_error("config", origin)
    url = _text(origin).partition("\n")[0] if origin.code == 0 else ""  # of several, git fetches from the first
    # git prints every folder with forward slashes, and the common folder relative to cwd, with its links resolved.
    common_dir = os.path.normpath(os.path.join(os.path.realpath(cwd), common))
    return Place(top, folder_name(common_dir, wc_git.WINDOWS), segments(url))


def head(git: str, top: str) -> Head:
    """The branch and commit checked out at top: one process."""
    ran = _git(git, top, "rev-parse", "HEAD", "--symbolic-full-name", "HEAD")
    sha, _, ref = _text(ran).partition("\n")
    if ran.code != 0 or not _SHA.fullmatch(sha):
        return Head()
    return Head("" if ref == "HEAD" else ref.removeprefix("refs/heads/"), sha)


def roots(git: str, place: Place | None, project: str) -> tuple[str, ...]:
    """The folders an absolute file argument may be below, longest first (a
    worktree may lie inside the main checkout): the repository's work trees;
    project (CLAUDE_PROJECT_DIR or "") too when it is another spelling of one,
    not when it is a subfolder; alone outside git."""
    if place is None:
        return (project,) if project else ()
    listed = _text(_git(git, place.top, "worktree", "list", "--porcelain")).split("\n")
    tops = (place.top, *(line.removeprefix(_WORKTREE) for line in listed if line.startswith(_WORKTREE)))
    also = (project,) if project and wc_git.real_path(project) in map(wc_git.real_path, tops) else ()
    return tuple(sorted(dict.fromkeys((*tops, *also)), key=len, reverse=True))
