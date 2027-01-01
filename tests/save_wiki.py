"""The shared setup of the save tests (test_save*.py), split into
modules so they run on separate workers (xdist --dist loadfile, #115).

Each test gets a wiki whose remote is a local bare repository, reached
through the file:// test seam (WIKI_SAVE_TEST_FILE_URLS=1); a second clone
plays the other side (another session, the user). GitHub's checks run on a
github.com pin in-process, with save.transport patched to send its git
traffic to the bare repository, and a fake gh first on PATH that logs its
calls (tests/sources/save/fake_gh.py). Never the network.

Building a wiki takes about 14 git processes, slow on Windows (#115), so
each kind (also one a test prepares further: cloud sessions on, two sides
in conflict) is built once per module (`built`) and copied for every test,
always to the same folder (`cur`): the committed pin and the other
clone's origin name that folder, so a copy needs no rewiring. For the
same reason `head`, `remote` and `short` read the loose ref file and ask
git only where there is none (`commit_at`), and git's background
maintenance is off in each repository.

`Wiki.save` runs save.py in-process, also with --e2e (a process start
is slow on Windows, #123); only `save(..., launcher=True)` goes through
`cli`, so --e2e runs it in the call form: a save (test_push), a refusal
(test_permission_refused, one unknown-arguments case), a conflict,
exit 3 (test_non_ff_conflict), and one that save resolved, exit 3
(test_save_merge's test_index_and_dates_resolved). test_call_form and
test_non_utf8_path always run the call form.

What one function decides is tested on that function (no wiki, or no
save), with at least one case per call site through a whole save.

save.py's git calls are counted in the behaviour tests that run each form
(`calls`, `check`; the check names save/git-calls-*): none repeated in a
run, and exactly as many as the form needs (a git process is slow on
Windows, #123). Only in-process saves are counted, through save.Git.argv,
which every git call (run and marked's cat-file) goes through; a launcher
save records nothing.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import types

import pytest
from wikiplugin.save import save

from conftest import IS_WIN, NO_MAINTENANCE, PLUGIN_BASH, TESTS, call_main, git, norm, posix, write

FAKE_GH = TESTS / "sources" / "save" / "fake_gh.py"
GH_URL = "https://github.com/example/wiki"


def out(*args, cwd):
    return subprocess.run(["git", "-C", str(cwd)] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=True).stdout.decode().strip()


def file_url(p):
    p = posix(p)
    return "file://" + ("" if p.startswith("/") else "/") + p


def append(path, text):
    with open(path, "ab") as f:
        f.write(text.encode("utf-8"))


def commit_at(d, gitdir, ref):
    """The commit ref names (HEAD, a full refs/... name or a commit) in the
    repository at d, read from its loose ref file in gitdir; `git rev-parse`
    where there is none (packed, or no such ref), and for any other revision."""
    text = ref
    try:
        if ref == "HEAD" or ref.startswith("refs/"):
            text = (gitdir / ref).read_text().strip()
        if text.startswith("ref: "):
            text = (gitdir / text[5:]).read_text().strip()
    except (OSError, ValueError):
        pass
    return text if re.fullmatch("[0-9a-f]{40}", text) else out("rev-parse", ref, cwd=d)


@pytest.fixture(scope="module")
def fakebin(tmp_path_factory):
    d = tmp_path_factory.mktemp("fakegh")
    if IS_WIN:
        write(d / "gh.cmd", '@"%s" "%s" %%*\r\n' % (sys.executable, FAKE_GH))
    else:
        write(d / "gh", '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, FAKE_GH)).chmod(0o755)
    path = str(d) + os.pathsep + os.environ.get("PATH", "")
    found = shutil.which("gh", path=path)
    if not found or os.path.dirname(os.path.abspath(found)) != os.path.abspath(str(d)):
        pytest.exit("ABORT: the fake gh is not first on PATH; refusing to run save tests against a real gh.", 3)
    return path


class Wiki:
    """A wiki (w), its bare remote (bare) and another clone (other)."""

    def __init__(self, t, cli, fakebin, url=None, build=True):
        """build=False: t already holds a copy of a wiki built with this url."""
        self.t, self.cli = t, cli
        self.bare, self.w, self.other = t / "remote.git", t / "wiki", t / "other"
        self.log = t / "gh.log"
        self.url = url or file_url(self.bare)
        self.env = {"WIKI_SAVE_TEST_FILE_URLS": "1", "PATH": fakebin, "FAKE_GH_LOG": posix(self.log)}
        if build:
            self.build()

    def build(self):
        t = self.t
        # No template (sample hooks): fewer files to copy for each test.
        git(t, "init", "-q", "--template=", "--bare", "remote.git")
        append(self.bare / "config", NO_MAINTENANCE)
        git(t, "init", "-q", "wiki")
        self.ident(self.w)
        write(self.w / "CLAUDE.md", "# Test wiki\n")
        write(self.w / "wiki/index.md", "# Index\n\nline\n")
        write(self.w / "wiki/log.md", "# Log\n")
        self.config(enabled=True, url=self.url, base="main")
        git(self.w, "add", "-A")
        git(self.w, "commit", "-qm", "init")
        git(self.w, "push", "-q", posix(self.bare), "HEAD:refs/heads/main")
        git(t, "clone", "-q", "--template=", posix(self.bare), "other")
        self.ident(self.other)

    @staticmethod
    def ident(d):
        """In the clone d's own config: an identity, no line-ending
        conversion, seven-digit commit names (`short`), no maintenance."""
        append(d / ".git/config", "[user]\n\tname = t\n\temail = t@example.com\n"
               "[core]\n\tautocrlf = false\n\tabbrev = 7\n" + NO_MAINTENANCE)

    def config(self, commit=False, top=None, **cfg):
        """The settings file with cfg as its `save` section, beside the
        other top-level keys in top; with top alone, no `save` key."""
        data = dict(top or {})
        if cfg:
            data["save"] = cfg
        write(self.w / save.CONFIG, json.dumps(data) + "\n")
        if commit:
            git(self.w, "add", "-A")
            git(self.w, "commit", "-q", "--allow-empty", "-m", "config")

    def commit(self, msg, *paths, d=None, content=None):
        d = d or self.w
        for p in paths:
            if content is not None:
                write(d / p, content)
            elif not (d / p).exists():
                write(d / p, msg + "\n")
            else:
                write(d / p, (d / p).read_text() + msg + "\n")
        git(d, "add", "-A")
        git(d, "commit", "-qm", msg)

    def other_push(self, msg, *paths, content=None):
        # Nothing to pull while other is at the remote's main.
        if commit_at(self.other, self.other / ".git", "HEAD") != self.remote():
            git(self.other, "pull", "-q", "--no-rebase", "origin", "main")
        self.commit(msg, *paths, d=self.other, content=content)
        git(self.other, "push", "-q", "origin", "HEAD:main")

    def save(self, *args, env=None, cwd=None, launcher=False):
        """save in the wiki (or cwd): save.main in-process; launcher:
        through cli, so --e2e runs the call form."""
        env, cwd = dict(self.env, **(env or {})), cwd or self.w
        if launcher:
            return self.cli("save", *args, cwd=cwd, env=env, launcher="e2e")
        return call_main(save.main, ["--plugin", PLUGIN_BASH] + list(args), cwd=cwd, env=env)

    def remote(self, ref="main"):
        return commit_at(self.bare, self.bare, "refs/heads/" + ref)

    def head(self):
        return commit_at(self.w, self.w / ".git", "HEAD")

    def short(self, ref="HEAD"):
        """ref's commit as save prints it (`git rev-parse --short`): seven
        digits (core.abbrev, `ident`)."""
        return commit_at(self.w, self.w / ".git", ref)[:7]

    def gh_log(self):
        return [json.loads(ln) for ln in self.log.read_text().splitlines()] if self.log.exists() else []

    def gh_calls(self):
        return [c["args"] for c in self.gh_log()]


@pytest.fixture(scope="module")
def built(tmp_path_factory, cli, fakebin):
    """fresh(url) -> the folder `cur`, holding a new copy of the wiki pinned
    to url (None: its bare remote). Each kind is built once, in `cur`, then
    moved aside as the template. fresh(url, kind, prepare): that wiki after
    prepare(wiki), as a kind of its own (kind: a hashable name)."""
    base = tmp_path_factory.mktemp("save")
    cur, done, gone = base / "cur", {}, itertools.count()

    def fresh(url, kind=None, prepare=None):
        if cur.exists():
            # Out of the way, not deleted: a rename is one call, a
            # removal one per file (pytest removes the base folder later).
            os.rename(str(cur), str(base / ("old%d" % next(gone))))
        key = (url, kind)
        if key not in done:
            if prepare:
                prepare(Wiki(fresh(url), cli, fakebin, url=url, build=False))
            else:
                cur.mkdir()
                Wiki(cur, cli, fakebin, url=url)
            done[key] = base / ("template%d" % len(done))
            os.rename(str(cur), str(done[key]))
        shutil.copytree(str(done[key]), str(cur), symlinks=True)
        return cur
    return fresh


@pytest.fixture
def wk(built, cli, fakebin):
    return Wiki(built(None), cli, fakebin, build=False)


class GhWiki(Wiki):
    """A wiki pinned to github.com: save.py runs in-process (also with
    --e2e), its git traffic sent to the bare repository by patching
    save.transport; gh is the fake."""

    def __init__(self, t, cli, fakebin, monkeypatch, build=True):
        super().__init__(t, cli, fakebin, url=GH_URL, build=build)
        bare = file_url(self.bare)
        monkeypatch.setattr(save, "transport", lambda u: bare if u == GH_URL else u)

    def save(self, *args, env=None, cwd=None, launcher=False):
        # The patched transport works in-process only.
        assert not launcher
        return super().save(*args, env=env, cwd=cwd)


@pytest.fixture
def ghw(built, cli, fakebin, monkeypatch):
    return GhWiki(built(GH_URL), cli, fakebin, monkeypatch, build=False)


@pytest.fixture
def calls(monkeypatch):
    """The git argv of each call save.py makes in-process, without the -c
    options; clear it before the save to count."""
    seen = []
    real = save.Git.argv

    def argv(self, *args):
        seen.append(args)
        return real(self, *args)
    monkeypatch.setattr(save.Git, "argv", argv)
    return seen


def counted(w, calls, *args, env=None, cwd=None):
    """w.save in-process; its result and the git calls of this save only."""
    calls.clear()
    r = w.save(*args, env=env, cwd=cwd)
    return r, list(calls)


def check(got, n):
    # No call twice with the same arguments.
    dups = sorted({c for c in got if got.count(c) > 1})
    assert dups == [], dups
    assert len(got) == n, "\n".join(" ".join(c) for c in got)


def names(got):
    return [c[0] for c in got]


# save.py's first git call (then its HEAD part), as Git() makes it.
START = ("rev-parse", "--show-toplevel", "--git-path", "MERGE_HEAD", "--git-path", "FETCH_HEAD")


def conflict_style(w, style):
    """merge.conflictStyle in the wiki's own config (merge, diff3, zdiff3):
    a case reading exact markers sets it, so a global setting can't change them."""
    git(w.w, "config", "merge.conflictStyle", style)


