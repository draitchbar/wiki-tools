"""wiki_settings.py: the `cloud` setting of .claude/settings.wiki.json, read
from HEAD (docs/adr.md, 25)."""

import json
import subprocess

import pytest
from wikiplugin.shared import wiki_settings

from conftest import PLUGIN, cloud_on, git, write

COMMITTED = "the committed .claude/settings.wiki.json"


def _j(data):
    return json.dumps(data).encode("utf-8")


@pytest.mark.parametrize("blob, on, why, errors, unknown", [
    pytest.param(None, False, "no committed .claude/settings.wiki.json", [], [], id="settings/cloud-no-file"),
    pytest.param(b"", False, COMMITTED + " is not UTF-8 JSON", [], [], id="settings/cloud-empty"),
    pytest.param(b"\xef\xbb\xbf" + _j({"cloud": {"enabled": True}}), False, COMMITTED + " is not UTF-8 JSON",
                 [], [], id="settings/cloud-bom"),
    pytest.param(json.dumps({"cloud": {"enabled": True}}).encode("utf-16"), False,
                 COMMITTED + " is not UTF-8 JSON", [], [], id="settings/cloud-utf16"),
    pytest.param(b"{enabled}", False, COMMITTED + " is not UTF-8 JSON", [], [], id="settings/cloud-not-json"),
    pytest.param(b"\xff{}", False, COMMITTED + " is not UTF-8 JSON", [], [], id="settings/cloud-not-utf8"),
    pytest.param(_j([{"cloud": {"enabled": True}}]), False, COMMITTED + " is not a JSON object", [], [],
                 id="settings/cloud-array"),
    pytest.param(_j({"save": {"enabled": True}}), False, "no `cloud` section in " + COMMITTED, [], [],
                 id="settings/cloud-no-section"),
    pytest.param(_j({"cloud": "on"}), False, COMMITTED + " is invalid: `cloud` must be a JSON object",
                 ["`cloud` must be a JSON object"], [], id="settings/cloud-string"),
    pytest.param(_j({"cloud": None}), False, COMMITTED + " is invalid: `cloud` must be a JSON object",
                 ["`cloud` must be a JSON object"], [], id="settings/cloud-null"),
    pytest.param(_j({"cloud": {}}), False, "`cloud.enabled` isn't true in " + COMMITTED, [], [],
                 id="settings/cloud-enabled-absent"),
    pytest.param(_j({"cloud": {"enabled": False}}), False, "`cloud.enabled` isn't true in " + COMMITTED, [], [],
                 id="settings/cloud-enabled-false"),
    pytest.param(_j({"cloud": {"enabled": "true"}}), False,
                 COMMITTED + " is invalid: `cloud.enabled` must be true or false",
                 ["`cloud.enabled` must be true or false"], [], id="settings/cloud-enabled-string"),
    pytest.param(_j({"cloud": {"enabled": 1}}), False,
                 COMMITTED + " is invalid: `cloud.enabled` must be true or false",
                 ["`cloud.enabled` must be true or false"], [], id="settings/cloud-enabled-one"),
    pytest.param(_j({"cloud": {"enabled": True}}), True, "", [], [], id="settings/cloud-on"),
    pytest.param(_j({"save": {"enabled": False}, "cloud": {"enabled": True}}), True, "", [], [],
                 id="settings/cloud-on-beside-save"),
    pytest.param(_j({"cloud": {"enabled": True, "zone": 1, "a": 2}}), True, "", [], ["cloud.a", "cloud.zone"],
                 id="settings/cloud-unknown-keys"),
    pytest.param(_j({"cloud": {"enabled": False, "x": 1}}), False, "`cloud.enabled` isn't true in " + COMMITTED,
                 [], ["cloud.x"], id="settings/cloud-unknown-keys-off"),
    pytest.param(_j({"cloud": {"enabled": True}, "pad": "x" * 65536}), False,
                 COMMITTED + " is invalid: over 64 KiB", ["over 64 KiB"], [], id="settings/cloud-over-64k"),
    pytest.param(b"[" * 100000, False, COMMITTED + " is invalid: over 64 KiB", ["over 64 KiB"], [],
                 id="settings/cloud-deep-over-64k"),
    pytest.param(b"[" * 60000, False, COMMITTED + " is not UTF-8 JSON", [], [], id="settings/cloud-deep"),
])
def test_cloud_of(blob, on, why, errors, unknown):
    assert wiki_settings.cloud_of(blob) == wiki_settings.Cloud(on, why, errors, unknown)


