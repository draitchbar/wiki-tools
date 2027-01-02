"""clone_state.py: one line saying that the wiki's clone is behind its
upstream, has commits the upstream doesn't, or both (docs/adr.md, 31), for
the session start's status part (session/start.py); no command of its own.

state_line(root) fetches the branch checked out from its configured
upstream, stopped after FETCH_LIMIT seconds, and compares. It moves only
that branch's remote-tracking ref, never the branch or the work tree, and
can't prompt: no terminal, askpass or credential window. When the fetch
fails or is stopped it compares with the ref as last fetched, and says so.
"" when there is nothing to say: up to date, a detached HEAD, no upstream
with a remote-tracking ref, no git repository, not a wiki (no
raw/sync-log.md).

A stopped fetch keeps nothing, and its partial pack stays until git's own
gc: a large update would never get through at a session start, so the line
then asks for a `git fetch` without a limit.

Its fetch isn't shared with cloud_update.py: that module imports only the
standard library, since its merge may replace the plugin's files under it
(tests/scripts/session/test_cloud_update.py, test_standalone), and the rules here on
prompts and child processes are for the user's own machine.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
from typing import Literal, NamedTuple

from wikiplugin.guard import contract
from wikiplugin.shared import wiki_settings

FETCH_LIMIT = 5
GRACE = 1
TASKKILL_LIMIT = 3
_TRACKING = "refs/remotes/"
_UPSTREAM = "%(if)%(HEAD)%(then)%(upstream)%00%(upstream:remotename)%00%(upstream:remoteref)%(end)"
_NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)

Fetched = Literal["done", "failed", "stopped"]


class Upstream(NamedTuple):
    ref: str  # the remote-tracking ref, refs/remotes/...
    remote: str
    branch: str  # the ref on the remote, refs/heads/...


def upstream_of(out: bytes | None) -> Upstream | None:
    """The checked-out branch's upstream from for-each-ref's output in the
    format _UPSTREAM (an empty line for every other branch)."""
    fields = (out or b"").decode("utf-8", "replace").strip("\n").split("\0")
    if len(fields) != len(Upstream._fields) or not all(fields) or not fields[0].startswith(_TRACKING):
        return None
    return Upstream(*fields)


def counts_of(out: bytes | None) -> tuple[int, int] | None:
    """(ahead, behind) from `rev-list --left-right --count`'s output."""
    fields = (out or b"").split()
    return (int(fields[0]), int(fields[1])) if len(fields) == 2 and all(f.isdigit() for f in fields) else None


def wording(name: str, ahead: int, behind: int, fetched: Fetched) -> str:
    """The line for a clone ahead and behind by these counts of the upstream
    name (origin/main), "" for nothing to say."""
    if not ahead and not behind:
        return (f"Couldn't check whether this wiki is behind {name}: the fetch took over {FETCH_LIMIT} s. "
                "Tell the user and have `git fetch` run.\n") if fetched == "stopped" else ""
    upstream = name + {"done": "",
                       "failed": " (as last fetched; fetching now failed)",
                       "stopped": f" (as last fetched; the fetch took over {FETCH_LIMIT} s: have `git fetch` run)"}[fetched]
    if not behind:
        return (f"This wiki has {ahead} local commit(s) not on {upstream}: /wiki:save pushes them where saving "
                "is on for that branch, else the user does.\n")
    if not ahead:
        return (f"This wiki is {behind} commit(s) behind {upstream}: before ingesting, writing pages or saving, "
                "tell the user and have `git pull --ff-only` run.\n")
    return (f"This wiki is {behind} commit(s) behind {upstream} and has {ahead} local commit(s) not on it: "
            "`git pull --ff-only` won't work. Tell the user; it needs a merge before other work: /wiki:save "
            "where saving is on for that branch, else the user.\n")


def fetch_env() -> dict[str, str]:
    """clean_env() with every way to ask the user off. Askpass is set empty,
    not dropped: git would then take core.askPass."""
    return {**wiki_settings.clean_env(), "GIT_ASKPASS": "", "SSH_ASKPASS": "", "SSH_ASKPASS_REQUIRE": "never",
            "GCM_INTERACTIVE": "never"}


def _stop(p: subprocess.Popen[bytes]) -> None:
    """End the fetch and what it started (ssh, a credential helper)."""
    if sys.platform == "win32":
        # The tree is found through its parent, so before the parent ends.
        taskkill = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "taskkill.exe")
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run([taskkill, "/T", "/F", "/PID", str(p.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW,
                           timeout=TASKKILL_LIMIT, check=False)
        with contextlib.suppress(OSError):
            p.kill()
    else:
        # SIGTERM first: git then removes its locks. A child can outlive git.
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGTERM)
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.wait(GRACE)
        with contextlib.suppress(OSError):
            os.killpg(p.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):
        p.wait(GRACE)


def fetch(root: str, up: Upstream) -> Fetched:
    """Fetch up's branch into its remote-tracking ref, and nothing else. No
    pipe: a process git started could hold it open."""
    settings = (f"core.hooksPath={contract.PLUGIN}/git-hooks-off", "http.sslVerify=true", "gc.auto=0",
                "maintenance.auto=false", "fetch.writeCommitGraph=false",
                f"remote.{up.remote}.followRemoteHEAD=never")
    argv = ["git", "-C", root, *(a for s in settings for a in ("-c", s)),
            "fetch", "-q", "--no-tags", "--no-prune", "--no-recurse-submodules", "--no-write-fetch-head",
            "--refmap=", "--", up.remote, f"+{up.branch}:{up.ref}"]
    try:
        # A session of its own: ssh finds no terminal to ask on.
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, env=fetch_env(), start_new_session=True,
                             creationflags=_NO_WINDOW)
    except OSError:
        return "failed"
    try:
        return "done" if p.wait(FETCH_LIMIT) == 0 else "failed"
    except subprocess.TimeoutExpired:
        _stop(p)
        return "stopped"
    except BaseException:  # Ctrl-C reaches the hook, not the fetch's own session
        _stop(p)
        raise


def state_line(root: str) -> str:
    """The line for the wiki at root, "" for nothing to say."""
    if not os.path.isfile(os.path.join(root, "raw", "sync-log.md")):
        return ""
    up = upstream_of(wiki_settings.git_bytes(root, "for-each-ref", f"--format={_UPSTREAM}", "refs/heads"))
    if up is None:
        return ""
    fetched = fetch(root, up)
    counts = counts_of(wiki_settings.git_bytes(root, "rev-list", "--left-right", "--count", f"HEAD...{up.ref}", "--"))
    ahead, behind = counts or (0, 0)
    return wording(up.ref.removeprefix(_TRACKING), ahead, behind, fetched)
