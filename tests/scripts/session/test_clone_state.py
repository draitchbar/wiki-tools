"""clone_state.py, the session start's line on a wiki whose clone is behind
its upstream, ahead of it or both (docs/adr.md, 31). The parsing and the
wording as units; the rest through `wiki.main(["hook", "session-start",
"status"])` with sync_status.main faked, on a wiki whose remote is a local
bare repository (never the network). A fetch that hangs: its steps with a
fake Popen, one real one under --e2e."""

import itertools
import json
import os
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
import wiki
from wikiplugin.session import clone_state
from wikiplugin.session import start as session_start
from wikiplugin.sources import sync_status

from conftest import NO_MAINTENANCE, TESTS, call_main, copytree, git, posix, write
from save_wiki import append, commit_at

CLIENTS = TESTS / "fixtures" / "clients"
STATUS = "status out\n"
FAILING = " (as last fetched; fetching now failed)"
SLOW = " (as last fetched; the fetch took over 5 s: have `git fetch` run)"


def behind(upstream, n=1):
    return ("This wiki is %d commit(s) behind %s: before ingesting, writing pages or saving, tell the user and "
            "have `git pull --ff-only` run.\n" % (n, upstream))


def ahead(upstream, n=1):
    return ("This wiki has %d local commit(s) not on %s: /wiki:save pushes them where saving is on for that "
            "branch, else the user does.\n" % (n, upstream))


def diverged(upstream, n=1, own=1):
    return ("This wiki is %d commit(s) behind %s and has %d local commit(s) not on it: `git pull --ff-only` won't "
            "work. Tell the user; it needs a merge before other work: /wiki:save where saving is on for that "
            "branch, else the user.\n" % (n, upstream, own))


def unchecked(upstream, limit=5):
    return ("Couldn't check whether this wiki is behind %s: the fetch took over %d s. Tell the user and have "
            "`git fetch` run.\n" % (upstream, limit))


# --- units: git's output, the wording ------------------------------------------

@pytest.mark.parametrize("out,want", [
    pytest.param(b"\nrefs/remotes/origin/main\0origin\0refs/heads/main\n\n",
                 ("refs/remotes/origin/main", "origin", "refs/heads/main"), id="clone-state/upstream"),
    pytest.param(b"refs/remotes/up/stream/a/b\0up/stream\0refs/heads/a/b\n",
                 ("refs/remotes/up/stream/a/b", "up/stream", "refs/heads/a/b"), id="clone-state/upstream-slashes"),
    pytest.param(None, None, id="clone-state/upstream-git-fails"),
    pytest.param(b"", None, id="clone-state/upstream-no-branch"),
    pytest.param(b"\n\n", None, id="clone-state/upstream-detached"),
    pytest.param(b"\0\0\n", None, id="clone-state/upstream-none"),
    pytest.param(b"refs/heads/main\0.\0refs/heads/main\n", None, id="clone-state/upstream-local"),
    pytest.param(b"\0https://example.com/w\0refs/heads/main\n", None, id="clone-state/upstream-url-remote"),
    pytest.param(b"refs/heads/main\0origin\0refs/heads/main\n", None, id="clone-state/upstream-mirror"),
    pytest.param(b"refs/remotes/origin/main\0\0\n", None, id="clone-state/upstream-no-remote-name"),
])
def test_upstream_of(out, want):
    assert clone_state.upstream_of(out) == want


@pytest.mark.parametrize("out,want", [
    pytest.param(b"1\t2\n", (1, 2), id="clone-state/counts"),
    pytest.param(b"0\t0\n", (0, 0), id="clone-state/counts-equal"),
    pytest.param(None, None, id="clone-state/counts-git-fails"),
    pytest.param(b"", None, id="clone-state/counts-empty"),
    pytest.param(b"a\tb\n", None, id="clone-state/counts-not-numbers"),
])
def test_counts_of(out, want):
    assert clone_state.counts_of(out) == want


U = "origin/main"