@pytest.mark.checks("settings/cloud-at-64k")
def test_size_limit_exact():
    """64 KiB exactly is still read."""
    base = _j({"cloud": {"enabled": True}, "pad": ""})
    blob = base[:-3] + b'"' + b"x" * (wiki_settings.MAX_BYTES - len(base)) + b'"}'
    assert len(blob) == wiki_settings.MAX_BYTES
    assert wiki_settings.cloud_of(blob).on


@pytest.mark.parametrize("env, want", [
    pytest.param({}, False, id="settings/in-cloud-unset"),
    pytest.param({"CLAUDE_CODE_REMOTE": "true"}, True, id="settings/in-cloud-true"),
    pytest.param({"CLAUDE_CODE_REMOTE": "TRUE"}, True, id="settings/in-cloud-upper"),
    pytest.param({"CLAUDE_CODE_REMOTE": "True"}, True, id="settings/in-cloud-title"),
    pytest.param({"CLAUDE_CODE_REMOTE": "1"}, False, id="settings/in-cloud-one"),
    pytest.param({"CLAUDE_CODE_REMOTE": "false"}, False, id="settings/in-cloud-false"),
    pytest.param({"CLAUDE_CODE_REMOTE": " true"}, False, id="settings/in-cloud-space"),
])
def test_in_cloud(env, want):
    assert wiki_settings.in_cloud(env) is want


@pytest.mark.checks("settings/in-cloud-os-environ")
def test_in_cloud_environ(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert wiki_settings.in_cloud()
    monkeypatch.delenv("CLAUDE_CODE_REMOTE")
    assert not wiki_settings.in_cloud()


@pytest.fixture
def repo(tmp_path):
    wiki_settings._cloud.clear()
    w = tmp_path / "w"
    w.mkdir()
    git(w, "init", "-q")
    yield w
    wiki_settings._cloud.clear()


def _read(w):
    wiki_settings._cloud.clear()
    return wiki_settings.cloud(str(w))


@pytest.mark.checks("settings/head-no-commit")
def test_no_commit(repo):
    assert _read(repo).why == "no committed .claude/settings.wiki.json"


@pytest.mark.checks("settings/head-worktree-only")
def test_worktree_only(repo):
    """A file only in the working tree (not committed) is off."""
    write(repo / "CLAUDE.md", "x\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    write(repo / wiki_settings.CONFIG, '{"cloud": {"enabled": true}}\n')
    git(repo, "add", "-A")  # staged, not committed
    assert not _read(repo).on


@pytest.mark.checks("settings/head-committed-on-worktree-off")
def test_head_wins(repo):
    """Committed on, then off in the working tree: on."""
    cloud_on(repo)
    write(repo / wiki_settings.CONFIG, '{"cloud": {"enabled": false}}\n')
    assert _read(repo).on


@pytest.mark.checks("settings/head-git-dir-ignored")
def test_git_dir_ignored(repo, tmp_path, monkeypatch):
    """An inherited GIT_DIR (or GIT_INDEX_FILE) can't point the read at
    another repository: HEAD of root counts."""
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    cloud_on(other)
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / ".git" / "index"))
    assert not _read(repo).on
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_INDEX_FILE")
    cloud_on(repo)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "nowhere"))
    assert _read(repo).on


@pytest.mark.checks("settings/head-no-git")
def test_no_git(repo, monkeypatch):
    """git missing (or failing to start): off, no exception."""
    cloud_on(repo)

    def boom(*a, **k):
        raise FileNotFoundError("git")
    monkeypatch.setattr(wiki_settings.subprocess, "run", boom)
    assert _read(repo).why == "no committed .claude/settings.wiki.json"


@pytest.mark.checks("settings/head-not-a-repo")
def test_not_a_repo(tmp_path):
    assert not _read(tmp_path).on


@pytest.mark.checks("settings/cache")
def test_cache(repo, monkeypatch):
    """One read per process and root; cloud_on clears the cache."""
    seen = []
    real = wiki_settings.head_blob
    monkeypatch.setattr(wiki_settings, "head_blob", lambda r: seen.append(r) or real(r))
    assert not wiki_settings.cloud(str(repo)).on
    assert not wiki_settings.cloud(str(repo)).on
    assert len(seen) == 1
    cloud_on(repo)
    assert wiki_settings.cloud(str(repo)).on
    assert len(seen) == 2


@pytest.mark.checks("settings/off-here")
def test_off_here(repo, monkeypatch):
    """None locally (no git call), CLOUD_OFF with the reason in a cloud
    session with cloud sessions off, None with them on."""
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
    monkeypatch.setattr(wiki_settings, "head_blob", lambda r: pytest.fail("read locally"))
    assert wiki_settings.off_here(str(repo)) is None
    assert wiki_settings.off_here(str(repo), {"CLAUDE_CODE_REMOTE": "false"}) is None
    monkeypatch.undo()
    remote = {"CLAUDE_CODE_REMOTE": "true"}
    assert wiki_settings.off_here(str(repo), remote) == (
        "cloud sessions are off for this wiki (no committed .claude/settings.wiki.json); turn them on in a "
        "local session: the plugin's cloud/SETUP.md, \"Turn cloud sessions on\"")
    cloud_on(repo)
    assert wiki_settings.off_here(str(repo), remote) is None


