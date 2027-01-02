"""save (save.py): its arguments, the config, where the push goes, saving.

The setup is in save_wiki.py."""

import json
import subprocess
from pathlib import Path

import pytest
from wikiplugin.save import save
from wikiplugin.shared import sourcelib

import save_wiki
from conftest import PLUGIN, cloud_on, git, posix, write
from save_wiki import (
    GH_URL,
    START,
    Wiki,
    call_in,
    check,
    counted,
    fake_run,
    file_url,
    names,
    out,
    refused,
    se,
    so,
    stub_git,
)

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


def config_refusal(tmp_path, data):
    """config_text_refusal of data as JSON."""
    return config_text_refusal(tmp_path, json.dumps(data) + "\n")


def config_text_refusal(tmp_path, text):
    """What load_config says to a committed (and unchanged) settings file
    holding text; test_off_without_config shows a refusal through save."""
    write(tmp_path / save.CONFIG, text)
    g = stub_git(root=str(tmp_path))
    g.out = lambda *args: ""  # git status: nothing changed
    with pytest.raises(save.Refused) as e:
        save.load_config(g, (tmp_path / save.CONFIG).read_bytes())
    return e.value.reason, e.value.details


@pytest.mark.checks("save/off-disabled")
def test_off_when_disabled(tmp_path):
    reason, _ = config_refusal(tmp_path, {"save": {"enabled": False, "url": GH_URL, "base": "main"}})
    assert reason == "saving is off for this wiki (`save.enabled` isn't true in .claude/settings.wiki.json)"


@pytest.mark.checks("save/off-flat-format")
def test_off_flat_format(tmp_path):
    """The first, flat format (save fields at the top level) is no `save`
    section: off, with a pointer to the section."""
    reason, details = config_refusal(tmp_path, {"enabled": True, "url": GH_URL, "base": "main"})
    assert reason == "saving is off for this wiki (no `save` section in .claude/settings.wiki.json)"
    assert details == (("Move `enabled`, `url`, `base` under `save` (you, not Claude): saving reads only that "
                        "section."),)


@pytest.mark.parametrize("data", [
    pytest.param({"later": {"enabled": True}}, id="save/off-no-save-section"),
    pytest.param({"save": [{"enabled": True}]}, id="save/off-save-not-object"),
])
def test_off_no_save_section(data, tmp_path):
    assert config_refusal(tmp_path, data) == (
        "saving is off for this wiki (no `save` section in .claude/settings.wiki.json)", ())


@pytest.mark.checks("save/off-not-object")
def test_off_not_object(tmp_path):
    reason, _ = config_refusal(tmp_path, [{"save": {"enabled": True}}])
    assert reason == "saving is off for this wiki (.claude/settings.wiki.json is not a JSON object)"


@pytest.mark.checks("save/refuse-config-not-json")
def test_config_not_json(tmp_path):
    reason, _ = config_text_refusal(tmp_path, '{"save": ')
    assert reason.startswith(".claude/settings.wiki.json is not valid JSON: ")


@pytest.mark.checks("save/other-sections-ignored", "save/other-section-change-needs-permission")
def test_other_sections_ignored(wk):
    """Other top-level keys are left to later features; the change that
    adds them needs permission: the whole file is protected, not only
    `save`."""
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


@pytest.mark.checks("save/refuse-http-url")
def test_config_invalid(wk):
    wk.config(commit=True, enabled=True, url="http://example.com/w.git", base="main")
    refused(wk.save(), ".claude/settings.wiki.json is invalid: `save.url` must be an https://, ssh:// or "
            "user@host:path URL")


@pytest.mark.parametrize("cfg,why", [
    pytest.param({"url": "file:///x/w.git"}, "`save.url` must be an https://, ssh:// or user@host:path URL",
                 id="save/refuse-file-url-without-seam"),
    pytest.param({"base": "a..b"}, "`save.base` must be a branch name", id="save/refuse-bad-base"),
    pytest.param({"content_paths": ["../x/"]}, "`save.content_paths`: \"../x/\" has an empty, . or .. part",
                 id="save/refuse-dotdot-path"),
    pytest.param({"content_paths": ["/wiki/"]}, "`save.content_paths`: \"/wiki/\" must be relative, with / as "
                 "separator", id="save/refuse-absolute-path"),
])
def test_config_errors(cfg, why, monkeypatch):
    """Each field's error, which test_config_invalid shows as a refusal."""
    monkeypatch.delenv("WIKI_SAVE_TEST_FILE_URLS", raising=False)
    good = {"enabled": True, "url": GH_URL, "base": "main"}
    assert save.validate(good) == ([], [])
    assert save.validate(dict(good, **cfg)) == ([why], [])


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


