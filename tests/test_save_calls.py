"""save.py's git calls: none repeated in a run, and exactly as many as each
form needs (a git process is slow on Windows, #123). In-process also with
--e2e: the calls are counted through save.Git.argv, which every git call
(run and marked's cat-file) goes through.

The setup is in save_wiki.py."""

import subprocess

import pytest
import save

from conftest import PLUGIN_BASH, call_main, git, write
import save_wiki
from save_wiki import call_in, file_url, out, refused, se, so

# save_wiki's fixtures, which pytest looks up in this module.
fakebin, built, wk = save_wiki.fakebin, save_wiki.built, save_wiki.wk


@pytest.fixture
def calls(monkeypatch):
    """The git argv of each call save.py makes, without the -c options."""
    seen = []
    real = save.Git.argv

    def argv(self, *args):
        seen.append(args)
        return real(self, *args)
    monkeypatch.setattr(save.Git, "argv", argv)
    return seen


def run(wk, calls, *args, env=None, cwd=None):
    """save.main in-process (in the wiki, or cwd); the calls of this run
    only."""
    calls.clear()
    r = call_main(save.main, ["--plugin", PLUGIN_BASH] + list(args), cwd=cwd or wk.w,
                  env=dict(wk.env, **dict({"CLAUDE_CODE_REMOTE": None}, **(env or {}))))
    return r, list(calls)


def check(got, n):
    # No call twice with the same arguments.
    dups = sorted({c for c in got if got.count(c) > 1})
    assert dups == [], dups
    assert len(got) == n, "\n".join(" ".join(c) for c in got)


def names(got):
    return [c[0] for c in got]


@pytest.mark.checks("save/git-calls-save")
def test_save_up_to_date_then_ff(wk, calls):
    wk.commit("mine", "wiki/mine.md")
    r, got = run(wk, calls)
    assert r.rc == 0 and so(r).startswith("saved "), r
    check(got, 16)
    assert names(got).count("push") == 1
    wk.other_push("theirs", "wiki/theirs.md")
    r, got = run(wk, calls)
    assert so(r) == ("saved %s to main\nmerged main from the wiki's remote first (ff)\n"
                     "nothing new: main already has it\n" % wk.short()), r
    check(got, 15)
    assert "push" not in names(got)


@pytest.mark.checks("save/git-calls-merge")
def test_merge(wk, calls):
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    r, got = run(wk, calls)
    assert so(r).endswith("merged main from the wiki's remote first (merge)\n"), r
    check(got, 18)
    assert names(got).count("rev-parse") == 3


@pytest.mark.checks("save/git-calls-check")
def test_check_diverged(wk, calls):
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    r, got = run(wk, calls, "--check")
    assert so(r) == ("checked: would push %s to main\nwould merge main from the wiki's remote "
                     "first\n" % wk.short()), r
    check(got, 14)
    assert "merge" not in names(got)


@pytest.mark.checks("save/git-calls-update")
def test_update(wk, calls):
    wk.other_push("theirs", "wiki/theirs.md")
    r, got = run(wk, calls, "--update")
    assert so(r) == "updated main: ff\n", r
    check(got, 12)


@pytest.mark.checks("save/git-calls-refusal")
def test_permission_refusal(wk, calls):
    wk.commit("ctl", "CLAUDE.md")
    r, got = run(wk, calls)
    refused(r, "these changes need your permission: CLAUDE.md")
    check(got, 14)


@pytest.mark.checks("save/git-calls-cloud")
def test_cloud_origin_read_once(wk, calls):
    git(wk.w, "remote", "add", "origin", file_url(wk.bare))
    git(wk.w, "fetch", "-q", "origin")
    wk.commit("mine", "wiki/mine.md")
    r, got = run(wk, calls, env={"CLAUDE_CODE_REMOTE": "true"})
    assert r.rc == 0, r
    check(got, 17)
    assert got.count(("ls-remote", "--get-url", "origin")) == 1
    assert subprocess.run(["git", "-C", str(wk.w), "rev-parse", "origin/main"], stdout=subprocess.PIPE,
                          check=True).stdout.decode().strip() == wk.head()