@pytest.mark.checks("settings/report-levels")
def test_report(repo):
    """report's levels on a real repository, from HEAD; the wording is
    checked below, on given bytes."""
    write(repo / "CLAUDE.md", "x\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    assert [lvl for lvl, _, _ in wiki_settings.report(str(repo), {})] == ["INFO"]
    assert [lvl for lvl, _, _ in wiki_settings.report(str(repo), {"CLAUDE_CODE_REMOTE": "true"})] == ["INFO", "INFO"]
    write(repo / wiki_settings.CONFIG, '{"cloud": {"enabled": 1, "x": true}}\n')
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "bad")
    wiki_settings._cloud.clear()
    got = wiki_settings.report(str(repo), {})
    assert [lvl for lvl, _, _ in got] == ["FAIL", "INFO"]
    assert got[0][2] == "correct it (you, not Claude); until then cloud sessions are off"
    cloud_on(repo)
    assert wiki_settings.report(str(repo), {"CLAUDE_CODE_REMOTE": "true"}) == [
        ("OK", "cloud sessions are on (the committed `.claude/settings.wiki.json`)", "")]


@pytest.mark.checks("settings/head-relative-to-root")
def test_root_is_a_subfolder(repo):
    """root binds HEAD's file and the working-tree copy alike: a wiki in a
    repository's subfolder reads its own file, not the top level's."""
    sub = repo / "wiki"
    write(sub / wiki_settings.CONFIG, '{"cloud": {"enabled": true}}\n')
    write(repo / wiki_settings.CONFIG, '{"cloud": {"enabled": false}}\n')
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    assert _read(sub).on
    assert not _read(repo).on
    assert wiki_settings.report(str(sub), {}) == [
        ("OK", "cloud sessions are on (the committed `.claude/settings.wiki.json`)", "")]


# --- report's lines (wiki-check prints them; one of each level through it
# is in test_wiki_check.py) ---

@pytest.fixture
def reported(tmp_path, monkeypatch):
    """reported(head, here=None, env={}) -> report's lines for the wiki at
    tmp_path, with the settings file's bytes head at HEAD (None: no file)
    and here in the working tree (None: no file)."""
    def _reported(head, here=None, env=None):
        monkeypatch.setattr(wiki_settings, "head_blob", lambda root: head)
        wiki_settings._cloud.clear()
        f = tmp_path / wiki_settings.CONFIG
        f.unlink(missing_ok=True)
        if here is not None:
            write(f, here)
        return wiki_settings.report(str(tmp_path), env or {})
    yield _reported
    wiki_settings._cloud.clear()


ON = ("OK", "cloud sessions are on (the committed `.claude/settings.wiki.json`)", "")


def off(why):
    return ("INFO", "cloud sessions are off (%s); turn them on only for a wiki that runs at claude.ai/code or in a "
            "routine (the plugin's cloud/SETUP.md); `{wiki} sources check-settings` lists cloud-name rules no "
            "longer needed" % why, "")


@pytest.mark.parametrize("blob, want", [
    pytest.param(None, [off("no committed .claude/settings.wiki.json")], id="wiki-check/cloud-no-file"),
    pytest.param(_j({"save": {"enabled": True, "url": "https://example.com/wiki.git", "base": "main"}}),
                 [off("no `cloud` section in the committed .claude/settings.wiki.json")],
                 id="wiki-check/cloud-no-section"),
    pytest.param(_j({"cloud": {"enabled": False}}),
                 [off("`cloud.enabled` isn't true in the committed .claude/settings.wiki.json")],
                 id="wiki-check/cloud-disabled"),
    pytest.param(_j({"cloud": "on"}),
                 [("FAIL", "`.claude/settings.wiki.json` is invalid: `cloud` must be a JSON object",
                   "correct it (you, not Claude); until then cloud sessions are off")],
                 id="wiki-check/cloud-not-object"),
    pytest.param(_j({"cloud": {"enabled": True, "x": 1}}),
                 [ON, ("INFO", "`.claude/settings.wiki.json` has unknown key(s) `cloud.x`; cloud sessions ignore them",
                       "")], id="wiki-check/cloud-unknown-key"),
])
def test_report_cloud(blob, want, reported):
    """The setting's line, committed and unchanged in the working tree."""
    assert reported(blob, blob) == want