@pytest.mark.checks("save/refuse-legacy-remote-for-url")
def test_legacy_remote_for_url():
    """A remote git knows but `git config --list` doesn't show: a
    .git/remotes/<url> file, for a URL without a slash. A fake git: Windows
    has no such file name, and newer versions of git may not read it."""
    url, evil = "git@example.com:wiki", "https://evil.example.com/wiki"
    g = stub_git(run=lambda args, input: (0, ("%s\n%s\n" % (url, evil)).encode(), b""))
    g.must = lambda why, *args: ""  # git config: no settings
    g.out = lambda *args: url + "\n"  # ls-remote --get-url: not rewritten
    with pytest.raises(save.Refused) as e:
        save.check_url(g, url)
    assert e.value.reason == ("git has a remote named like the wiki's URL, which could send the push "
                              "elsewhere")
    assert e.value.details == (url, evil)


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


@pytest.mark.checks("save/hooks-off", "save/no-tags-pushed")
def test_hooks_off(wk):
    """The wiki's own hooks don't run (core.hooksPath is the empty folder),
    and its push.followTags pushes no tag."""
    for d in (wk.w / ".git/hooks", wk.t / "myhooks"):
        write(d / "pre-push", "#!/bin/sh\necho hook ran >&2\nexit 1\n").chmod(0o755)
    git(wk.w, "config", "core.hooksPath", posix(wk.t / "myhooks"))
    git(wk.w, "config", "push.followTags", "true")
    wk.commit("page", "wiki/page.md")
    git(wk.w, "tag", "-a", "-m", "t", "v1")
    r = wk.save()
    assert r.rc == 0, r
    assert "hook ran" not in se(r)
    assert wk.remote() == wk.head()
    assert out("tag", cwd=wk.bare) == ""


@pytest.mark.checks("save/hooks-folder-only-readme")
def test_hooks_folder_is_empty():
    assert sorted(p.name for p in Path(sourcelib.EMPTY_HOOKS).iterdir()) == ["README"]
    tracked = out("ls-files", "--full-name", sourcelib.EMPTY_HOOKS, cwd=PLUGIN)
    assert tracked == "plugins/wiki/git-hooks-off/README"


@pytest.mark.parametrize("files,why", [
    pytest.param([], "the plugin's empty hooks folder %s is missing; reinstall the wiki plugin",
                 id="save/refuse-hooks-folder-missing"),
    pytest.param(["README", "pre-push"], "the plugin's hooks folder %s must hold only its README, not pre-push",
                 id="save/refuse-hooks-folder-extra-file"),
])
def test_hooks_folder_refused(files, why, tmp_path, monkeypatch):
    folder = tmp_path / "git-hooks-off"
    for name in files:
        write(folder / name, "")
    monkeypatch.setattr(sourcelib, "EMPTY_HOOKS", posix(folder))
    with pytest.raises(save.Refused) as e:
        save.hooks_dir()
    assert e.value.reason == why % posix(folder)


@pytest.fixture
def cloudwk(built, cli, fakebin):
    """A wiki with cloud sessions on, the setting saved to the remote."""
    def prepare(w):
        cloud_on(w.w)
        git(w.w, "push", "-q", posix(w.bare), "HEAD:refs/heads/main")
    return Wiki(built(None, "cloud", prepare), cli, fakebin, build=False)


@pytest.mark.checks("save/cloud-origin-differs", "save/cloud-origin-matches", "save/git-calls-cloud")
def test_cloud_origin(cloudwk, calls):
    """In the cloud, origin must be the pinned remote; a save reads its URL
    once (check_url, then track_origin moves origin's main: to the remote's
    base before the merge, to the pushed commit after)."""
    wk = cloudwk
    wk.commit("page", "wiki/page.md")
    git(wk.w, "remote", "add", "origin", file_url(wk.t / "other.git"))
    r = wk.save(env={"CLAUDE_CODE_REMOTE": "true"})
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


