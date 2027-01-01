"""sync-status's `unsaved:` line (issue #168): local commits not yet in
refs/remotes/origin/<base> that change paths needing the user's
permission, seen at the session start. In-process on the core functions
(sync_status.unsaved_line and its parts), one case set through
sync_status.main for the line's place; a local bare repository is the
remote (WIKI_SAVE_TEST_FILE_URLS=1), conftest.git's date= fixes the
commit dates. Never the network: sync-status never fetches.

The wiki and its remote are built once per module and copied for each test
(`fresh`, as save_wiki's `built`), always to the same folder: the committed
pin and the origin name it."""

import itertools
import json
import os
import subprocess

import pytest
from wikiplugin.save import save
from wikiplugin.shared import wiki_settings
from wikiplugin.sources import sync_status

from conftest import IS_WIN, NO_MAINTENANCE, PLUGIN_BASH, call_main, copytree, git, posix, write
from save_wiki import Wiki, append, commit_at, fakebin, file_url  # noqa: F401

D1, D2, D3 = "2026-03-04T10:00:00", "2026-04-01T10:00:00", "2026-05-01T10:00:00"
TAIL = "; /wiki:save shows them and asks"


def line(n, paths, oldest):
    return "unsaved: %d local commit(s) change paths that need your permission: %s (oldest %s)%s" % (
        n, paths, oldest, TAIL)


def sha(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd)] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=True).stdout.decode().strip()


def origin_main(wk):
    return commit_at(wk.top, wk.top / ".git", "refs/remotes/origin/main")


class W:
    """A wiki at top (or at top/sub) with saving on, pinned to a local bare
    repository that is also its origin; refs/remotes/origin/main at the
    first commit."""

    def __init__(self, t, sub="", build=True):
        """build=False: t already holds a copy of a W built with this sub."""
        self.t, self.bare, self.top = t, t / "remote.git", t / "wiki"
        self.w = self.top / sub if sub else self.top
        self.url = file_url(self.bare)
        if build:
            self.build()

    def build(self):
        t = self.t
        git(t, "init", "-q", "--template=", "--bare", "remote.git")
        append(self.bare / "config", NO_MAINTENANCE)
        git(t, "init", "-q", "wiki")
        Wiki.ident(self.top)
        write(self.w / "CLAUDE.md", "# Test wiki\n")
        write(self.w / "wiki/index.md", "# Index\n")
        self.config(enabled=True, url=self.url, base="main")
        self.commit("init", date=D1)
        git(self.top, "push", "-q", posix(self.bare), "HEAD:refs/heads/main")
        git(self.top, "remote", "add", "origin", self.url)
        git(self.top, "update-ref", "refs/remotes/origin/main", "HEAD")

    def config(self, **sec):
        write(self.w / save.CONFIG, json.dumps({"save": sec}) + "\n")

    def commit(self, msg, *paths, date=D2):
        for p in paths:
            f = self.w / p
            write(f, (f.read_text(encoding="utf-8", errors="surrogateescape") if f.exists() else "") + msg + "\n")
        git(self.top, "add", "-A")
        git(self.top, "commit", "-q", "--allow-empty", "-m", msg, date=date)

    def line(self):
        return sync_status.unsaved_line(str(self.w))


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    """fresh() -> the folder `cur`, holding a new copy of the W built once."""
    base = tmp_path_factory.mktemp("unsaved")
    cur, template, gone = base / "cur", base / "template", itertools.count()
    cur.mkdir()
    W(cur)
    os.rename(cur, template)

    def _fresh():
        if cur.exists():  # moved, not deleted: one call, not one per file
            os.rename(cur, base / ("old%d" % next(gone)))
        return copytree(template, cur)
    return _fresh


@pytest.fixture
def wk(fresh, monkeypatch):
    monkeypatch.setenv("WIKI_SAVE_TEST_FILE_URLS", "1")
    return W(fresh(), build=False)


