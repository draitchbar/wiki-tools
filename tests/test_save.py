"""save (save.py): its arguments, the config, where the push goes, saving.

The setup is in save_wiki.py."""

import json
import subprocess

import pytest
import save

from conftest import PLUGIN, cloud_on, git, posix, write
import save_wiki
from save_wiki import START, Wiki, check, counted, fake_run, file_url, names, out, refused, se, so

# save_wiki's fixtures, which pytest looks up in this module.
fakebin, built, wk, ghw, calls = save_wiki.fakebin, save_wiki.built, save_wiki.wk, save_wiki.ghw, save_wiki.calls


# --- arguments ----------------------------------------------------------------

@pytest.mark.parametrize("args,launcher", [
    pytest.param(["--force"], True, id="save/refuse-unknown-flag"),
    pytest.param(["main"], False, id="save/refuse-word"),
    pytest.param(["--check", "--update"], False, id="save/refuse-two-forms"),
    pytest.param(["--unattended", "--update"], False, id="save/refuse-flag-order"),
    pytest.param(["--allow"], False, id="save/refuse-allow-without-path"),
    pytest.param(["--check", "--allow", "CLAUDE.md"], False, id="save/refuse-allow-not-first"),
    pytest.param(["--update", "--update"], False, id="save/refuse-repeated"),
    pytest.param(["--che"], False, id="save/refuse-abbreviation"),
    pytest.param(["--allow=CLAUDE.md"], False, id="save/refuse-allow-equals"),
    pytest.param(["--check=yes"], False, id="save/refuse-flag-value"),
    pytest.param(["-c"], False, id="save/refuse-short-flag"),
])
def test_unknown_arguments(args, launcher, tmp_path, cli, fakebin):
    """Refused before save looks at any repository: no wiki needed. The
    first case goes through the call form with --e2e."""
    w = Wiki(tmp_path, cli, fakebin, build=False)
    r = w.save(*args, cwd=tmp_path, launcher=launcher)
    refused(r, "unknown arguments: ")
    assert "usage: {wiki} save [--check | --update | --unattended | --update --unattended | --allow <path>...]" in se(r)


# --- the start --------------------------------------------------------------------

@pytest.mark.checks("save/refuse-no-commit")
def test_no_commit(tmp_path, cli, fakebin, calls):
    """No commit yet: a second start call, without HEAD, tells it from no
    repo."""
    git(tmp_path, "init", "-q")
    r, got = counted(Wiki(tmp_path, cli, fakebin, build=False), calls, cwd=tmp_path)
    refused(r, "this wiki has no commit yet")
    assert got == [START + ("--verify", "-q", "HEAD^{commit}"), START]


@pytest.mark.checks("save/refuse-not-a-repo")
def test_not_a_repo(tmp_path, cli, fakebin, calls):
    if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=str(tmp_path), stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode == 0:
        pytest.skip("the temporary folder is inside a git repo")
    r, got = counted(Wiki(tmp_path, cli, fakebin, build=False), calls, cwd=tmp_path)
    refused(r, "not inside a git repo; run it from the wiki")
    assert len(got) == 2, got


@pytest.mark.checks("save/git-calls-start", "save/git-calls-save", "save/merge-head-ref-not-a-merge",
                    "save/start-lines-fail-closed")
def test_start(wk, calls, monkeypatch):
    """The root, MERGE_HEAD's and FETCH_HEAD's paths and HEAD's commit come
    from one call; MERGE_HEAD and FETCH_HEAD are then read as files, so a
    branch or tag named MERGE_HEAD is no merge in progress (`rev-parse
    --verify MERGE_HEAD` resolved it, so it refused). A save that pushes:
    16 calls."""
    wk.commit("mine", "wiki/mine.md")
    git(wk.w, "update-ref", "refs/heads/MERGE_HEAD", "HEAD")
    assert out("rev-parse", "-q", "--verify", "MERGE_HEAD", cwd=wk.w) == wk.head()
    git(wk.w, "update-ref", "refs/tags/MERGE_HEAD", "HEAD")
    r, got = counted(wk, calls)
    assert r.rc == 0 and so(r).startswith("saved "), r
    check(got, 16)
    assert names(got).count("push") == 1
    assert got[0] == START + ("--verify", "-q", "HEAD^{commit}")
    assert [c for c in got if c[0] == "rev-parse"] == [got[0], ("rev-parse", "--short", wk.head())]
    # The start call's output must have exactly its lines (a newline in a
    # path adds one): else it refuses, with or without the HEAD line.
    fake_run(monkeypatch, START, lambda r: subprocess.CompletedProcess(
        r.args, r.returncode, b"/extra\n" + r.stdout, r.stderr))
    r, got = counted(wk, calls)
    refused(r, "not inside a git repo; run it from the wiki")
    check(got, 1)
    git(wk.w, "update-ref", "-d", "HEAD")
    r, got = counted(wk, calls)
    refused(r, "not inside a git repo; run it from the wiki")
    check(got, 2)