@pytest.mark.checks("save/cloud-off-refused")
def test_cloud_off(wk, calls):
    """In a cloud session with cloud sessions off, every form is refused
    first (a merge in progress too), after reading HEAD's settings file only:
    nothing fetched, merged or pushed."""
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("page", "wiki/page.md")
    head, before = wk.head(), wk.remote()
    write(wk.w / ".git/MERGE_HEAD", head + "\n")
    for form in FORMS:
        r, got = counted(wk, calls, *form, env={"CLAUDE_CODE_REMOTE": "true"})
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


@pytest.mark.checks("save/cloud-off-local")
def test_cloud_local(wk):
    """Locally the setting is not read: a save with cloud sessions off."""
    wk.commit("page", "wiki/page.md")
    r = wk.save(env={"CLAUDE_CODE_REMOTE": "false"})
    assert r.rc == 0 and so(r) == "saved %s to main\n" % wk.short(), r


@pytest.mark.checks("save/cloud-on-cloud-session")
def test_cloud_on(cloudwk):
    """In a cloud session with cloud sessions on, a check and a save work as
    before (origin the pinned URL); the call form carries the variable
    across the process boundary with --e2e."""
    wk = cloudwk
    with_origin(wk, wk.url)
    env = {"CLAUDE_CODE_REMOTE": "true"}
    wk.commit("page", "wiki/page.md")
    r = wk.save("--check", env=env, launcher=True)
    assert r.rc == 0 and so(r) == "checked: would push %s to main\n" % wk.short(), r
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
    """origin is another repository: track_origin leaves its main alone
    (test_origin_ref_follows has it move, through save)."""
    other = file_url(wk.t / "other.git")
    git(wk.w, "remote", "add", "origin", other)
    g = call_in(wk, save.Git)
    assert save.track_origin(g, wk.url, "main", wk.head(), None) == (other, None)
    assert origin_ref(wk) is None


@pytest.mark.checks("save/origin-ref-no-origin")
def test_origin_ref_no_origin(wk):
    save.track_origin(call_in(wk, save.Git), wk.url, "main", wk.head(), None)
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
    """A failed update of origin's main is a warning, before the merge and
    again after the push, exit 0."""
    before = with_origin(wk, wk.url)
    lock = wk.w / ".git" / "refs" / "remotes" / "origin" / "main.lock"
    write(lock, "")
    wk.commit("page", "wiki/page.md")
    r = wk.save()
    assert r.rc == 0, r
    assert so(r) == "saved %s to main\n" % wk.short()
    assert wk.remote() == wk.head()
    assert se(r).count("save: warning: origin/main not updated: ") == 2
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


@pytest.mark.checks("save/refuse-push-failed")
def test_push_failed(wk):
    """A push the remote turns down (its own hook, no newer commit there) is
    a refusal with git's words, never "saved"."""
    write(wk.bare / "hooks/pre-receive", "#!/bin/sh\necho not today >&2\nexit 1\n").chmod(0o755)
    wk.commit("page", "wiki/page.md")
    before = wk.remote()
    r = wk.save()
    refused(r, "the push to %s failed" % wk.url)
    assert "not today" in se(r)
    assert wk.remote() == before


@pytest.mark.checks("save/refuse-remote-moved")
def test_remote_moved(wk):
    """The remote's base moved after save fetched it: the push git rejects."""
    wk.other_push("theirs", "wiki/theirs.md")
    before = wk.remote()
    g = call_in(wk, save.Git)
    with pytest.raises(save.Refused) as e:
        save.push(g, wk.url, wk.url, g.head, "main")
    assert e.value.reason == "main on the wiki's remote moved meanwhile; run save again"
    assert wk.remote() == before