def stub_git(run=None, blob=None, root=None):
    """Stands in for save.Git where a function is tested on its own: run(args,
    input) -> (exit code, stdout, stderr), blob(spec) -> bytes or None."""
    def _run(*args, input=b""):
        rc, o, e = run(args, input)
        return subprocess.CompletedProcess(args, rc, o, e)
    return types.SimpleNamespace(run=_run, blob=blob, root=root, env={})


def fake_run(monkeypatch, want, fake):
    """save's git calls whose arguments start with want answer fake(real result)."""
    real = save.Git.run

    def run(self, *args, input=b""):
        r = real(self, *args, input=input)
        return fake(r) if args[:len(want)] == want else r
    monkeypatch.setattr(save.Git, "run", run)


def so(r):
    return norm(r.out)


def se(r):
    return norm(r.err)


def refused(r, reason):
    assert r.rc == 1, r
    first = se(r).split("\n")[0]
    assert first.startswith("save: refused: " + reason), se(r)
    assert so(r) == "", r


# The save call save prints: the context's {wiki} line, the root as the
# call form names it.
PY = "py -3" if IS_WIN else "python3"
CALL = "%s -I -S -X utf8 '@PLUGIN@/scripts/wiki.py' save" % PY


def call_in(wk, fn, *args):
    here = os.getcwd()
    os.chdir(wk.w)
    try:
        return fn(*args)
    finally:
        os.chdir(here)
