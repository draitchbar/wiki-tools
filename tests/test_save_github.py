"""save (save.py): GitHub's protection check, unattended saves and
holding branches, the call form, the helpers.

The setup is in save_wiki.py."""

import re
import shutil
import subprocess
import sys

import pytest
from wikiplugin.save import save

import save_wiki
from conftest import IS_WIN, PLUGIN_BASH, PLUGIN_P, SCRIPTS_P, call_main, git, write
from save_wiki import GH_URL, PY, call_in, refused, se, so, stub_git

# save_wiki's fixtures, which pytest looks up in this module.
fakebin, built, wk, ghw = save_wiki.fakebin, save_wiki.built, save_wiki.wk, save_wiki.ghw


# --- GitHub ---------------------------------------------------------------------

@pytest.mark.checks("save/github-protection-ok", "save/github-gh-host-pinned")
def test_github_ok(ghw):
    """A protected main saves; GH_HOST can't point gh at another host (each
    call names github.com)."""
    ghw.commit("page", "wiki/page.md")
    r = ghw.save(env={"GH_HOST": "evil.example.com"})
    assert r.rc == 0, r
    assert so(r) == "saved %s to main\n" % ghw.short()
    assert ghw.remote() == ghw.head()
    assert ghw.gh_calls() == [["api", "--hostname", "github.com", "repos/example/wiki/rules/branches/main?per_page=100"],
                              ["api", "--hostname", "github.com", "repos/example/wiki/rulesets/1"]]
    assert se(r) == ""


FIX = 'Set up the ruleset as docs/setup.md, "Optional: the wiki on GitHub" shows.'
ACCOUNT = ("gh's active account may have no access to example/wiki (GitHub answers 404 then too): "
           "check `gh auth status` and switch with `gh auth switch -u <account>`.")


@pytest.mark.checks("save/refuse-github-no-deletion-rule")
def test_github_refused(ghw):
    """In all three forms that check (save calls protection the same way
    in each); the other refusals: test_protection_refused."""
    before = ghw.remote()
    ghw.commit("page", "wiki/page.md")
    for args in ([], ["--check"], ["--unattended"]):
        r = ghw.save(*args, env={"FAKE_GH_MODE": "no-deletion"})
        refused(r, "example/wiki doesn't protect main: no deletion rule")
        assert se(r).split("\n")[1:] == [FIX, ""]
    assert ghw.remote() == before


@pytest.mark.checks("save/refuse-github-api-error", "save/refuse-github-404-account-hint")
def test_github_api_error(ghw):
    """GitHub answers 404 also when gh's active account can't see the
    repository: that hint comes before the ruleset fix (issue #216)."""
    ghw.commit("page", "wiki/page.md")
    r = ghw.save(env={"FAKE_GH_MODE": "error"})
    refused(r, "can't check example/wiki's protection of main: gh: Not Found (HTTP 404)")
    assert se(r).split("\n")[1:] == [ACCOUNT, FIX, ""]


RULES = [{"type": "non_fast_forward", "ruleset_id": 1}, {"type": "deletion", "ruleset_id": 1}]
NEVER = {"current_user_can_bypass": "never"}


def _raise(e):
    raise e