START = ("rev-parse", "--show-toplevel", "--git-path", "MERGE_HEAD", "--git-path", "FETCH_HEAD")


@pytest.mark.checks("save/git-calls-start")
def test_start_one_call(wk, calls):
    """The root, MERGE_HEAD's and FETCH_HEAD's paths and HEAD's commit come
    from one call; MERGE_HEAD and FETCH_HEAD are then read as files."""
    wk.commit("mine", "wiki/mine.md")
    r, got = run(wk, calls)
    assert r.rc == 0, r
    assert got[0] == START + ("--verify", "-q", "HEAD^{commit}")
    assert [c for c in got if c[0] == "rev-parse"] == [got[0], ("rev-parse", "--short", wk.head())]


@pytest.mark.checks("save/refuse-no-commit")
def test_no_commit(wk, calls, tmp_path):
    """No commit yet: a second start call, without HEAD, tells it from no
    repo."""
    git(tmp_path, "init", "-q")
    r, got = run(wk, calls, cwd=tmp_path)
    refused(r, "this wiki has no commit yet")
    assert got == [START + ("--verify", "-q", "HEAD^{commit}"), START]


@pytest.mark.checks("save/refuse-not-a-repo")
def test_not_a_repo(wk, calls, tmp_path):
    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=str(tmp_path), stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode == 0:
        pytest.skip("the temporary folder is inside a git repo")
    r, got = run(wk, calls, cwd=tmp_path)
    refused(r, "not inside a git repo; run it from the wiki")
    assert len(got) == 2, got


@pytest.mark.checks("save/refuse-merge-head-not-a-commit")
def test_merge_head_not_a_commit(wk, calls):
    """MERGE_HEAD is checked as a file: one that names no commit (which
    `rev-parse --verify MERGE_HEAD` let through) refuses too."""
    wk.commit("mine", "wiki/mine.md")
    write(wk.w / ".git/MERGE_HEAD", "not a sha\n")
    r, got = run(wk, calls)
    refused(r, "a merge is in progress")
    check(got, 1)


@pytest.mark.checks("save/fetch-head-read")
def test_fetch_head_read(wk, tmp_path):
    """The fetched sha is FETCH_HEAD's first; a FETCH_HEAD that can't be read
    or names no sha refuses."""
    wk.other_push("theirs", "wiki/theirs.md")
    g = call_in(wk, save.Git)
    assert call_in(wk, save.fetch_base, g, wk.url, "main")[0] == wk.remote()
    write(tmp_path / "FETCH_HEAD", "not a sha\t\tbranch 'main'\n")
    for g.fetch_head in (str(tmp_path / "FETCH_HEAD"), str(tmp_path / "none")):
        with pytest.raises(save.Refused, match="^can't fetch main from the wiki's remote$"):
            call_in(wk, save.fetch_base, g, wk.url, "main")


@pytest.mark.checks("save/pushinsteadof-details")
def test_pushinsteadof_details(wk, calls):
    """The settings listed are those `git config --get-regexp` prints, read
    from the one `config -z --list`: a value, an empty one, none."""
    with open(str(wk.w / ".git/config"), "a", encoding="utf-8") as f:
        f.write('[url "file:///a.invalid/"]\n\tpushInsteadOf = file:///b.invalid/\n'
                '[url "file:///c.invalid/"]\n\tpushInsteadOf =\n'
                '[url "file:///d.invalid/"]\n\tpushInsteadOf\n')
    r, got = run(wk, calls)
    refused(r, "git config has a url.*.pushInsteadOf setting")
    want = subprocess.run(["git", "config", "--file", str(wk.w / ".git/config"), "--get-regexp",
                           r"^url\..*\.pushinsteadof$"], stdout=subprocess.PIPE, check=True).stdout.decode()
    assert [ln for ln in se(r).split("\n") if ".invalid/" in ln] == want.rstrip("\n").split("\n") == [
        "url.file:///a.invalid/.pushinsteadof file:///b.invalid/", "url.file:///c.invalid/.pushinsteadof ",
        "url.file:///d.invalid/.pushinsteadof"]
    assert [c for c in got if c[0] == "config"] == [("config", "-z", "--list")]