K = ".claude/sources/instances/k.md"


@pytest.mark.checks("sync-status/unsaved-line")
def test_one_commit(wk):
    wk.commit("instance", K, date=D2)
    assert wk.line() == line(1, K, "2026-04-01")


@pytest.mark.checks("sync-status/unsaved-oldest")
def test_oldest_by_date(wk):
    """Two commits, the later one dated earlier: the oldest is by date,
    not by order."""
    wk.commit("one", K, date=D3)
    wk.commit("two", ".claude/sources/instances/j.md", date=D2)
    wk.commit("content", "wiki/page.md", date=D1)  # not counted: content only
    assert wk.line() == line(2, ".claude/sources/instances/j.md " + K, "2026-04-01")


@pytest.mark.checks("sync-status/unsaved-five")
def test_five_paths():
    perm = [".claude/p%d.md" % i for i in range(1, 8)]
    assert sync_status.unsaved_text(1, perm, "2026-04-01") == line(1, " ".join(perm[:5]) + " and 2 more", "2026-04-01")


@pytest.mark.checks("sync-status/unsaved-long-path")
def test_long_path_cut():
    p = ".claude/" + "/".join(c * 100 for c in "def") + ".md"
    assert sync_status.unsaved_text(1, [p], "2026-04-01") == line(1, p[:199] + "\u2026", "2026-04-01")


@pytest.mark.checks("sync-status/unsaved-held")
def test_held_commit(wk, fakebin):  # noqa: F811
    """A commit save --unattended put on a holding branch is still not in
    origin/main: the line stays."""
    wk.commit("instance", K)
    r = call_main(save.main, ["--plugin", PLUGIN_BASH, "--unattended"], cwd=wk.w,
                  env={"WIKI_SAVE_TEST_FILE_URLS": "1", "PATH": fakebin})
    assert r.rc == 0 and r.out.startswith(b"held claude/wiki-"), r.merged
    assert origin_main(wk) == commit_at(wk.bare, wk.bare, "refs/heads/main")
    assert wk.line() == line(1, K, "2026-04-01")


def _no_config(wk):
    (wk.w / save.CONFIG).unlink()
    wk.commit("instance", K)


def _off(wk):
    wk.config(enabled=False, url=wk.url, base="main")
    wk.commit("instance", K)


def _invalid(wk):
    wk.config(enabled=True, url=wk.url)
    wk.commit("instance", K)


def _other_origin(wk):
    wk.commit("instance", K)
    git(wk.top, "remote", "set-url", "origin", "https://example.com/other.git")


def _no_origin(wk):
    wk.commit("instance", K)
    ref = origin_main(wk)
    git(wk.top, "remote", "remove", "origin")
    git(wk.top, "update-ref", "refs/remotes/origin/main", ref)


def _no_ref(wk):
    wk.commit("instance", K)
    git(wk.top, "update-ref", "-d", "refs/remotes/origin/main")