@pytest.mark.parametrize("own,new,fetched,want", [
    pytest.param(0, 2, "done", behind(U, 2), id="clone-state/text-behind"),
    pytest.param(0, 2, "failed", behind(U + FAILING, 2), id="clone-state/text-behind-failed"),
    pytest.param(0, 2, "stopped", behind(U + SLOW, 2), id="clone-state/text-behind-stopped"),
    pytest.param(1, 0, "done", ahead(U), id="clone-state/text-ahead"),
    pytest.param(1, 0, "failed", ahead(U + FAILING), id="clone-state/text-ahead-failed"),
    pytest.param(1, 0, "stopped", ahead(U + SLOW), id="clone-state/text-ahead-stopped"),
    pytest.param(1, 2, "done", diverged(U, 2), id="clone-state/text-diverged"),
    pytest.param(1, 2, "failed", diverged(U + FAILING, 2), id="clone-state/text-diverged-failed"),
    pytest.param(1, 2, "stopped", diverged(U + SLOW, 2), id="clone-state/text-diverged-stopped"),
    pytest.param(0, 0, "done", "", id="clone-state/text-equal"),
    pytest.param(0, 0, "failed", "", id="clone-state/text-equal-failed"),
    pytest.param(0, 0, "stopped", unchecked(U), id="clone-state/text-equal-stopped"),
])
def test_wording(own, new, fetched, want):
    assert clone_state.wording(U, own, new, fetched) == want


# --- through the hook, on a clone ------------------------------------------------

class Clone:
    """A wiki (w) on commit base with its remote (bare) one commit on, at
    new; local is a commit of its own, on no branch. The refs are set by
    writing their files."""

    def __init__(self, t, commits):
        self.w, self.bare = t / "wiki", t / "remote.git"
        self.base, self.local, self.new = commits
        self.config('[remote "origin"]\n\turl = %s\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n' % posix(self.bare))
        self.track("main")

    def config(self, text):
        append(self.w / ".git/config", text)

    def url(self, new):
        f = self.w / ".git/config"
        write(f, f.read_text(encoding="utf-8").replace("url = " + posix(self.bare) + "\n", "url = " + new + "\n"))

    def track(self, branch, upstream="main"):
        self.config('[branch "%s"]\n\tremote = origin\n\tmerge = refs/heads/%s\n' % (branch, upstream))

    def offline(self):
        """The remote gone; its new commit still readable, as after an earlier fetch."""
        write(self.w / ".git/objects/info/alternates", posix(self.bare / "objects") + "\n")
        self.url(posix(self.bare.with_name("gone.git")))

    def ref(self, name, commit):
        write(self.w / ".git" / name, commit + "\n")

    def at(self, name):
        f = self.w / ".git" / name
        return f.read_text().strip() if f.exists() else None

    def refs(self):
        d = self.w / ".git"
        return {p.relative_to(d).as_posix(): p.read_text() for p in (d / "refs").rglob("*") if p.is_file()}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The folder Clone's copies come from, and its three commits."""
    t = tmp_path_factory.mktemp("clone-state")
    w, other = t / "wiki", t / "other"
    git(t, "init", "-q", "wiki")
    write(w / "raw/sync-log.md", "# Sync log\n")
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "base")
    base = commit_at(w, w / ".git", "HEAD")
    copytree(w / ".git", other / ".git")
    git(other, "commit", "-q", "--allow-empty", "-m", "new")
    new = commit_at(other, other / ".git", "HEAD")
    bare = copytree(other / ".git", t / "remote.git")
    write(bare / "config", "[core]\n\trepositoryformatversion = 0\n\tbare = true\n" + NO_MAINTENANCE)
    git(w, "commit", "-q", "--allow-empty", "-m", "local")
    local = commit_at(w, w / ".git", "HEAD")
    write(w / ".git/refs/heads/main", base + "\n")
    write(w / ".git/refs/remotes/origin/main", base + "\n")
    return t, (base, local, new)