@pytest.mark.checks("wiki-check/cloud-worktree-on", "wiki-check/cloud-worktree-off")
def test_report_worktree_differs(reported):
    """Only the committed file counts; an uncommitted copy that turns cloud
    sessions on or off is named."""
    on, no = _j({"cloud": {"enabled": True}}), _j({"cloud": {"enabled": False}})
    line = ("the working-tree `.claude/settings.wiki.json` turns cloud sessions %s, the committed one doesn't: "
            "commit it (you, not Claude); only the committed file counts")
    assert reported(no, on) == [off("`cloud.enabled` isn't true in the committed .claude/settings.wiki.json"),
                                ("INFO", line % "on", "")]
    assert reported(on, no) == [ON, ("INFO", line % "off", "")]


@pytest.mark.checks("wiki-check/cloud-session-off", "wiki-check/cloud-session-on")
def test_report_cloud_session(reported):
    """In a cloud session with cloud sessions off, one more INFO: no source
    runs here; none with them on, and none locally."""
    none = off("no committed .claude/settings.wiki.json")
    assert reported(None) == [none]
    assert reported(None, env={"CLAUDE_CODE_REMOTE": "TRUE"}) == [
        none, ("INFO", "no source runs in this session: cloud sessions are off for this wiki", "")]
    on = _j({"cloud": {"enabled": True}})
    assert reported(on, on, {"CLAUDE_CODE_REMOTE": "true"}) == [ON]


@pytest.mark.checks("wiki-check/settings-local-broken")
def test_report_settings_broken(reported, tmp_path):
    """A settings file the guard can't use is a FAIL naming it: the guard
    treats the wiki as broken."""
    shape = "it isn't a JSON object whose `permissions.deny` is a list of UTF-8 strings"
    for data, why in ((b'{"permissions": {"deny": "Bash(rm *)"}}\n', shape),
                      (b"{\n", "it isn't UTF-8 JSON"),
                      # A lone surrogate in a deny line; not repeated in a line printed.
                      (b'{"permissions": {"deny": ["Read(\\ud800)"]}}\n', shape)):
        write(tmp_path / ".claude/settings.local.json", data)
        assert reported(None)[1:] == [
            ("FAIL", "`.claude/settings.local.json` can't be used by the wiki guard: %s; until it is fixed, the guard "
             "refuses every shell command and Write/Edit but a few read-only diagnostics, and Copilot MCP tools no "
             "binding opens" % why, "correct it in an editor (you, not Claude)")], data


@pytest.mark.checks("wiki-check/settings-denies-wide")
def test_report_denies_wide(reported, tmp_path):
    """The widening note, only for a shell deny the guard enforces beyond the
    settings template's own (Bash(git push *))."""
    wide = ("INFO", ("the wiki guard matches the settings' Bash(...) and PowerShell(...) deny rules anywhere in a "
             "command: `Bash(rm *)` also refuses `git rm`; rephrase a command a rule wasn't written for"), "")
    data = json.loads((PLUGIN / "templates/project-settings.json").read_text(encoding="utf-8"))
    assert "Bash(git push *)" in data["permissions"]["deny"]
    for more, want in (([], False), (["Read(./x/**)", "mcp__zz_srv__wipe"], False), (["Bash(rm *)"], True)):
        data["permissions"]["deny"] += more
        write(tmp_path / ".claude/settings.json", json.dumps(data))
        assert (wide in reported(None)) is want, more


@pytest.mark.checks("settings/report-worktree-deleted")
def test_report_worktree_deleted(reported):
    """A deleted (or unreadable) working-tree copy gives no working-tree
    line: the save config reports the uncommitted change."""
    assert reported(_j({"cloud": {"enabled": True}})) == [ON]


@pytest.mark.checks("settings/cloud-on-path-limited", "wiki-check/cloud-on-keeps-save")
def test_cloud_on_path_limited(repo):
    """conftest's cloud_on commits only the settings file (and .gitignore):
    other staged changes stay staged, also for a first commit; the file's
    `save` section stays."""
    write(repo / wiki_settings.CONFIG, '{"save": {"enabled": false}}\n')
    write(repo / "other.md", "x\n")
    git(repo, "add", "other.md")
    cloud_on(repo)
    staged = subprocess.run(["git", "-C", str(repo), "diff", "--cached", "--name-only"],
                            capture_output=True, check=True).stdout.decode().split()
    assert staged == ["other.md"]
    assert _read(repo).on
    data = json.loads(wiki_settings.head_blob(str(repo)))
    assert data == {"save": {"enabled": False}, "cloud": {"enabled": True}}