def _unrelated(wk):
    wk.commit("instance", K)
    tree = sha(wk.top, "hash-object", "-t", "tree", "-w", "--stdin")
    other = sha(wk.top, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit-tree", tree, "-m", "x")
    git(wk.top, "update-ref", "refs/remotes/origin/main", other)


def _content_only(wk):
    wk.commit("page", "wiki/page.md", "raw/x.md", "open-questions.md")


def _all_in_origin(wk):
    wk.commit("instance", K)
    git(wk.top, "update-ref", "refs/remotes/origin/main", "HEAD")


def _merged_remote(wk):
    """The remote's protected change merged in, then a local content
    commit: only the local side counts."""
    init = commit_at(wk.top, wk.top / ".git", "HEAD")
    git(wk.top, "checkout", "-q", "-b", "side")
    wk.commit("remote's instance", K)
    git(wk.top, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(wk.top, "checkout", "-q", "-B", "main", init)
    wk.commit("page", "wiki/page.md")
    git(wk.top, "merge", "-q", "--no-ff", "-m", "merge", "refs/remotes/origin/main")
    wk.commit("page 2", "wiki/page.md")


def _newline_only(wk):
    wk.commit("nl", ".claude/a\nb.md")


@pytest.mark.parametrize("setup", [
    pytest.param(_no_config, id="sync-status/unsaved-no-config"),
    pytest.param(_off, id="sync-status/unsaved-saving-off"),
    pytest.param(_invalid, id="sync-status/unsaved-invalid-section"),
    pytest.param(_other_origin, id="sync-status/unsaved-other-origin"),
    pytest.param(_no_origin, id="sync-status/unsaved-no-origin"),
    pytest.param(_no_ref, id="sync-status/unsaved-no-ref"),
    pytest.param(_unrelated, id="sync-status/unsaved-no-merge-base"),
    pytest.param(_content_only, id="sync-status/unsaved-content-only"),
    pytest.param(_all_in_origin, id="sync-status/unsaved-all-in-origin"),
    pytest.param(_merged_remote, id="sync-status/unsaved-merged-remote"),
    pytest.param(_newline_only, id="sync-status/unsaved-newline-path",
                 marks=pytest.mark.skipif(IS_WIN, reason="no newline in a Windows file name")),
])
def test_nothing(setup, wk):
    setup(wk)
    assert wk.line() is None


@pytest.mark.checks("sync-status/unsaved-subfolder")
def test_subfolder(tmp_path, monkeypatch):
    """The wiki a folder below the repository's top: nothing (paths are
    top-relative, save reads the top's config)."""
    monkeypatch.setenv("WIKI_SAVE_TEST_FILE_URLS", "1")
    wk = W(tmp_path, sub="sub")
    wk.commit("instance", K)
    assert wk.line() is None


@pytest.fixture
def counted(monkeypatch):
    got = []
    real = wiki_settings.git_bytes

    def rec(root, *args, **kw):
        got.append(args)
        return real(root, *args, **kw)
    monkeypatch.setattr(wiki_settings, "git_bytes", rec)
    return got


@pytest.mark.checks("sync-status/unsaved-git-calls")
def test_git_calls(wk, counted):
    """One git call with saving off, two with nothing protected, five for a line."""
    wk.commit("page", "wiki/page.md")
    assert wk.line() is None and len(counted) == 2
    counted.clear()
    wk.commit("instance", K)
    assert wk.line() is not None and len(counted) == 5
    counted.clear()
    wk.config(enabled=False, url=wk.url, base="main")
    wk.commit("off")
    assert wk.line() is None and len(counted) == 1


@pytest.mark.checks("sync-status/unsaved-printable")
def test_control_characters():
    assert sync_status.unsaved_text(1, [".claude/a\tb\u2028c.md"], "2026-04-01") == line(
        1, ".claude/a?b?c.md", "2026-04-01")


@pytest.mark.checks("sync-status/unsaved-helpers")
def test_helpers():
    assert save.printable("a\x00b\x7fc\u200bd\u2028e\u2029f\udc80g\u00e9") == "a?b?c?d?e?f\udc80g\u00e9"
    sha1, sha2 = "1" * 40, "2" * 40
    raw = ":100644 100644 %s %s M\0wiki/a.md\0:000000 120000 %s %s A\0.claude/b\0" % ("0" * 40, sha1, "0" * 40, sha2)
    assert save.parse_raw(raw) == [("100644", "100644", sha1, "wiki/a.md"), ("000000", "120000", sha2, ".claude/b")]
    assert save.parse_raw("") == []
    assert save.is_control("wiki/sub/.Claude/x.md") and not save.is_control("wiki/claude/x.md")


def run_main(wk):
    """main's stdout; --plugin an empty folder outside git (no plugin note)."""
    plugin = wk.t / "plugin"
    plugin.mkdir(exist_ok=True)
    r = call_main(sync_status.main, ["--plugin", posix(plugin)], cwd=wk.w,
                  env={"CLAUDE_PROJECT_DIR": str(wk.w), "WIKI_SAVE_TEST_FILE_URLS": "1"})
    assert r.rc == 0
    return r.out.decode("utf-8", "surrogateescape")


@pytest.mark.checks("sync-status/unsaved-main")
def test_main_placement(wk):
    """The line comes after the sync-status block; a wiki without
    raw/sync-log.md still gets it."""
    wk.commit("instance", K)
    assert run_main(wk) == line(1, K, "2026-04-01") + "\n"
    write(wk.w / "raw/sync-log.md", "last_checked_mail: never\n")
    got = run_main(wk).split("\n")
    assert got[0] == "Wiki sync status (raw/sync-log.md):" and got[-2:] == [line(1, K, "2026-04-01"), ""]


@pytest.mark.checks("sync-status/unsaved-never-fails")
def test_main_never_fails(wk, monkeypatch):
    def boom(root):
        raise RuntimeError("boom")
    monkeypatch.setattr(sync_status, "unsaved_line", boom)
    wk.commit("instance", K)
    assert run_main(wk) == ""


def remote_push(wk, path, msg, date):
    """Another clone pushes a commit changing path to the remote's main."""
    o = wk.t / "other"
    git(wk.t, "clone", "-q", "--template=", posix(wk.bare), "other")
    Wiki.ident(o)
    write(o / path, msg + "\n")
    git(o, "add", "-A")
    git(o, "commit", "-q", "-m", msg, date=date)
    git(o, "push", "-q", "origin", "HEAD:main")


def save_main(wk, fakebin):  # noqa: F811
    return call_main(save.main, ["--plugin", PLUGIN_BASH], cwd=wk.w,
                     env={"WIKI_SAVE_TEST_FILE_URLS": "1", "PATH": fakebin})


@pytest.mark.checks("sync-status/unsaved-after-refused-save")
def test_after_permission_refusal(wk, fakebin):  # noqa: F811
    """A save that merged the remote's protected change, then refused for
    the local one: only the local path and commit count."""
    remote_push(wk, ".claude/settings.json", "remote's protected change", "2026-01-15T10:00:00")
    wk.commit("local instance", K, date=D2)
    r = save_main(wk, fakebin)
    assert r.rc == 1 and b"these changes need your permission: " + K.encode() + b"\n" in r.err, r.merged
    assert wk.line() == line(1, K, "2026-04-01")


@pytest.mark.checks("sync-status/unsaved-after-failed-push")
def test_after_failed_push(wk, fakebin):  # noqa: F811
    """A save that merged the remote's protected change, then whose push
    failed: no line (the local commit is content only). Also the only test
    of save's refusal for a push that fails for another reason than a
    remote that moved."""
    remote_push(wk, ".claude/settings.json", "remote's protected change", "2026-01-15T10:00:00")
    wk.commit("local page", "wiki/page.md", date=D2)
    hook = write(wk.bare / "hooks/pre-receive", "#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    r = save_main(wk, fakebin)
    assert r.rc == 1 and b"the push to " in r.err, r.merged
    assert wk.line() is None


@pytest.mark.checks("sync-status/unsaved-prefix-crlf")
@pytest.mark.parametrize("prefix,want", [(b"\n", True), (b"\r\n", True), (b"sub/\r\n", False), (None, False)])
def test_at_origin_prefix(monkeypatch, prefix, want):
    """The top's empty prefix also as Windows' \\r\\n."""
    url = "https://example.com/wiki.git"
    got = {("rev-parse", "--show-prefix"): prefix, ("ls-remote", "--get-url", "origin"): url.encode() + b"\r\n"}
    monkeypatch.setattr(wiki_settings, "git_bytes", lambda root, *args, **kw: got[args])
    assert sync_status._at_origin("/x", url) is want