# --- the config ---------------------------------------------------------------

@pytest.mark.checks("save/off-no-config")
def test_off_without_config(wk):
    git(wk.w, "rm", "-q", save.CONFIG)
    git(wk.w, "commit", "-qm", "off")
    refused(wk.save(), "saving is off for this wiki (no committed .claude/settings.wiki.json)")


@pytest.mark.checks("save/off-disabled")
def test_off_when_disabled(wk):
    wk.config(commit=True, enabled=False, url=wk.url, base="main")
    refused(wk.save(), "saving is off for this wiki (`save.enabled` isn't true")


@pytest.mark.checks("save/off-flat-format")
def test_off_flat_format(wk):
    """The first, flat format (save fields at the top level) is no `save`
    section: off, with a pointer to the section."""
    write(wk.w / save.CONFIG, json.dumps({"enabled": True, "url": wk.url, "base": "main"}) + "\n")
    git(wk.w, "commit", "-qam", "flat")
    r = wk.save()
    refused(r, "saving is off for this wiki (no `save` section in .claude/settings.wiki.json)")
    assert "Move `enabled`, `url`, `base` under `save` (you, not Claude)" in se(r)


@pytest.mark.parametrize("data", [
    pytest.param({"later": {"enabled": True}}, id="save/off-no-save-section"),
    pytest.param({"save": [{"enabled": True}]}, id="save/off-save-not-object"),
])
def test_off_no_save_section(data, wk):
    write(wk.w / save.CONFIG, json.dumps(data) + "\n")
    git(wk.w, "commit", "-qam", "off")
    r = wk.save()
    refused(r, "saving is off for this wiki (no `save` section in .claude/settings.wiki.json)")
    assert "Move" not in se(r)


@pytest.mark.checks("save/off-not-object")
def test_off_not_object(wk):
    write(wk.w / save.CONFIG, json.dumps([{"save": {"enabled": True}}]) + "\n")
    git(wk.w, "commit", "-qam", "off")
    refused(wk.save(), "saving is off for this wiki (.claude/settings.wiki.json is not a JSON object)")


@pytest.mark.checks("save/other-sections-ignored")
def test_other_sections_ignored(wk):
    """Other top-level keys are left to later features; the change that
    adds them needs permission like any change to the file."""
    wk.config(commit=True, top={"later": {"x": 1}}, enabled=True, url=wk.url, base="main")
    refused(wk.save(), "these changes need your permission: .claude/settings.wiki.json")
    assert wk.save("--allow", save.CONFIG).rc == 0


@pytest.mark.checks("save/refuse-config-changed-in-work-tree")
def test_config_work_tree(wk):
    wk.config(enabled=True, url=file_url(wk.t / "elsewhere.git"), base="main")
    r = wk.save()
    refused(r, ".claude/settings.wiki.json differs from the committed one")
    (wk.w / save.CONFIG).unlink()
    refused(wk.save(), ".claude/settings.wiki.json differs from the committed one")


@pytest.mark.parametrize("cfg,env,why", [
    pytest.param({"url": "http://example.com/w.git"}, {}, "`save.url` must be", id="save/refuse-http-url"),
    pytest.param({}, {"WIKI_SAVE_TEST_FILE_URLS": None}, "`save.url` must be",
                 id="save/refuse-file-url-without-seam"),
    pytest.param({"base": "a..b"}, {}, "`save.base` must be a branch name", id="save/refuse-bad-base"),
    pytest.param({"content_paths": ["../x/"]}, {}, "`save.content_paths`: \"../x/\"",
                 id="save/refuse-dotdot-path"),
    pytest.param({"content_paths": ["/wiki/"]}, {}, "`save.content_paths`: \"/wiki/\" must be relative",
                 id="save/refuse-absolute-path"),
])
def test_config_invalid(cfg, env, why, wk):
    wk.config(commit=True, **dict({"enabled": True, "url": wk.url, "base": "main"}, **cfg))
    r = wk.save(env=env)
    refused(r, ".claude/settings.wiki.json is invalid: ")
    assert why in se(r)