@pytest.fixture
def clone(built, tmp_path):
    t, commits = built
    for name in ("wiki", "remote.git"):
        copytree(t / name, tmp_path / name)
    return Clone(tmp_path, commits)


@pytest.fixture
def start(clone, monkeypatch):
    """start(**kw): the whole status hook in the wiki, sync-status faked:
    the session context. A limit no slow machine's local fetch reaches."""
    monkeypatch.setattr(clone_state, "FETCH_LIMIT", 60)
    monkeypatch.setattr(sync_status, "main", lambda argv: sys.stdout.buffer.write(STATUS.encode()) * 0)

    def _start(cwd=None, input=b"", env=None):
        r = call_main(wiki.main, ["hook", "session-start", "status"], cwd=cwd or clone.w, input=input, env=env)
        assert (r.rc, r.err) == (0, b""), r
        return json.loads(r.out)["additionalContext"] if r.out else ""
    return _start


def no_process(monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("a process started: %r" % (a,)))


@pytest.mark.checks("clone-state/behind", "clone-state/before-sync-status")
def test_behind(clone, start, monkeypatch):
    """The line comes first, and sync-status already sees the fetched ref."""
    seen = []

    def fake(argv):
        seen.append(clone.at("refs/remotes/origin/main"))
        sys.stdout.buffer.write(STATUS.encode())
        return 0
    monkeypatch.setattr(sync_status, "main", fake)
    assert start() == behind(U) + STATUS
    assert seen == [clone.new]
    assert clone.at("refs/heads/main") == clone.base


@pytest.mark.checks("clone-state/ahead")
def test_ahead(clone, start):
    write(clone.bare / "refs/heads/main", clone.base + "\n")
    clone.ref("refs/heads/main", clone.local)
    assert start() == ahead(U) + STATUS


@pytest.mark.checks("clone-state/diverged")
def test_diverged(clone, start):
    clone.ref("refs/heads/main", clone.local)
    assert start() == diverged(U) + STATUS


@pytest.mark.checks("clone-state/up-to-date")
def test_up_to_date(clone, start):
    write(clone.bare / "refs/heads/main", clone.base + "\n")
    assert start() == STATUS


@pytest.mark.checks("clone-state/dirty")
def test_dirty(clone, start):
    """Changed and new files silence nothing and stay as they are."""
    write(clone.w / "raw/sync-log.md", "# Sync log\n\nchanged\n")
    write(clone.w / "new.md", "new\n")
    assert start() == behind(U) + STATUS
    assert (clone.w / "raw/sync-log.md").read_bytes() == b"# Sync log\n\nchanged\n"


@pytest.mark.checks("clone-state/other-branch")
def test_other_branch(clone, start):
    """The branch checked out against its own upstream, not main's."""
    write(clone.bare / "refs/heads/other", clone.new + "\n")
    write(clone.bare / "refs/heads/main", clone.base + "\n")
    clone.track("topic", "other")
    clone.ref("refs/heads/topic", clone.base)
    write(clone.w / ".git/HEAD", "ref: refs/heads/topic\n")
    assert start() == behind("origin/other") + STATUS  # its ref was never fetched before


@pytest.mark.parametrize("last,want", [
    pytest.param("new", behind(U + FAILING), id="clone-state/fetch-fails-known-behind"),
    pytest.param("base", "", id="clone-state/fetch-fails-equal"),
    pytest.param(None, "", id="clone-state/fetch-fails-no-ref"),
])
def test_fetch_fails(clone, start, last, want):
    clone.offline()
    if last:
        clone.ref("refs/remotes/origin/main", getattr(clone, last))
    else:
        (clone.w / ".git/refs/remotes/origin/main").unlink()
    assert start() == want + STATUS


@pytest.mark.parametrize("how", [pytest.param("detached", id="clone-state/detached"),
                                 pytest.param("no-upstream", id="clone-state/no-upstream"),
                                 pytest.param("local", id="clone-state/local-upstream"),
                                 pytest.param("no-repository", id="clone-state/no-repository")])