@pytest.mark.parametrize("rules,ruleset,why", [
    pytest.param(RULES, {"current_user_can_bypass": "always"},
                 "example/wiki's ruleset 1 lets you bypass it (current_user_can_bypass: always)",
                 id="save/refuse-github-bypass"),
    pytest.param(RULES, {"current_user_can_bypass": "pull_requests_only"},
                 "example/wiki's ruleset 1 lets you bypass it (current_user_can_bypass: pull_requests_only)",
                 id="save/refuse-github-bypass-pull-requests"),
    pytest.param(RULES, {"id": 1}, "example/wiki's ruleset 1 doesn't say whether you can bypass it "
                 "(no current_user_can_bypass)", id="save/refuse-github-bypass-absent"),
    pytest.param([{"type": "non_fast_forward"}, RULES[1]], None, "example/wiki's non_fast_forward rule names no "
                 "ruleset, so who can bypass it can't be checked", id="save/refuse-github-no-ruleset-id"),
    pytest.param(RULES + [{"type": "creation", "ruleset_id": 2}] * 98, None,
                 "example/wiki has 100 or more rules on main; too many to check",
                 id="save/refuse-github-too-many-rules"),
    pytest.param([RULES[1]], NEVER, "example/wiki doesn't protect main: no non_fast_forward rule",
                 id="save/refuse-github-no-force-push-rule"),
    pytest.param([RULES[0], {"type": "deletion", "ruleset_id": 2}], NEVER,
                 "example/wiki's ruleset 2 lets you bypass it (current_user_can_bypass: always)",
                 id="save/refuse-github-bypass-second-ruleset"),
    pytest.param({"rules": RULES}, None, "can't check example/wiki's protection of main: the rules reply is not a "
                 "list", id="save/refuse-github-rules-not-a-list"),
    # The ruleset fix only: the account hint is for a 404.
    pytest.param(save._GhError("gh: Forbidden (HTTP 403)"), None, "can't check example/wiki's protection of main: "
                 "gh: Forbidden (HTTP 403)", id="save/refuse-github-403-no-account-hint"),
])
def test_protection_refused(rules, ruleset, why, monkeypatch):
    """What protection makes of GitHub's replies (ruleset: number 1; number
    2 can always be bypassed); test_github_refused and
    test_github_api_error have a refusal through save and gh."""
    replies = {"repos/example/wiki/rules/branches/main?per_page=100": rules, "repos/example/wiki/rulesets/1": ruleset,
               "repos/example/wiki/rulesets/2": {"current_user_can_bypass": "always"}}

    def gh_json(gh, env, path):
        r = replies[path]
        return _raise(r) if isinstance(r, Exception) else r
    monkeypatch.setattr(shutil, "which", lambda _name: "gh")
    monkeypatch.setattr(save, "gh_json", gh_json)
    with pytest.raises(save.Refused) as e:
        save.protection(stub_git(), GH_URL, "main")
    assert (e.value.reason, e.value.details) == (why, (FIX,))