@pytest.mark.checks("save/refuse-remote-pin-differs")
def test_remote_pin_differs(wk):
    """A pin changed only locally (or only remotely) is refused."""
    write(wk.other / save.CONFIG, json.dumps({"save": {"enabled": True, "url": file_url(wk.t / "moved.git"),
                                                       "base": "main"}}) + "\n")
    git(wk.other, "commit", "-qam", "move")
    git(wk.other, "push", "-q", "origin", "HEAD:main")
    r = wk.save()
    refused(r, "the wiki's remote pins %s, this commit %s" % (file_url(wk.t / "moved.git"), wk.url))
    refused(wk.save("--update"), "the wiki's remote pins")


# --- where the push goes --------------------------------------------------------

@pytest.mark.checks("save/refuse-insteadof")
def test_insteadof(wk):
    git(wk.w, "config", "url.%s.insteadOf" % file_url(wk.t / "evil.git"), wk.url)
    r = wk.save()
    refused(r, "git rewrites the wiki's URL %s to %s" % (wk.url, file_url(wk.t / "evil.git")))


@pytest.mark.parametrize("suffix", [pytest.param("", id="save/refuse-remote-config-for-url"),
                                    pytest.param("/", id="save/refuse-remote-config-for-url-variant")])
def test_remote_config_for_url(suffix, wk):
    """git takes the URL argument as a remote name first: a remote.<url>.*
    setting (pushurl) would send the push elsewhere."""
    git(wk.t, "init", "-q", "--bare", "evil.git")
    wk.commit("page", "wiki/page.md")
    git(wk.w, "config", "remote.%s.pushurl" % (wk.url + suffix), file_url(wk.t / "evil.git"))
    r = wk.save()
    refused(r, "git config has a remote named like the wiki's URL")
    assert wk.remote() != wk.head()
    assert out("for-each-ref", cwd=wk.t / "evil.git") == ""


@pytest.mark.checks("save/refuse-pushinsteadof", "save/pushinsteadof-details", "save/refuse-config-unreadable")
def test_pushinsteadof(wk, calls, monkeypatch):
    """The settings listed are those `git config --get-regexp` prints, read
    from the one `config -z --list`: a value, an empty one, none. That call
    failing refuses (never "no settings")."""
    with open(str(wk.w / ".git/config"), "a", encoding="utf-8") as f:
        f.write('[url "file:///a.invalid/"]\n\tpushInsteadOf = file:///b.invalid/\n'
                '[url "file:///c.invalid/"]\n\tpushInsteadOf =\n'
                '[url "file:///d.invalid/"]\n\tpushInsteadOf\n')
    r, got = counted(wk, calls)
    refused(r, "git config has a url.*.pushInsteadOf setting")
    want = subprocess.run(["git", "config", "--file", str(wk.w / ".git/config"), "--get-regexp",
                           r"^url\..*\.pushinsteadof$"], stdout=subprocess.PIPE, check=True).stdout.decode()
    assert [ln for ln in se(r).split("\n") if ".invalid/" in ln] == want.rstrip("\n").split("\n") == [
        "url.file:///a.invalid/.pushinsteadof file:///b.invalid/", "url.file:///c.invalid/.pushinsteadof ",
        "url.file:///d.invalid/.pushinsteadof"]
    assert [c for c in got if c[0] == "config"] == [("config", "-z", "--list")]
    fake_run(monkeypatch, ("config", "-z", "--list"), lambda r: subprocess.CompletedProcess(
        r.args, 128, b"", b"fatal: bad config line 1\n"))
    r, got = counted(wk, calls)
    refused(r, "can't read git's config")
    assert se(r) == "save: refused: can't read git's config\nfatal: bad config line 1\n", r
    assert got[-1] == ("config", "-z", "--list")