def test_nothing_to_compare(clone, start, how, monkeypatch):
    """No line and no fetch."""
    where = clone.w
    if how == "detached":
        write(clone.w / ".git/HEAD", clone.base + "\n")
    elif how == "no-repository":
        where = clone.w.parent / "plain"
        write(where / "raw/sync-log.md", "# Sync log\n")
    else:
        clone.ref("refs/heads/topic", clone.base)
        write(clone.w / ".git/HEAD", "ref: refs/heads/topic\n")
        if how == "local":
            clone.config('[branch "topic"]\n\tremote = .\n\tmerge = refs/heads/main\n')
            clone.ref("refs/heads/main", clone.local)
    monkeypatch.setattr(clone_state, "fetch", lambda *a: pytest.fail("fetched"))
    assert start(where, env={"CLAUDE_PROJECT_DIR": str(where)}) == STATUS


@pytest.mark.parametrize("env,wiki_folder", [
    pytest.param({"CLAUDE_CODE_REMOTE": "true"}, True, id="clone-state/cloud"),
    pytest.param({}, False, id="clone-state/not-a-wiki"),
])
def test_no_git_call(clone, monkeypatch, env, wiki_folder):
    if not wiki_folder:
        (clone.w / "raw/sync-log.md").unlink()
    no_process(monkeypatch)
    seen = []
    r = call_main(lambda argv: seen.append(session_start.behind()), [], cwd=clone.w,
                  env=dict(env, CLAUDE_PROJECT_DIR=str(clone.w)))
    assert (r.rc, seen) == (0, [""])


@pytest.mark.parametrize("fixture", [
    pytest.param("claude-session-start-resume.json", id="clone-state/resume"),
    pytest.param("claude-session-start-compact.json", id="clone-state/compact"),
    pytest.param("copilot-session-start-resume.json", id="clone-state/copilot-resume"),
])
def test_not_a_new_session(clone, start, monkeypatch, fixture):
    no_process(monkeypatch)
    assert start(input=(CLIENTS / fixture).read_bytes()) == ""


@pytest.mark.checks("clone-state/unexpected-error")
def test_unexpected_error(clone, monkeypatch):
    """No line; the status and its exit code as without it."""
    def boom(root):
        raise RuntimeError("x")

    def fake(argv):
        sys.stdout.buffer.write(STATUS.encode())
        return 3
    monkeypatch.setattr(clone_state, "state_line", boom)
    monkeypatch.setattr(sync_status, "main", fake)
    r = call_main(wiki.main, ["hook", "session-start", "status"], cwd=clone.w)
    assert (r.rc, r.err, json.loads(r.out)["additionalContext"]) == (3, b"", STATUS)


@pytest.mark.checks("clone-state/one-ref-moves", "clone-state/no-git-hooks", "clone-state/tls-checked")
def test_one_ref_moves(clone, start, monkeypatch, tmp_path):
    """Whatever the clone's config asks for (pruning, tags, a second
    mapping), only the upstream's tracking ref moves; no hook runs and no
    FETCH_HEAD is written; TLS is checked; no gc, maintenance or
    commit-graph write follows the fetch."""
    write(clone.bare / "refs/tags/v1", clone.new + "\n")
    write(clone.bare / "refs/heads/extra", clone.new + "\n")
    clone.ref("refs/remotes/origin/gone", clone.base)
    clone.ref("refs/tags/mine", clone.base)
    clone.config('[fetch]\n\tprune = true\n\tpruneTags = true\n[remote "origin"]\n\ttagOpt = --tags\n'
                 '\tfetch = +refs/heads/*:refs/copies/*\n')
    mark = tmp_path / "hook-ran"
    write(clone.w / ".git/hooks/reference-transaction", "#!/bin/sh\necho x > '%s'\n" % posix(mark)).chmod(0o755)
    seen, real = [], subprocess.Popen

    def popen(argv, **kw):
        seen.append(argv)
        return real(argv, **kw)
    monkeypatch.setattr(clone_state.subprocess, "Popen", popen)
    before = clone.refs()
    assert start() == behind(U) + STATUS
    assert clone.refs() == {**before, "refs/remotes/origin/main": clone.new + "\n"}
    assert not (clone.w / ".git/packed-refs").exists()
    assert not mark.exists() and not (clone.w / ".git/FETCH_HEAD").exists()
    fetches = [argv for argv in seen if "fetch" in argv]
    assert len(fetches) == 1
    assert {("-c", s) for s in ("http.sslVerify=true", "gc.auto=0", "maintenance.auto=false",
                                "fetch.writeCommitGraph=false")} <= set(itertools.pairwise(fetches[0]))