@pytest.mark.checks("save/merge-head-ref-not-a-merge")
def test_merge_head_ref_not_a_merge(wk, calls):
    """A branch or tag named MERGE_HEAD is no merge in progress: the save
    goes on (`rev-parse --verify MERGE_HEAD` resolved it, so it refused)."""
    wk.commit("mine", "wiki/mine.md")
    git(wk.w, "update-ref", "refs/heads/MERGE_HEAD", "HEAD")
    assert out("rev-parse", "-q", "--verify", "MERGE_HEAD", cwd=wk.w) == wk.head()
    git(wk.w, "update-ref", "refs/tags/MERGE_HEAD", "HEAD")
    r, got = run(wk, calls)
    assert r.rc == 0 and so(r).startswith("saved "), r
    check(got, 16)


def fake_run(monkeypatch, want, fake):
    """save's git calls whose arguments start with want answer fake(real result)."""
    real = save.Git.run

    def run(self, *args, input=b""):
        r = real(self, *args, input=input)
        return fake(r) if args[:len(want)] == want else r
    monkeypatch.setattr(save.Git, "run", run)


@pytest.mark.checks("save/start-lines-fail-closed")
def test_start_lines_fail_closed(wk, calls, monkeypatch):
    """The start call's output must have exactly its lines (a newline in a
    path adds one): else it refuses, with or without the HEAD line."""
    wk.commit("mine", "wiki/mine.md")
    fake_run(monkeypatch, START, lambda r: subprocess.CompletedProcess(
        r.args, r.returncode, b"/extra\n" + r.stdout, r.stderr))
    r, got = run(wk, calls)
    refused(r, "not inside a git repo; run it from the wiki")
    check(got, 1)
    git(wk.w, "update-ref", "-d", "HEAD")
    r, got = run(wk, calls)
    refused(r, "not inside a git repo; run it from the wiki")
    check(got, 2)


@pytest.mark.checks("save/refuse-config-unreadable")
def test_config_list_fails(wk, calls, monkeypatch):
    """`config -z --list` failing refuses (never "no settings")."""
    wk.commit("mine", "wiki/mine.md")
    fake_run(monkeypatch, ("config", "-z", "--list"), lambda r: subprocess.CompletedProcess(
        r.args, 128, b"", b"fatal: bad config line 1\n"))
    r, got = run(wk, calls)
    refused(r, "can't read git's config")
    assert se(r) == "save: refused: can't read git's config\nfatal: bad config line 1\n", r
    assert got[-1] == ("config", "-z", "--list")


@pytest.mark.checks("save/git-calls-config-status-listed")
def test_config_status_listed(wk, calls):
    """When status lists the config, the two diffs decide: a CRLF copy
    under core.autocrlf saves (2 calls more); a staged change refuses."""
    git(wk.w, "config", "core.autocrlf", "true")
    p = wk.w / save.CONFIG
    good = p.read_bytes()
    p.write_bytes(good.replace(b"\n", b"\r\n"))
    write(wk.w / "wiki/mine.md", "mine\n")
    git(wk.w, "add", "wiki/mine.md")
    git(wk.w, "commit", "-qm", "mine")
    r, got = run(wk, calls)
    assert r.rc == 0 and so(r).startswith("saved "), r
    check(got, 18)
    assert [c[:3] for c in got if c[0] in ("status", "diff")][:3] == [
        ("status", "--porcelain", "-z"), ("diff", "--quiet", "--no-ext-diff"),
        ("diff", "--quiet", "--no-ext-diff")]
    git(wk.w, "config", "core.autocrlf", "false")
    wk.config(enabled=True, url=file_url(wk.t / "elsewhere.git"), base="main")
    git(wk.w, "add", save.CONFIG)
    p.write_bytes(good)
    r, got = run(wk, calls)
    refused(r, ".claude/settings.wiki.json differs from the committed one")
    check(got, 5)