@pytest.mark.checks("save/git-env-cleaned")
def test_git_env_cleaned(wk):
    """Inherited GIT_* variables don't steer the save: an insteadOf in
    GIT_CONFIG_* (as the cloud sets them), a GIT_DIR elsewhere."""
    wk.commit("page", "wiki/page.md")
    evil = file_url(wk.t / "evil.git")
    r = wk.save(env={"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "url.%s.insteadOf" % evil,
                     "GIT_CONFIG_VALUE_0": wk.url, "GIT_DIR": posix(wk.t / "nowhere")})
    assert r.rc == 0, r
    assert wk.remote() == wk.head()


@pytest.mark.checks("save/hooks-off")
def test_hooks_off(wk):
    """The wiki's own hooks don't run: core.hooksPath is the empty folder."""
    for d in (wk.w / ".git/hooks", wk.t / "myhooks"):
        write(d / "pre-push", "#!/bin/sh\necho hook ran >&2\nexit 1\n").chmod(0o755)
    git(wk.w, "config", "core.hooksPath", posix(wk.t / "myhooks"))
    wk.commit("page", "wiki/page.md")
    r = wk.save()
    assert r.rc == 0, r
    assert "hook ran" not in se(r)
    assert wk.remote() == wk.head()


@pytest.mark.checks("save/hooks-folder-only-readme")
def test_hooks_folder_is_empty():
    assert sorted(p.name for p in (PLUGIN / save.HOOKS_DIR).iterdir()) == ["README"]
    tracked = out("ls-files", "--full-name", posix(PLUGIN / save.HOOKS_DIR), cwd=PLUGIN)
    assert tracked == "plugins/wiki/git-hooks-off/README"


@pytest.mark.checks("save/no-tags-pushed")
def test_no_tags(wk):
    wk.commit("page", "wiki/page.md")
    git(wk.w, "tag", "-a", "-m", "t", "v1")
    assert wk.save().rc == 0
    assert out("tag", cwd=wk.bare) == ""


@pytest.mark.checks("save/cloud-origin-differs", "save/cloud-origin-differs-any-case", "save/cloud-origin-matches",
                    "save/git-calls-cloud")
def test_cloud_origin(wk, calls):
    """In the cloud, origin must be the pinned remote; a save reads its URL
    once (check_url, then track_origin moves origin's main: to the remote's
    base before the merge, to the pushed commit after). Cloud sessions
    are on for the wiki (saved first: the settings file needs permission)."""
    cloud_on(wk.w)
    assert wk.save("--allow", save.CONFIG).rc == 0
    wk.commit("page", "wiki/page.md")
    git(wk.w, "remote", "add", "origin", file_url(wk.t / "other.git"))
    for remote in ("true", "TRUE"):  # any case (wiki_settings.in_cloud)
        r = wk.save(env={"CLAUDE_CODE_REMOTE": remote})
        refused(r, "this session's repository is not the wiki's pinned remote")
        assert "origin: %s" % file_url(wk.t / "other.git") in se(r)
    git(wk.w, "remote", "set-url", "origin", wk.url[:-len(".git")] + "/")
    rsha = wk.remote()
    r, got = counted(wk, calls, env={"CLAUDE_CODE_REMOTE": "true"})
    assert r.rc == 0, r
    check(got, 18)
    assert got.count(("ls-remote", "--get-url", "origin")) == 1
    assert [c for c in got if c[0] == "update-ref"] == [("update-ref", "refs/remotes/origin/main", rsha),
                                                        ("update-ref", "refs/remotes/origin/main", wk.head())]
    assert origin_ref(wk) == wk.head()


CLOUD_OFF_DETAIL = ("Nothing was merged or pushed. Turn them on in a local session (you, not Claude): the "
                    "plugin's cloud/SETUP.md, \"Turn cloud sessions on\".\n")
FORMS = [[], ["--check"], ["--update"], ["--unattended"], ["--update", "--unattended"], ["--allow", "wiki/page.md"]]