# --- the fetch can't ask, and ends -------------------------------------------------

@pytest.mark.checks("clone-state/env")
def test_env(monkeypatch):
    for k in ("GIT_ASKPASS", "SSH_ASKPASS", "GIT_DIR", "GIT_SSH_COMMAND"):
        monkeypatch.setenv(k, "x")
    env = clone_state.fetch_env()
    assert {k: env.get(k) for k in ("GIT_TERMINAL_PROMPT", "GIT_ASKPASS", "SSH_ASKPASS", "SSH_ASKPASS_REQUIRE",
                                    "GCM_INTERACTIVE", "GIT_DIR", "GIT_SSH_COMMAND")} == {
        "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": "", "SSH_ASKPASS_REQUIRE": "never",
        "GCM_INTERACTIVE": "never", "GIT_DIR": None, "GIT_SSH_COMMAND": None}


@pytest.mark.checks("clone-state/no-askpass")
def test_no_askpass(tmp_path):
    """git asks core.askPass with GIT_ASKPASS merely unset, never in
    fetch_env()."""
    mark = tmp_path / "asked"
    script = write(tmp_path / "askpass", "#!/bin/sh\necho x > '%s'\necho x\n" % posix(mark))
    script.chmod(0o755)
    env = clone_state.fetch_env()

    def fill(env):
        subprocess.run(["git", "-c", "credential.helper=", "-c", "core.askPass=" + posix(script), "credential", "fill"],
                       input=b"protocol=https\nhost=example.invalid\n\n", stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, env=env, cwd=tmp_path, start_new_session=True)
        return mark.exists()
    assert not fill(env)
    assert fill({k: v for k, v in env.items() if k != "GIT_ASKPASS"})


class HangingFetch:
    """A Popen stand-in for a fetch that never ends by itself, nor by
    SIGTERM when stubborn; every step goes to calls."""

    def __init__(self, calls, stubborn=False):
        self.calls, self.stubborn, self.pid, self.done = calls, stubborn, 4321, False

    def wait(self, timeout=None):
        self.calls.append(("wait", timeout))
        if not self.done:
            raise subprocess.TimeoutExpired("git", timeout)
        return -15

    def kill(self):
        self.calls.append(("kill",))
        self.done = True


def fetch_hanging(monkeypatch, platform, p, options=None):
    monkeypatch.setattr(clone_state, "sys", SimpleNamespace(platform=platform))

    def popen(argv, **kw):
        if options is not None:
            options.update(kw)
        return p
    monkeypatch.setattr(clone_state.subprocess, "Popen", popen)
    return clone_state.fetch("w", clone_state.Upstream("refs/remotes/origin/main", "origin", "refs/heads/main"))


@pytest.mark.parametrize("stubborn", [pytest.param(False, id="clone-state/stop-posix"),
                                      pytest.param(True, id="clone-state/stop-posix-lingering")])