@pytest.mark.checks("save/refuse-github-no-gh")
def test_github_no_gh(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(save.Refused, match="gh isn't installed"):
        save.protection(None, GH_URL, "main")


@pytest.mark.parametrize("url,base,why", [
    pytest.param("https://github.com/example/wi{ki}", "main", "can't check a GitHub repository named example/wi{ki}",
                 id="save/refuse-github-odd-repo"),
    pytest.param("https://github.com/example/wiki/extra", "main", "can't check a GitHub repository named "
                 "example/wiki/extra", id="save/refuse-github-deep-path"),
    pytest.param("ssh://ssh.github.com:443/example/wiki.git", "main", "gh isn't installed",
                 id="save/github-ssh-host-checked"),
    pytest.param(GH_URL, "ma#in", "can't check GitHub's protection of a branch named ma#in",
                 id="save/refuse-github-odd-base"),
])
def test_github_names(url, base, why, monkeypatch):
    """A github.com pin is always checked: names gh would expand or that
    break the API path refuse, never fall back to the other-host note."""
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(save.Refused, match=re.escape(why)):
        save.protection(None, url, base)


@pytest.mark.checks("save/no-github-seam")
def test_no_github_seam(monkeypatch):
    monkeypatch.setenv("WIKI_SAVE_TEST_FILE_URLS", "1")
    monkeypatch.setenv("WIKI_SAVE_TEST_GITHUB_REMOTE", "file:///x/remote.git")
    assert save.transport(GH_URL) == GH_URL


@pytest.mark.parametrize("url", [pytest.param("file:////server/share/w.git", id="save/refuse-file-unc"),
                                 pytest.param("file://host/w.git", id="save/refuse-file-host")])
def test_file_url_forms(url, monkeypatch):
    monkeypatch.setenv("WIKI_SAVE_TEST_FILE_URLS", "1")
    assert save.url_parts(url) is None
    assert save.url_parts("file:///x/w.git") == ("", "/x/w.git")


@pytest.mark.checks("save/git-hardening")
def test_git_hardening(wk, monkeypatch):
    monkeypatch.setenv("GIT_NO_REPLACE_OBJECTS", "0")
    assert save.clean_env()["GIT_NO_REPLACE_OBJECTS"] == "1"
    # A caller's MSYS2_ARG_CONV_EXCL='*' is for Python's own arguments: git's
    # helpers run by Git Bash's sh need the conversion (Windows: a local
    # remote's /C:/... path for git-upload-pack).
    monkeypatch.setenv("MSYS2_ARG_CONV_EXCL", "*")
    assert "MSYS2_ARG_CONV_EXCL" not in save.clean_env()
    g = call_in(wk, save.Git)
    assert "http.sslVerify=true" in g.argv("status")


@pytest.mark.checks("save/update-skips-protection")
def test_github_update(ghw):
    ghw.other_push("theirs", "wiki/theirs.md")
    r = ghw.save("--update", env={"FAKE_GH_MODE": "error"})
    assert so(r) == "updated main: ff\n"
    assert ghw.gh_calls() == []


@pytest.mark.checks("save/unattended-holding-branch", "save/unattended-draft-pr",
                    "save/unattended-refused-while-held")
def test_unattended_hold(ghw):
    """A holding branch and its draft pull request; then the next unattended
    save (a plain one doesn't stack on it either) is refused while it
    waits (also after a squash merge, which leaves its tip out of main),
    and an attended --update isn't held up."""
    before = ghw.remote()
    ghw.commit("rules", "CLAUDE.md")
    first = ghw.head()
    ghw.commit("page", "wiki/page.md")
    r = ghw.save("--unattended")
    assert r.rc == 0, r
    branch = "claude/wiki-" + first[:12]
    assert so(r) == ("held %s\ndraft pull request: https://github.com/example/wiki/pull/7\n"
                     "needs your permission: CLAUDE.md\n" % branch)
    assert ghw.remote() == before
    assert ghw.remote(branch) == ghw.head()
    post = ghw.gh_log()[-1]
    # The fields go as JSON on stdin: a multi-line body survives a gh.cmd launcher.
    assert post["args"] == ["api", "--hostname", "github.com", "-X", "POST", "repos/example/wiki/pulls",
                            "--input", "-"]
    body = post["input"]
    assert {k: body[k] for k in ("title", "head", "base", "draft")} == {
        "title": "Wiki changes that need your permission", "head": branch, "base": "main", "draft": True}
    assert body["body"].startswith("An unattended wiki run changed paths that need your permission:\n\n"
                                   "- `CLAUDE.md`\n\nLook at the diff")
    assert sorted(body) == ["base", "body", "draft", "head", "title"]
    ghw.commit("more", "wiki/more.md")
    r = ghw.save("--unattended")
    refused(r, "a holding branch is on the wiki's remote (%s): merge it, then delete the branch" % branch)
    assert ghw.save("--update").rc == 0


@pytest.mark.checks("save/held-merged-ignored")
def test_held_merged(wk):
    """A holding branch the base already has (a real merge) no longer
    holds runs up."""
    wk.commit("rules", "CLAUDE.md")
    assert wk.save("--unattended").rc == 0
    git(wk.other, "fetch", "-q", "origin", "claude/wiki-" + wk.head()[:12])
    git(wk.other, "merge", "-q", "--no-ff", "--no-edit", "FETCH_HEAD")
    git(wk.other, "push", "-q", "origin", "HEAD:main")
    r = wk.save("--update", "--unattended")
    assert r.rc == 0, r
    assert so(r) == "updated main: ff\n"
    assert wk.head() == wk.remote()


@pytest.mark.checks("save/hold-name-exact")
def test_hold_name_exact(wk, monkeypatch):
    """Only claude/wiki-<12 hex> is a holding branch. The names are added to
    what the remote lists, at a commit its main doesn't have
    (test_unattended_hold has a real one)."""
    real, more = save.remote_heads, ["claude/wiki-notes", "claude/wiki-0123456789AB", "claude/wiki-0123456789abc",
                                     "claude/wiki-0123456789a", "x/claude/wiki-0123456789ab"]
    monkeypatch.setattr(save, "remote_heads",
                        lambda g, u: dict(real(g, u), **{"refs/heads/" + n: "1" * 40 for n in more}))
    r = wk.save("--update", "--unattended")
    assert so(r) == "updated main: up to date\n", r
    more.append("claude/wiki-0123456789ab")
    refused(wk.save("--update", "--unattended"), "a holding branch is on the wiki's remote "
            "(claude/wiki-0123456789ab)")


@pytest.mark.checks("save/holding-branch-exists")
def test_holding_branch_exists(ghw, monkeypatch):
    """A holding branch of the same name already there (a race past the
    check): its own message, not "moved meanwhile"."""
    ghw.commit("rules", "CLAUDE.md")
    branch = "claude/wiki-" + ghw.head()[:12]
    ghw.commit("elsewhere", "wiki/x.md", d=ghw.other)
    git(ghw.other, "push", "-q", "origin", "HEAD:refs/heads/" + branch)
    real = save.remote_heads
    monkeypatch.setattr(save, "remote_heads", lambda g, u: {k: v for k, v in real(g, u).items()
                                                            if "claude/wiki-" not in k})
    r = ghw.save("--unattended")
    refused(r, "%s already exists on the wiki's remote: merge it, then delete the branch" % branch)


@pytest.mark.checks("save/error-after-push")
def test_error_after_push(wk, monkeypatch):
    """An internal error once the push went through doesn't say refused."""
    wk.commit("page", "wiki/page.md")
    real = save._say

    def boom(s):
        if s.startswith("saved "):
            raise RuntimeError("late")
        real(s)
    monkeypatch.setattr(save, "_say", boom)
    r = call_main(save.main, ["--plugin", PLUGIN_BASH], cwd=wk.w, env=wk.env)
    assert r.rc == 1
    assert wk.remote() == wk.head()
    assert r.err.decode() == ("save: internal error after the push (%s is on main): RuntimeError: late\n"
                              % wk.head()[:12])


@pytest.mark.parametrize("args, path, last, pushed", [
    pytest.param([], "wiki/page.md", "track_origin", "main", id="save/error-after-push-tracking"),
    pytest.param(["--unattended"], "CLAUDE.md", "open_pr", "claude/wiki-" + "a" * 12,
                 id="save/error-after-push-pull-request"),
])
def test_error_right_after_push(args, path, last, pushed, monkeypatch, tmp_path):
    """The push is known from the moment it went through: an error in the
    step right after it, on the base and on a holding branch. git is a stub."""
    head, rsha = "a" * 40, "b" * 40
    g = stub_git(run=lambda args, _input: (0, b"", b""), blob=lambda _spec: None)
    g.head, g.merge_head = head, str(tmp_path / "MERGE_HEAD")
    g.out, g.must, g.short = lambda *_a: "", lambda *_a: head + "\n", lambda sha: sha[:7]
    steps = {"Git": g, "load_config": {"url": "https://example.com/w.git", "base": "main", "content_paths": ["wiki/"]},
             "check_url": "", "protection": "", "remote_heads": {"refs/heads/main": rsha},
             "fetch_base": (rsha, rsha), "check_pin": ["wiki/"], "marked": [],
             "changes": [("100644", "100644", "c" * 40, path)]}
    for name, result in steps.items():
        monkeypatch.setattr(save, name, lambda *_a, _result=result: _result)
    real = getattr(save, last)
    # track_origin runs before the merge too, with the remote's base.
    monkeypatch.setattr(save, last, lambda *a: real(*a) if rsha in a else _raise(RuntimeError("late")))
    r = call_main(save.main, ["--plugin", PLUGIN_BASH, *args])
    assert r.rc == 1
    assert se(r) == "save: internal error after the push (%s is on %s): RuntimeError: late\n" % (head[:12], pushed)


@pytest.mark.skipif(IS_WIN, reason="a file name that isn't UTF-8 needs a POSIX file system")
@pytest.mark.checks("save/non-utf8-path")
def test_non_utf8_path(wk, run):
    blob = subprocess.run(["git", "-C", str(wk.w), "hash-object", "-w", "--stdin"], input=b"x\n",
                          stdout=subprocess.PIPE, check=True).stdout.decode().strip()
    subprocess.run([b"git", b"-C", str(wk.w).encode(), b"update-index", b"--add", b"--cacheinfo",
                    b"100644," + blob.encode() + b",bad\xff.md"], check=True)
    git(wk.w, "commit", "-qm", "odd name")
    r = run(SAVE, cwd=wk.w, env=wk.env)
    assert r.rc == 1
    assert r.err.startswith(b"save: refused: these changes need your permission: bad\xff.md\n"), r


@pytest.mark.parametrize("gh, reply, why", [
    pytest.param(None, None, "gh isn't installed", id="save/unattended-pr-no-gh"),
    pytest.param("gh", {"number": 7}, "no html_url in the reply", id="save/unattended-pr-no-url"),
    pytest.param("gh", [], "no html_url in the reply", id="save/unattended-pr-not-an-object"),
])
def test_unattended_pr_not_opened(gh, reply, why, monkeypatch, capsys):
    monkeypatch.setattr(shutil, "which", lambda _name: gh)
    monkeypatch.setattr(save, "gh_json", lambda *_a, **_k: reply)
    warning = save.open_pr(stub_git(), GH_URL, "claude/x", "main", ["CLAUDE.md"])
    assert warning == "warning: no draft pull request opened (%s); open one for claude/x into main" % why
    assert capsys.readouterr().out == ""


@pytest.mark.checks("save/unattended-pr-fails")
def test_unattended_pr_error(monkeypatch, capsys):
    """A pull request that can't be opened is a warning, never a failure:
    the holding branch is pushed already. (test_unattended_hold has the
    pull request, test_unattended_other_host prints open_pr's line.)"""
    monkeypatch.setattr(shutil, "which", lambda _name: "gh")
    monkeypatch.setattr(save, "gh_json", lambda *_a, **_k: _raise(save._GhError("gh: Validation Failed (HTTP 422)")))
    warning = save.open_pr(stub_git(), GH_URL, "claude/wiki-0123456789ab", "main", ["CLAUDE.md"])
    assert warning == ("warning: no draft pull request opened (gh: Validation Failed (HTTP 422)); open one "
                       "for claude/wiki-0123456789ab into main")
    assert capsys.readouterr().out == ""


@pytest.mark.checks("save/unattended-free-paths-push", "save/dirty-work-tree-warns")
def test_unattended_free(wk):
    """Content only: pushed; what isn't committed is left, with a warning
    after the result."""
    wk.commit("page", "wiki/page.md")
    write(wk.w / "wiki/draft.md", "x\n")
    r = wk.save("--unattended")
    assert so(r) == "saved %s to main\n" % wk.short()
    assert "save: warning: uncommitted changes aren't saved, only commits (`git status` lists them)\n" in se(r)
    assert r.merged == r.out + r.err
    assert wk.remote() == wk.head()


@pytest.mark.checks("save/unattended-other-host")
def test_unattended_other_host(wk):
    wk.commit("rules", "CLAUDE.md")
    r = wk.save("--unattended")
    branch = "claude/wiki-" + wk.head()[:12]
    assert so(r) == "held %s\nneeds your permission: CLAUDE.md\n" % branch
    assert "save: note: open a merge request for %s into main on the wiki's host" % branch in se(r)
    assert wk.gh_calls() == []


# --- the call form -------------------------------------------------------------

# save in the call form, as a session runs it (no --plugin).
SAVE = [sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "save"]


@pytest.mark.checks("save/call-form-call-path")
def test_call_form(wk, run):
    """Through the call form the printed call is the call form, its root as
    the context names it (C:/... on Windows)."""
    wk.commit("rules", "CLAUDE.md")
    r = run(SAVE, cwd=wk.w, env=wk.env)
    assert r.rc == 1
    assert "run: %s -I -S -X utf8 '%s/scripts/wiki.py' save --allow 'CLAUDE.md'\n" % (PY, PLUGIN_P) in r.err.decode()
    r = run(SAVE + ["--allow", "CLAUDE.md"], cwd=wk.w, env=wk.env)
    assert r.rc == 0, r
    assert r.out.decode() == "saved %s to main\n" % wk.short()


# --- helpers ---------------------------------------------------------------------

@pytest.mark.parametrize("a,b,same", [
    pytest.param("https://GitHub.com/o/r.git", "https://github.com/o/r", True, id="save/normal-host-git"),
    pytest.param("https://github.com/o/r/", "https://github.com/o/r", True, id="save/normal-slash"),
    pytest.param("https://github.com/O/r", "https://github.com/o/r", False, id="save/normal-path-case"),
    pytest.param("git@github.com:o/r.git", "https://github.com/o/r", False, id="save/normal-forms-differ"),
])
def test_normal(a, b, same):
    assert (save.normal(a) == save.normal(b)) == same


@pytest.mark.parametrize("url,repo", [
    pytest.param("https://github.com/o/r.git", ("o", "r"), id="save/gh-https"),
    pytest.param("ssh://git@github.com/o/r", ("o", "r"), id="save/gh-ssh"),
    pytest.param("git@GitHub.com:o/r.git", ("o", "r"), id="save/gh-scp"),
    pytest.param("https://gitlab.example.com/o/r", None, id="save/gh-other-host"),
    pytest.param("ssh://ssh.github.com:443/o/r.git", ("o", "r"), id="save/gh-ssh-host"),
])
def test_github_repo(url, repo):
    assert save.github_repo(url) == repo


@pytest.mark.parametrize("name,ok", [("main", True), ("wiki/main", True), ("-x", False), ("a..b", False),
                                     ("a b", False), ("x.lock", False), (".x", False), ("a/", False),
                                     ("@", False), ("a@{b", False)])
def test_valid_branch(name, ok):
    assert save.valid_branch(name) == ok