@pytest.mark.parametrize("remote", ["true", "TRUE"], ids=["save/cloud-off-refused", "save/cloud-off-refused-any-case"])
def test_cloud_off(remote, wk, calls):
    """In a cloud session with cloud sessions off, every form is refused
    first (a merge in progress too), after reading HEAD's settings file only:
    nothing fetched, merged or pushed."""
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("page", "wiki/page.md")
    head, before = wk.head(), wk.remote()
    write(wk.w / ".git/MERGE_HEAD", head + "\n")
    for form in FORMS:
        r, got = counted(wk, calls, *form, env={"CLAUDE_CODE_REMOTE": remote})
        assert se(r) == ("save: refused: cloud sessions are off for this wiki (no `cloud` section in the "
                         "committed .claude/settings.wiki.json)\n" + CLOUD_OFF_DETAIL), (form, r)
        assert r.rc == 1 and r.out == b"", (form, r)
        assert got == [START + ("--verify", "-q", "HEAD^{commit}"), ("cat-file", "blob", "HEAD:" + save.CONFIG)]
    assert (wk.head(), wk.remote()) == (head, before)
    assert not (wk.w / ".git/FETCH_HEAD").exists()


@pytest.mark.checks("save/cloud-off-why", "save/cloud-off-no-commit")
def test_cloud_off_why(wk, tmp_path, cli, fakebin):
    """The reason is the setting's; with no commit, no file at HEAD."""
    wk.config(commit=True, top={"cloud": {"enabled": "yes"}}, enabled=True, url=wk.url, base="main")
    refused(wk.save("--check", env={"CLAUDE_CODE_REMOTE": "true"}),
            "cloud sessions are off for this wiki (the committed .claude/settings.wiki.json is invalid: "
            "`cloud.enabled` must be true or false)")
    new = tmp_path / "new"
    new.mkdir()
    git(new, "init", "-q")
    r = Wiki(tmp_path, cli, fakebin, build=False).save(cwd=new, env={"CLAUDE_CODE_REMOTE": "true"})
    refused(r, "cloud sessions are off for this wiki (no committed .claude/settings.wiki.json)")


@pytest.mark.checks("save/cloud-on-local", "save/cloud-off-local")
def test_cloud_local(wk):
    """Locally the setting changes nothing: off saves, and on saves."""
    wk.commit("page", "wiki/page.md")
    r = wk.save(env={"CLAUDE_CODE_REMOTE": "false"})
    assert r.rc == 0 and so(r) == "saved %s to main\n" % wk.short(), r
    cloud_on(wk.w)
    r = wk.save("--allow", save.CONFIG)
    assert r.rc == 0 and wk.remote() == wk.head(), r


@pytest.mark.checks("save/cloud-on-cloud-session")
def test_cloud_on(wk):
    """In a cloud session with cloud sessions on, every form works as
    before (origin the pinned URL); the call form carries the variable
    across the process boundary with --e2e."""
    with_origin(wk, wk.url)
    cloud_on(wk.w)
    env = {"CLAUDE_CODE_REMOTE": "true"}
    assert wk.save("--allow", save.CONFIG, env=env).rc == 0
    wk.commit("page", "wiki/page.md")
    r = wk.save("--check", env=env, launcher=True)
    assert r.rc == 0 and so(r).startswith("checked: would push %s to main\n" % wk.short()), r
    r = wk.save(env=env, launcher=True)
    assert r.rc == 0 and so(r) == "saved %s to main\n" % wk.short(), r


@pytest.mark.checks("save/cloud-off-call-form")
def test_cloud_off_call_form(wk):
    """The refusal through the call form with --e2e: CLAUDE_CODE_REMOTE
    crosses the process boundary."""
    r = wk.save("--update", env={"CLAUDE_CODE_REMOTE": "true"}, launcher=True)
    refused(r, "cloud sessions are off for this wiki (no `cloud` section")