def test_stop_posix(monkeypatch, stubborn):
    """The group: SIGTERM, a second to end, then SIGKILL whether or not git
    itself ended. The fetch can't ask: its environment is fetch_env()'s."""
    calls, options = [], {}
    p = HangingFetch(calls, stubborn)
    monkeypatch.setattr(signal, "SIGKILL", 9, raising=False)

    def killpg(pid, sig):
        calls.append((pid, int(sig)))
        p.done = p.done or sig == 9 or not stubborn
        if sig == 9 and not stubborn:
            raise ProcessLookupError
    monkeypatch.setattr(os, "killpg", killpg, raising=False)
    assert fetch_hanging(monkeypatch, "linux", p, options) == "stopped"
    assert calls == [("wait", 5), (4321, 15), ("wait", 1), (4321, 9), ("wait", 1)]
    same_env = options["env"] == clone_state.fetch_env()
    assert same_env  # a bool: a diff would print the machine's environment
    assert options["start_new_session"] is True
    assert {options[s] for s in ("stdin", "stdout", "stderr")} == {subprocess.DEVNULL}


@pytest.mark.parametrize("works", [pytest.param(True, id="clone-state/stop-windows"),
                                   pytest.param(False, id="clone-state/stop-windows-taskkill-hangs")])
def test_stop_windows(monkeypatch, works):
    """taskkill takes the tree before git itself ends, in no window."""
    calls = []
    p = HangingFetch(calls)

    def run(argv, **kw):
        calls.append(("run", *argv[1:], kw["timeout"], kw["creationflags"]))
        assert posix(argv[0]).endswith("System32/taskkill.exe")
        assert {kw[s] for s in ("stdin", "stdout", "stderr")} == {subprocess.DEVNULL}
        if not works:
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
    monkeypatch.setattr(clone_state.subprocess, "run", run)
    monkeypatch.setattr(clone_state, "_NO_WINDOW", 0x08000000)
    options = {}
    assert fetch_hanging(monkeypatch, "win32", p, options) == "stopped"
    assert calls == [("wait", 5), ("run", "/T", "/F", "/PID", "4321", 3, 0x08000000), ("kill",), ("wait", 1)]
    assert options["creationflags"] == 0x08000000


@pytest.mark.checks("clone-state/interrupted")
def test_interrupted(monkeypatch):
    """Ctrl-C while waiting: the fetch is stopped, the interrupt goes on."""
    class Interrupted(HangingFetch):
        def wait(self, timeout=None):
            raise KeyboardInterrupt
    stopped = []
    p = Interrupted([])
    monkeypatch.setattr(clone_state, "_stop", stopped.append)
    with pytest.raises(KeyboardInterrupt):
        fetch_hanging(monkeypatch, "linux", p)
    assert stopped == [p]


@pytest.mark.checks("clone-state/git-missing")
def test_git_missing(monkeypatch):
    def popen(*a, **k):
        raise FileNotFoundError("git")
    monkeypatch.setattr(clone_state.subprocess, "Popen", popen)
    up = clone_state.Upstream("refs/remotes/origin/main", "origin", "refs/heads/main")
    assert clone_state.fetch("w", up) == "failed"


@pytest.mark.checks("clone-state/stopped-no-ref")
def test_stopped_no_ref(clone, start, monkeypatch):
    """Stopped before the first fetch ever: nothing to compare with, so the
    line asks for a fetch."""
    (clone.w / ".git/refs/remotes/origin/main").unlink()
    monkeypatch.setattr(clone_state, "fetch", lambda *a: "stopped")
    assert start() == unchecked(U, 60) + STATUS


@pytest.mark.e2e_only("a real wait; the steps are test_stop_posix's and test_stop_windows', in-process")
@pytest.mark.checks("clone-state/fetch-hangs")
def test_fetch_hangs(clone, start, monkeypatch, tmp_path):
    """A real fetch that hangs is stopped with what it started: its ssh
    command would otherwise write the mark after its sleep."""
    mark = tmp_path / "still-running"
    clone.url("ssh://example.invalid/x.git")
    clone.config('[core]\n\tsshCommand = "sleep 10; echo x > \'%s\';:"\n[ssh]\n\tvariant = simple\n' % posix(mark))
    monkeypatch.setattr(clone_state, "FETCH_LIMIT", 1)
    t = time.monotonic()
    assert start() == unchecked(U, 1) + STATUS
    took = time.monotonic() - t
    assert 1 <= took < 9, took
    time.sleep(12 - took)
    assert not mark.exists()