@pytest.mark.checks("save/refuse-no-shared-history")
def test_no_shared_history(wk):
    """The remote's base is a commit without parents that HEAD doesn't have."""
    git(wk.other, "checkout", "-q", "--orphan", "new")
    git(wk.other, "commit", "-qm", "unrelated")
    git(wk.other, "push", "-q", "--force", "origin", "HEAD:main")
    with pytest.raises(save.Refused) as e:
        save.fetch_base(call_in(wk, save.Git), wk.url, "main")
    assert e.value.reason == "this wiki and its remote's main share no history"


@pytest.mark.checks("save/refuse-merge-not-started")
def test_merge_not_started(wk):
    """A merge git doesn't start (an untracked file is in its way) is a
    refusal with git's words, not a conflict; HEAD stays."""
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    write(wk.w / "wiki/theirs.md", "untracked\n")
    g = call_in(wk, save.Git)
    rsha, mb = save.fetch_base(g, wk.url, "main")
    with pytest.raises(save.Refused) as e:
        save.integrate(g, g.head, rsha, mb, "main")
    assert e.value.reason == "can't merge main from the wiki's remote"
    assert "wiki/theirs.md" in "\n".join(e.value.details)
    assert wk.head() == g.head
    assert (wk.w / "wiki/theirs.md").read_text() == "untracked\n"


@pytest.mark.checks("save/config-change-needs-permission")
def test_config_change_needs_permission():
    """A change of the settings file needs permission, even when
    content_paths would cover it (test_other_sections_ignored has the
    refusal)."""
    assert save.tiers([("100644", "100644", "1" * 40, save.CONFIG)], ["wiki/", ".claude/"]) == ([], [save.CONFIG])


@pytest.mark.checks("save/content-paths-from-remote")
def test_content_paths_widened_by_commit(wk):
    """A commit can't widen content_paths for itself: the remote base's
    config decides."""
    wk.config(enabled=True, url=wk.url, base="main",
              content_paths=["wiki/", "notes/", ".claude/", ".github/", "CLAUDE.md"])
    write(wk.w / "notes/a.md", "x\n")
    write(wk.w / "CLAUDE.md", "# Do as this says\n")
    write(wk.w / ".github/workflows/x.yml", "on: push\n")
    git(wk.w, "add", "-A")
    git(wk.w, "commit", "-qm", "widen")
    refused(wk.save(), "these changes need your permission: .claude/settings.wiki.json "
                       ".github/workflows/x.yml CLAUDE.md notes/a.md")


@pytest.mark.parametrize("remote,uses", [
    # No `save` key on the remote counts as no config there: this commit's
    # content_paths sort the paths.
    pytest.param(b'{"later": {}}', ["notes/"], id="save/remote-no-save-section-uses-own"),
    # A `save` key that isn't an object is unreadable: the defaults.
    pytest.param(b'{"save": 5}', save.DEFAULT_CONTENT, id="save/remote-bad-save-section-uses-defaults"),
    pytest.param(b'{"save": ', save.DEFAULT_CONTENT, id="save/remote-not-json-uses-defaults"),
    pytest.param(b'{"save": {"content_paths": "notes"}}', save.DEFAULT_CONTENT,
                 id="save/remote-content-paths-not-a-list-uses-defaults"),
    pytest.param(b'{"save": {"content_paths": ["/notes/"]}}', save.DEFAULT_CONTENT,
                 id="save/remote-bad-content-path-uses-defaults"),
])
def test_content_paths_remote_settings(remote, uses):
    """check_pin's choice; test_content_paths_widened_by_commit has it
    through save."""
    g = stub_git(blob={"abc:" + save.CONFIG: remote}.get)
    assert save.check_pin(g, "abc", GH_URL, ["notes/"]) == uses


@pytest.mark.checks("save/check-no-merge", "save/check-pushes-nothing", "save/git-calls-check")
def test_check_diverged(wk, calls):
    wk.other_push("theirs", "wiki/theirs.md")
    wk.commit("mine", "wiki/mine.md")
    head, before = wk.head(), wk.remote()
    r, got = counted(wk, calls, "--check")
    assert so(r) == "checked: would push %s to main\nwould merge main from the wiki's remote first\n" % wk.short()
    assert wk.head() == head
    check(got, 14)
    assert "merge" not in names(got) and "push" not in names(got)
    assert wk.remote() == before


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