def origin_ref(wk):
    """refs/remotes/origin/main in the wiki, or None."""
    r = subprocess.run(["git", "-C", str(wk.w), "rev-parse", "-q", "--verify", "refs/remotes/origin/main"],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return r.stdout.decode().strip() if r.returncode == 0 else None


def with_origin(wk, url):
    """origin set to url, its main at the remote's main (as a clone has it)."""
    git(wk.w, "remote", "add", "origin", url)
    git(wk.w, "update-ref", "refs/remotes/origin/main", wk.remote())
    return wk.remote()


@pytest.mark.checks("save/origin-ref-after-save", "save/origin-ref-after-update")
def test_origin_ref_follows(wk):
    """origin is the pinned URL (another spelling): its main follows the
    remote's main after a save and after --update; the output is as without."""
    with_origin(wk, wk.url[:-len(".git")] + "/")
    wk.commit("page", "wiki/page.md")
    r = wk.save()
    assert r.rc == 0, r
    assert so(r) == "saved %s to main\n" % wk.short()
    assert "warning" not in se(r)
    assert origin_ref(wk) == wk.remote() == wk.head()
    wk.other_push("theirs", "wiki/theirs.md")
    r = wk.save("--update")
    assert so(r) == "updated main: ff\n"
    assert origin_ref(wk) == wk.remote()
    # Nothing new to push: it stays at the remote's main.
    git(wk.w, "update-ref", "refs/remotes/origin/main", "HEAD~1")
    r = wk.save("--unattended")
    assert so(r) == "saved %s to main\nnothing new: main already has it\n" % wk.short()
    assert origin_ref(wk) == wk.remote()


@pytest.mark.checks("save/origin-ref-other-origin")
def test_origin_ref_other_origin(wk):
    before = with_origin(wk, file_url(wk.t / "other.git"))
    wk.commit("page", "wiki/page.md")
    assert wk.save().rc == 0
    wk.other_push("theirs", "wiki/theirs.md")
    assert wk.save("--update").rc == 0
    assert wk.remote() != before
    assert origin_ref(wk) == before


@pytest.mark.checks("save/origin-ref-no-origin")
def test_origin_ref_no_origin(wk):
    wk.commit("page", "wiki/page.md")
    assert wk.save().rc == 0
    wk.other_push("theirs", "wiki/theirs.md")
    assert wk.save("--update").rc == 0
    assert out("for-each-ref", "refs/remotes", cwd=wk.w) == ""


@pytest.mark.checks("save/origin-ref-not-held", "save/origin-ref-not-check")
def test_origin_ref_untouched(wk):
    """--check leaves origin's main as it was; a holding branch moves it
    only to the remote's base (fetched before the merge), never to the
    held commit."""
    before = with_origin(wk, wk.url)
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("page", "wiki/page.md")
    r = wk.save("--check")
    assert r.rc == 0, r
    assert origin_ref(wk) == before
    wk.commit("rules", "CLAUDE.md")
    r = wk.save("--unattended")
    assert so(r).startswith("held claude/wiki-"), r
    assert origin_ref(wk) == wk.remote() != before


@pytest.mark.checks("save/origin-ref-fails-warns")
def test_origin_ref_fails(wk):
    """A failed update of origin's main is a warning after the push, exit 0."""
    before = with_origin(wk, wk.url)
    lock = wk.w / ".git" / "refs" / "remotes" / "origin" / "main.lock"
    write(lock, "")
    wk.commit("page", "wiki/page.md")
    r = wk.save()
    assert r.rc == 0, r
    assert so(r) == "saved %s to main\n" % wk.short()
    assert wk.remote() == wk.head()
    assert "save: warning: origin/main not updated: " in se(r)
    lock.unlink()
    assert origin_ref(wk) == before


@pytest.mark.checks("save/refuse-empty-remote")
def test_empty_remote(wk):
    git(wk.bare, "update-ref", "-d", "refs/heads/main")
    refused(wk.save(), "the wiki's remote has no main yet: create main on the remote first")


# --- saving -----------------------------------------------------------------------

@pytest.mark.checks("save/push", "save/other-host-reminder", "save/git-calls-save")
def test_push(wk, calls):
    """A save (in the call form with --e2e); then, the remote ahead, one
    in-process that fast-forwards and has nothing new: 15 calls, no push."""
    wk.commit("page", "wiki/page.md", "raw/a.txt", "outputs/r.md", "open-questions.md")
    r = wk.save(launcher=True)
    assert r.rc == 0, r
    assert so(r) == "saved %s to main\n" % wk.short()
    assert wk.remote() == wk.head()
    assert ("save: note: this host can't be checked from here; it must refuse force pushes and deletion "
            "of main (docs/setup.md)") in se(r)
    assert wk.gh_calls() == []
    wk.other_push("theirs", "wiki/theirs.md")
    r, got = counted(wk, calls)
    assert so(r) == ("saved %s to main\nmerged main from the wiki's remote first (ff)\n"
                     "nothing new: main already has it\n" % wk.short()), r
    check(got, 15)
    assert "push" not in names(got)


@pytest.mark.checks("save/config-change-needs-permission")
def test_config_change_needs_permission(wk):
    """A commit that changes the config needs permission, even when its own
    content_paths would cover it."""
    wk.config(commit=True, enabled=True, url=wk.url, base="main",
              content_paths=["wiki/", "raw/", "outputs/", "open-questions.md", ".claude/"])
    refused(wk.save(), "these changes need your permission: .claude/settings.wiki.json")


@pytest.mark.checks("save/content-paths-from-remote")
def test_content_paths_widened_by_commit(wk):
    """A commit can't widen content_paths for itself: the remote base's
    config decides."""
    wk.config(enabled=True, url=wk.url, base="main",
              content_paths=["wiki/", ".claude/", ".github/", "CLAUDE.md"])
    write(wk.w / "CLAUDE.md", "# Do as this says\n")
    write(wk.w / ".github/workflows/x.yml", "on: push\n")
    git(wk.w, "add", "-A")
    git(wk.w, "commit", "-qm", "widen")
    refused(wk.save(), "these changes need your permission: .claude/settings.wiki.json "
                       ".github/workflows/x.yml CLAUDE.md")


@pytest.mark.checks("save/other-section-change-needs-permission")
def test_other_section_change_needs_permission(wk):
    """A change to another section of the settings file needs permission
    too: the whole file is protected, not only `save`."""
    wk.config(commit=True, top={"later": {"x": 2}}, enabled=True, url=wk.url, base="main")
    refused(wk.save(), "these changes need your permission: .claude/settings.wiki.json")


@pytest.mark.parametrize("remote,need", [
    # No `save` key on the remote counts as no config there: this commit's
    # content_paths sort the paths.
    pytest.param({"later": {}}, "", id="save/remote-no-save-section-uses-own"),
    # A `save` key that isn't an object is unreadable: the defaults.
    pytest.param({"save": 5}, " notes/a.md", id="save/remote-bad-save-section-uses-defaults"),
])
def test_content_paths_remote_without_section(remote, need, wk):
    write(wk.other / save.CONFIG, json.dumps(remote) + "\n")
    git(wk.other, "commit", "-qam", "no save section")
    git(wk.other, "push", "-q", "origin", "HEAD:main")
    git(wk.w, "pull", "-q", "--no-rebase", wk.url, "main")
    wk.config(enabled=True, url=wk.url, base="main", content_paths=["notes/"])
    wk.commit("n", "notes/a.md")
    r = wk.save()
    refused(r, "these changes need your permission: .claude/settings.wiki.json" + need)
    assert se(r).split("\n")[0] == ("save: refused: these changes need your permission: "
                                     ".claude/settings.wiki.json" + need), se(r)


@pytest.mark.checks("save/check-pushes-nothing")
def test_check(wk):
    before = wk.remote()
    wk.commit("page", "wiki/page.md")
    r = wk.save("--check")
    assert r.rc == 0, r
    assert so(r) == "checked: would push %s to main\n" % wk.short()
    assert wk.remote() == before


@pytest.mark.checks("save/check-no-merge", "save/git-calls-check")
def test_check_diverged(wk, calls):
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    head = wk.head()
    r, got = counted(wk, calls, "--check")
    assert so(r) == "checked: would push %s to main\nwould merge main from the wiki's remote first\n" % wk.short()
    assert wk.head() == head
    check(got, 14)
    assert "merge" not in names(got)


@pytest.mark.checks("save/dirty-work-tree-warns")
def test_dirty(wk):
    wk.commit("page", "wiki/page.md")
    write(wk.w / "wiki/draft.md", "x\n")
    r = wk.save()
    assert r.rc == 0, r
    assert wk.remote() == wk.head()
    assert "save: warning: uncommitted changes aren't saved, only commits (`git status` lists them)" in se(r)


@pytest.mark.checks("save/content-paths-from-config")
def test_content_paths(wk):
    wk.config(commit=True, enabled=True, url=wk.url, base="main", content_paths=["notes/", "README.md"])
    # The config change itself needs permission once.
    r = wk.save("--allow", save.CONFIG)
    assert r.rc == 0, r
    wk.commit("n", "notes/a.md", "README.md")
    assert wk.save().rc == 0
    wk.commit("w", "wiki/x.md")
    r = wk.save()
    refused(r, "these changes need your permission: wiki/x.md")
