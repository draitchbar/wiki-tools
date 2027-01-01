"""`wiki.py copilot-allows [--write]` (copilot_allows.py, #311): the wiki's
Claude allows and bound mcp: items as Copilot CLI's saved approvals, in
the wiki's location of permissions-config.json. In-process through
wiki.main (docs/adr.md, 6) against a fake COPILOT_HOME (or home) in
tmp_path: one case per mapping row, the deny cover, the never-wider skips;
the merge (other locations, keys and the user's entries kept, only what
is missing appended, idempotent, a .bak); a malformed file left byte for
byte; a missing file created; the key of a linked worktree (a real `git
worktree add`); Windows key matching by normcase; the refusals (a session,
COPILOT_HOME, no Copilot folder). One case through the call form, a real
process. Made-up servers and tools only."""

import json
import ntpath
import os
import sys

import pytest
import wiki
from wikiplugin.guard import guard, hookjson
from wikiplugin.setup import copilot_allows as CA

from conftest import IS_WIN, SCRIPTS_P, call_main, git, posix, write

INST = ".claude/sources/instances/"
TRACKER = """---
key: tracker
type: jira
site: example.atlassian.net
state:
  - last_checked
reader:
  - search: mcp:acme/search_issues
  - read issue: mcp:acme/run_read name=getIssue
  - find project: mcp:cp_only/list_projects @copilot
  - list comments: mcp__plugin_rdr_rdr__comments
  - count: mcp:acme/write_issue
  - site access: mcp:ex_GitHub/search_code
  - list remote links: mcp:atl-rovo/links
reader_deny:
  - mcp:acme/write_issue
---
"""
MCPS = [("acme", "search_issues"), ("acme", "run_read"), ("cp_only", "list_projects"), ("atl-rovo", "links")]


def settings(allow=(), deny=()):
    return json.dumps({"permissions": {"allow": list(allow), "deny": list(deny)}}, indent=2) + "\n"


@pytest.fixture
def w(tmp_path):
    """A wiki (git, CLAUDE.md), an empty home, a Copilot folder in
    COPILOT_HOME: (wiki, env, the file)."""
    git(tmp_path, "init", "-q", "w")
    d = tmp_path / "w"
    write(d / "CLAUDE.md", "# W\n")
    (tmp_path / "home").mkdir()
    (tmp_path / "cop").mkdir()
    env = {"HOME": posix(tmp_path / "home"), "USERPROFILE": None, "COPILOT_HOME": posix(tmp_path / "cop")}
    return d, env, tmp_path / "cop" / "permissions-config.json"


def ca(d, env, *args, extra=None):
    return call_main(wiki.main, ["copilot-allows", *args], cwd=d, env=dict(env, **(extra or {})))


def key(d):
    return os.path.normpath(os.path.realpath(d))


def approvals(f, d):
    data = json.loads(f.read_bytes())
    return data["locations"][CA.find_key(data["locations"], key(d))]["tool_approvals"]


# --- the mapping, one row each ---------------------------------------------------

@pytest.mark.parametrize("rule,want", [
    pytest.param("Bash(git add *)", "git add", id="copilot-allows/map-two-words"),
    pytest.param("Bash(git commit:*)", "git commit", id="copilot-allows/map-colon-star"),
    pytest.param("PowerShell(gh pr *)", "gh pr", id="copilot-allows/map-powershell"),
    pytest.param("Bash(pdftotext *)", "pdftotext:*", id="copilot-allows/map-one-word"),
    pytest.param("Bash(pdftotext:*)", "pdftotext:*", id="copilot-allows/map-one-word-colon"),
    pytest.param("Bash(git *)", "git:*", id="copilot-allows/map-git-star"),
])
def test_mapped(rule, want):
    assert CA.map_allow(rule) == (want, "")


@pytest.mark.parametrize("rule,why", [
    pytest.param("Bash(git status *)", "read-only", id="copilot-allows/skip-git-status"),
    pytest.param("Bash(git log *)", "read-only", id="copilot-allows/skip-git-log"),
    pytest.param("Bash(git diff:*)", "read-only", id="copilot-allows/skip-git-diff"),
    pytest.param("Bash(git branch *)", "read-only", id="copilot-allows/skip-git-branch"),
    # Copilot keys gh by its first subcommand: `gh issue` would approve `gh issue close`.
    pytest.param("Bash(gh issue view *)", "every `gh issue` command", id="copilot-allows/skip-deeper"),
    # A tool not keyed by its subcommand: Copilot's identifier is the name alone.
    pytest.param("Bash(acme-cli fetch *)", "every `acme-cli` command", id="copilot-allows/skip-not-keyed"),
    pytest.param("Bash(pdftotext)", "an exact rule", id="copilot-allows/skip-exact"),
    pytest.param("Bash(bash .claude/sources/types/acme/read.sh *)", "a path", id="copilot-allows/skip-wrapper"),
    pytest.param("Bash(bash */plugins/rdr/scripts/rdr.sh status)", "a path", id="copilot-allows/skip-glob-path"),
    pytest.param("Bash(./tool *)", "a path", id="copilot-allows/skip-relative"),
    pytest.param("Bash(cat ~/notes *)", "a path", id="copilot-allows/skip-home"),
    pytest.param("Bash(echo 'a b' *)", "quote", id="copilot-allows/skip-quote"),
    pytest.param("Bash(git* *)", "glob", id="copilot-allows/skip-glob"),
    pytest.param("Bash(*)", "glob", id="copilot-allows/skip-star"),
    pytest.param("Bash(git -C x *)", "option", id="copilot-allows/skip-option"),
    pytest.param("mcp__acme__search_issues", "reader bindings", id="copilot-allows/skip-mcp-line"),
    pytest.param("Read(~/.cache/wiki-sources/**)", "no approval for a path", id="copilot-allows/skip-read"),
    pytest.param("Edit(~/.cache/wiki-sources/w/k/**)", "no approval for a path", id="copilot-allows/skip-edit"),
    pytest.param("Write(notes/**)", "no approval for a path", id="copilot-allows/skip-write"),
    pytest.param("WebFetch(domain:example.com)", "no Copilot counterpart", id="copilot-allows/skip-webfetch"),
    pytest.param("Bash", "no Copilot counterpart", id="copilot-allows/skip-bare-tool"),
])
def test_skipped(rule, why):
    ident, got = CA.map_allow(rule)
    assert ident is None and why in got, got


@pytest.mark.parametrize("ident,deny,hit", [
    pytest.param("git:*", "Bash(git push *)", True, id="copilot-allows/cover-git-star"),
    pytest.param("git commit", "Bash(git commit --amend *)", True, id="copilot-allows/cover-deeper"),
    pytest.param("git commit", "Bash(git push:*)", False, id="copilot-allows/cover-other-sub"),
    pytest.param("pdftotext:*", "PowerShell(pdf* *)", True, id="copilot-allows/cover-glob"),
    pytest.param("git add", "Bash(*)", True, id="copilot-allows/cover-star"),
    pytest.param("git add", "Bash", True, id="copilot-allows/cover-bare"),
    pytest.param("git add", "Bash(rm *)", False, id="copilot-allows/cover-unrelated"),
    pytest.param("git:*", "PowerShell(Git Push *)", True, id="copilot-allows/cover-case"),
    pytest.param("git add", "mcp__acme__write_issue", False, id="copilot-allows/cover-mcp"),
    # Claude's * crosses spaces: the deny's text up to its first *.
    pytest.param("git:*", "Bash(*rm *)", True, id="copilot-allows/cover-leading-star"),
    pytest.param("git commit", "Bash(*--amend*)", True, id="copilot-allows/cover-leading-star-option"),
    pytest.param("git commit", "Bash(git c*)", True, id="copilot-allows/cover-star-in-word"),
    pytest.param("git commit", "PowerShell(git   COMMIT  -a*)", True, id="copilot-allows/cover-spaces"),
    pytest.param("git add", "Bash(rm *)", False, id="copilot-allows/cover-rm-not-add"),
    pytest.param("pdftotext:*", "Bash(git *)", False, id="copilot-allows/cover-other-command"),
])
def test_covered_deny(ident, deny, hit):
    assert CA.covered_deny(ident, [deny]) == (deny if hit else None)


# --- the whole run ---------------------------------------------------------------

@pytest.mark.checks("copilot-allows/dry-run-and-write")
def test_dry_run_and_write(w):
    """The template's allows, a deny-covered one, the bindings: the dry run
    lists them, exit 1, nothing written; --write writes them, exit 0; the
    next dry run is up to date."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(
        ["Bash(git status *)", "Bash(git add *)", "Bash(git commit *)", "Bash(pdftotext *)", "Bash(git *)",
         "Read(~/.cache/wiki-sources/**)", "mcp__acme__search_issues"], ["Bash(git push *)"]))
    write(d / (INST + "tracker.md"), TRACKER)
    r = ca(d, env)
    assert r.rc == 1 and r.err == b"", r
    out = r.out.decode()
    assert not f.exists()
    assert "Location: %s\n" % key(d) in out and "permissions-config.json" in out, out
    assert "Add: commands git add, git commit, pdftotext:*\n" in out, out
    assert "Skip: Bash(git *) (Copilot's approval `git:*` would also approve the deny Bash(git push *))" in out
    assert "Skip: mcp:acme/write_issue (in the reader_deny of instance tracker)" in out
    assert "Skip: mcp:ex_GitHub/search_code (the guard never opens it in Copilot: github" in out
    assert "Skip: Read(~/.cache/wiki-sources/**) (Copilot asks" in out
    assert out.endswith("7 approval(s) to add; run again with --write to add them.\n"), out
    r = ca(d, env, "--write")
    assert r.rc == 0 and r.out.decode().endswith("Added 7 approval(s).\n"), r
    assert approvals(f, d) == [{"kind": "commands", "commandIdentifiers": ["git add", "git commit", "pdftotext:*"]}] + [
        {"kind": "mcp", "serverName": s, "toolName": t} for s, t in MCPS]
    assert not (f.parent / "permissions-config.json.bak").exists()
    assert [p.name for p in f.parent.iterdir()] == ["permissions-config.json"]  # no temp file left
    before = f.read_bytes()
    for args in ((), ("--write",)):
        r = ca(d, env, *args)
        assert r.rc == 0 and r.out.decode().endswith("Up to date: nothing to add.\n"), r
    assert f.read_bytes() == before


@pytest.mark.checks("copilot-allows/mcp-parity-with-guard")
def test_mcp_parity_with_guard(w):
    """The mcp approvals are exactly the Copilot names the guard opens
    (Sources.copilot_open), minus reader_deny."""
    d, env, _ = w
    write(d / (INST + "tracker.md"), TRACKER)
    got = []

    def opened():
        call = hookjson.parse(json.dumps({"hook_event_name": "PreToolUse", "cwd": posix(d), "tool_name": "x-y",
                                          "tool_input": {}, "session_id": "t", "tool_use_id": "x"}).encode())
        got.append(guard.Context(call).sources.copilot_open)
    call_main(opened, None, cwd=d, env=dict(env, CLAUDE_PROJECT_DIR=posix(d)))
    items, _ = CA.mcp_items(posix(d), CA.contract.PLUGIN)
    assert {"%s-%s" % i for i in items} == got[0] - {"acme-write_issue"}
    assert items == MCPS


@pytest.mark.checks("copilot-allows/user-settings-rule")
def test_user_settings_rule(w):
    """A binding's allow met only in ~/.claude/settings.json counts, as
    check-settings counts it; the wiki's own allows come first."""
    d, env, f = w
    inst = TRACKER.replace("reader_deny:", "  - list comments: Bash(acme-cli *)\nreader_deny:")
    write(d / (INST + "tracker.md"), inst)
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    r = ca(d, env)
    assert "Add: commands git add\n" in r.out.decode(), r
    write(d.parent / "home/.claude/settings.json", settings(["Bash(acme-cli *)"]))
    r = ca(d, env)
    assert "Add: commands git add, acme-cli:*\n" in r.out.decode(), r


@pytest.mark.checks("copilot-allows/local-deny")
def test_local_deny(w):
    """A deny in settings.local.json covers too."""
    d, env, _ = w
    write(d / ".claude/settings.json", settings(["Bash(pdftotext *)"]))
    write(d / ".claude/settings.local.json", settings(deny=["Bash(pdftotext -x *)"]))
    r = ca(d, env)
    assert r.rc == 0 and "would also approve the deny Bash(pdftotext -x *)" in r.out.decode(), r


@pytest.mark.checks("copilot-allows/merge-keeps-everything")
def test_merge_keeps_everything(w):
    """Other locations, other keys, the user's own entries and the key's
    spelling stay; an identifier listed in any commands entry is present;
    only what is missing is appended, as one commands entry; a .bak of the
    old bytes."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)", "Bash(git commit *)", "Bash(git mv *)"]))
    write(d / (INST + "tracker.md"), TRACKER)
    k = key(d)
    old = {"version": 3, "locations": {
        "/elsewhere.invalid/repo": {"tool_approvals": [{"kind": "write"}]},
        k: {"allowed_directories": ["/data.invalid"], "tool_approvals": [
            {"kind": "commands", "commandIdentifiers": ["git tag", "git add"]},
            {"kind": "mcp", "serverName": "acme", "toolName": "search_issues"}, {"kind": "write"}],
            "extra": {"x": [1, 2.5, None, True]}}}, "trailing": "kept"}
    raw = json.dumps(old).encode()
    f.write_bytes(raw)
    r = ca(d, env, "--write")
    assert r.rc == 0 and "Add: commands git commit, git mv\n" in r.out.decode(), r
    assert (f.parent / "permissions-config.json.bak").read_bytes() == raw
    new = json.loads(f.read_bytes())
    want = json.loads(raw)
    want["locations"][k]["tool_approvals"] += [{"kind": "commands", "commandIdentifiers": ["git commit", "git mv"]}] + [
        {"kind": "mcp", "serverName": s, "toolName": t} for s, t in MCPS[1:]]
    assert new == want and list(new) == ["version", "locations", "trailing"]
    assert list(new["locations"]) == ["/elsewhere.invalid/repo", k]
    assert f.read_bytes().endswith(b"}\n")
    after = f.read_bytes()
    assert ca(d, env, "--write").rc == 0 and f.read_bytes() == after


@pytest.mark.checks("copilot-allows/missing-file-created")
def test_missing_file_created(w):
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    assert ca(d, env, "--write").rc == 0
    assert json.loads(f.read_bytes()) == {"locations": {key(d): {"tool_approvals": [
        {"kind": "commands", "commandIdentifiers": ["git add"]}]}}}


@pytest.mark.checks("copilot-allows/home-copilot")
def test_home_copilot(w):
    """COPILOT_HOME unset: ~/.copilot."""
    d, env, _ = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    env = dict(env, COPILOT_HOME=None)
    r = ca(d, env, "--write")
    assert r.rc == 2 and b"no Copilot folder" in r.err and b"start Copilot once first" in r.err, r
    (d.parent / "home/.copilot").mkdir()
    assert ca(d, env, "--write").rc == 0
    assert (d.parent / "home/.copilot/permissions-config.json").is_file()


@pytest.mark.parametrize("raw", [
    pytest.param(b"\xff\xfe{}", id="copilot-allows/malformed-utf8"),
    pytest.param(b"[]", id="copilot-allows/malformed-array"),
    pytest.param(b'{"locations": []}', id="copilot-allows/malformed-locations"),
    pytest.param(b'{"locations": {"/x.invalid": []}}', id="copilot-allows/malformed-entry"),
    pytest.param(b'{"locations": {"/x.invalid": {"tool_approvals": {}}}}', id="copilot-allows/malformed-list"),
    pytest.param(b'{"locations": {"/x.invalid": {"tool_approvals": ["write"]}}}', id="copilot-allows/malformed-item"),
    pytest.param(b'{"locations": {"/x.invalid": {"tool_approvals": [{"kind": "commands", "commandIdentifiers": "git"}]}}}',
                 id="copilot-allows/malformed-identifiers"),
    pytest.param(b'{"locations": {}, "locations": {}}', id="copilot-allows/malformed-duplicate-key"),
    pytest.param(b'{"locations": {"/x.invalid": {"tool_approvals": [{"kind": "mcp", "serverName": [1], "toolName": "x"}]}}}',
                 id="copilot-allows/malformed-server-name"),
    pytest.param(b'{"locations": {"/x.invalid": {"tool_approvals": [{"kind": "mcp", "serverName": "a", "toolName": null}]}}}',
                 id="copilot-allows/malformed-tool-name"),
    pytest.param(b'{"locations": {"/x.invalid": {"tool_approvals": [{"kind": {"k": 1}}]}}}', id="copilot-allows/malformed-kind"),
    pytest.param(b'{"locations": {}, "n": NaN}', id="copilot-allows/malformed-nan"),
])
def test_malformed(raw, tmp_path):
    f = write(tmp_path / "permissions-config.json", raw)
    with pytest.raises(CA.Die, match="(isn't UTF-8 JSON|isn't the shape Copilot writes) .*; nothing written"):
        CA.load(str(f))


@pytest.mark.checks("copilot-allows/surrogate-key")
def test_surrogate_key(tmp_path):
    f = write(tmp_path / "permissions-config.json", b'{"locations": {"/x\\udc80.invalid": {"tool_approvals": []}}}')
    with pytest.raises(CA.Die, match="lone surrogate"):
        CA.load(str(f))


@pytest.mark.parametrize("raw,part", [
    pytest.param(b"{not json", b"isn't UTF-8 JSON", id="copilot-allows/malformed-json"),
    pytest.param(b'{"locations": {}, "x": "\\ud800"}', b"lone surrogate", id="copilot-allows/surrogate-value"),
])
def test_malformed_untouched(raw, part, w):
    """The whole run on a file load refuses: exit 2, the file byte for
    byte, no .bak."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    f.write_bytes(raw)
    for args in ((), ("--write",)):
        r = ca(d, env, *args)
        assert r.rc == 2 and r.out == b"" and r.err.startswith(b"copilot-allows: ") and part in r.err, r
    assert f.read_bytes() == raw and [p.name for p in f.parent.iterdir()] == ["permissions-config.json"]


@pytest.mark.checks("copilot-allows/bad-wiki-settings")
def test_bad_wiki_settings(w):
    d, env, f = w
    write(d / ".claude/settings.json", "{")
    r = ca(d, env, "--write")
    assert r.rc == 2 and b"isn't valid JSON" in r.err and not f.exists(), r


@pytest.mark.parametrize("var", [pytest.param(v, id="copilot-allows/session-" + v) for v in ("CLAUDECODE", "COPILOT_CLI")])
def test_session_refused(var, w):
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    r = ca(d, env, "--write", extra={var: "1"})
    assert r.rc == 2 and b"in a terminal outside Claude Code and Copilot CLI" in r.err and not f.exists(), r


@pytest.mark.parametrize("value", [
    pytest.param("cop", id="copilot-allows/home-relative"),
    pytest.param("/x.invalid/../cop", id="copilot-allows/home-dots"),
    pytest.param("/", id="copilot-allows/home-root"),
    pytest.param("@HOME@", id="copilot-allows/home-is-home"),
    pytest.param("@TMP@", id="copilot-allows/home-above-home"),
])
def test_copilot_home_refused(value, tmp_path, monkeypatch):
    home = posix(tmp_path / "home")
    monkeypatch.setenv("HOME", home)
    monkeypatch.setenv("COPILOT_HOME", value.replace("@HOME@", home).replace("@TMP@", posix(tmp_path)))
    with pytest.raises(CA.Die, match="isn't a folder the wiki guard protects"):
        CA._folder(posix(tmp_path / "w"))


@pytest.mark.checks("copilot-allows/home-is-wiki")
def test_copilot_home_is_wiki(w):
    """The whole run on a folder _folder refuses: exit 2, nothing written."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    r = ca(d, env, "--write", extra={"COPILOT_HOME": posix(d)})
    assert r.rc == 2 and b"isn't a folder the wiki guard protects" in r.err, r
    assert not any(p.name.startswith("permissions-config") for p in (d, d.parent, d.parent / "home") for p in p.iterdir())


@pytest.mark.checks("copilot-allows/copilot-home-name-goes-on")
def test_copilot_home_name_goes_on(w, tmp_path):
    """A folder whose name only starts like home's is no folder above it."""
    d, env, _ = w
    (tmp_path / "home-cop").mkdir()
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    assert ca(d, env, extra={"COPILOT_HOME": posix(tmp_path / "home-cop")}).rc == 1


@pytest.mark.checks("copilot-allows/not-a-wiki")
def test_not_a_wiki(w):
    d, env, _ = w
    (d / "CLAUDE.md").unlink()
    r = ca(d, env)
    assert r.rc == 2 and b"has no CLAUDE.md" in r.err, r


@pytest.mark.parametrize("args", [pytest.param(a, id="copilot-allows/usage-%d" % i)
                                  for i, a in enumerate([["--writ"], ["--write", "x"], ["-w"]])])
def test_usage(args, w):
    d, env, _ = w
    r = ca(d, env, *args)
    assert r.rc == 2 and r.err == b"usage: wiki.py copilot-allows [--write]\n", r


# --- the location key ------------------------------------------------------------

@pytest.mark.checks("copilot-allows/linked-worktree-key")
def test_linked_worktree_key(w, tmp_path):
    """From a linked worktree the key is the main worktree's root."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "x")
    git(d, "worktree", "add", "-q", str(tmp_path / "linked"))
    assert ca(tmp_path / "linked", env, "--write").rc == 0
    assert list(json.loads(f.read_bytes())["locations"]) == [key(d)]


@pytest.mark.checks("copilot-allows/find-key-windows")
def test_find_key_windows():
    """Windows: an existing key in another case or with slashes is the
    same location, kept as written (ntpath's normcase, on every system)."""
    locs = {"C:\\Users\\U\\Wikis\\W": {}, "D:\\other": {}}
    assert CA.find_key(locs, "c:\\users\\u\\wikis\\w", ntpath) == "C:\\Users\\U\\Wikis\\W"
    assert CA.find_key(locs, "C:/Users/U/Wikis/W/", ntpath) == "C:\\Users\\U\\Wikis\\W"
    assert CA.find_key(locs, "C:\\Users\\U\\Wikis\\W2", ntpath) == "C:\\Users\\U\\Wikis\\W2"


@pytest.mark.checks("copilot-allows/key-case-windows")
@pytest.mark.skipif(not IS_WIN, reason="the native normcase is Windows'")
def test_key_case_windows(w):
    """On Windows the run itself matches the key ignoring case."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    spelled = key(d).upper()
    f.write_text(json.dumps({"locations": {spelled: {"tool_approvals": []}}}), encoding="utf-8")
    assert ca(d, env, "--write").rc == 0
    assert list(json.loads(f.read_bytes())["locations"]) == [spelled]


# --- through the call form ---------------------------------------------------------

@pytest.mark.checks("copilot-allows/call-form")
def test_call_form(w, run):
    """A real process: the dry run's output and exit code."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    r = run([sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "copilot-allows"], cwd=d,
            env=dict(env, CLAUDECODE=None, COPILOT_CLI=None))
    assert r.rc == 1 and b"Add: commands git add" in r.out and not f.exists(), r


# --- review fixes: denies, surrogates, runners, write failures, modes --------------

@pytest.mark.checks("copilot-allows/user-deny-covers")
def test_user_deny_covers(w):
    """A deny in ~/.claude/settings.json covers too."""
    d, env, _ = w
    write(d / ".claude/settings.json", settings(["Bash(git *)"]))
    write(d.parent / "home/.claude/settings.json", settings(deny=["Bash(git push *)"]))
    r = ca(d, env)
    assert r.rc == 0 and "`git:*` would also approve the deny Bash(git push *)" in r.out.decode(), r


@pytest.mark.parametrize("rule", [
    pytest.param(r, id="copilot-allows/runner-" + r.split("(")[1].split(" ")[0])
    for r in ("PowerShell(CMD *)", "Bash(py:*)", "Bash(uv *)", "Bash(perl *)", "Bash(python3.12 *)",
              "Bash(pythonw *)", "PowerShell(Python.EXE *)", "Bash(node22 *)", "Bash(ssh *)", "Bash(find *)",
              "Bash(make *)", "Bash(wsl *)", "Bash(java *)")])
def test_runner_skipped(rule):
    """Each way a runner is written (upper case, :*, a version, .exe), and
    the names test_runners_cover_guard_wrappers doesn't pin."""
    assert CA.map_allow(rule) == (None, "runs another command: Copilot asks")


@pytest.mark.checks("copilot-allows/mcp-denied")
def test_mcp_denied(w):
    """An mcp item another instance's reader_deny names, or a settings MCP
    deny (exact, server alone, server's every tool; the wiki's or the
    user's), gives no approval."""
    d, env, _ = w
    write(d / (INST + "tracker.md"), TRACKER)
    write(d / (INST + "other.md"), TRACKER.replace("key: tracker", "key: other").replace(
        "  - mcp:acme/write_issue\n", "  - mcp:acme/run_read\n"))
    write(d / ".claude/settings.json", settings(deny=["mcp__cp_only"]))
    write(d / ".claude/settings.local.json", settings(deny=["mcp__atl-rovo__*"]))
    write(d.parent / "home/.claude/settings.json", settings(deny=["mcp__acme__search_issues"]))
    r = ca(d, env)
    out = r.out.decode()
    assert r.rc == 0 and "Add: mcp" not in out, r
    for line in ("Skip: mcp:acme/run_read (in the reader_deny of instance other)",
                 "Skip: mcp:cp_only/list_projects (denied in the settings: mcp__cp_only)",
                 "Skip: mcp:atl-rovo/links (denied in the settings: mcp__atl-rovo__*)",
                 "Skip: mcp:acme/search_issues (denied in the settings: mcp__acme__search_issues)"):
        assert line in out, out


@pytest.mark.checks("copilot-allows/mcp-deny-case")
def test_mcp_deny_case(w):
    """A settings MCP deny matches its item ignoring case: it only drops more."""
    d, env, _ = w
    write(d / (INST + "tracker.md"), TRACKER)
    write(d / ".claude/settings.json", settings(deny=["mcp__ACME__Search_Issues", "MCP__Cp_Only"]))
    out = ca(d, env).out.decode()
    assert "Skip: mcp:acme/search_issues (denied in the settings: mcp__ACME__Search_Issues)" in out, out
    assert "Skip: mcp:cp_only/list_projects (denied in the settings: MCP__Cp_Only)" in out, out
    assert "Add: mcp acme/run_read\n" in out, out


@pytest.mark.checks("copilot-allows/mcp-extra-key")
def test_mcp_extra_key(w):
    """An mcp entry with a key of its own is the same approval."""
    d, env, f = w
    write(d / (INST + "tracker.md"), TRACKER)
    have = [{"kind": "mcp", "serverName": s, "toolName": t, "extra": 1} for s, t in MCPS]
    f.write_text(json.dumps({"locations": {key(d): {"tool_approvals": have}}}), encoding="utf-8")
    r = ca(d, env, "--write")
    assert r.rc == 0 and "Up to date" in r.out.decode(), r


@pytest.mark.checks("copilot-allows/surrogate-path")
@pytest.mark.skipif(IS_WIN or sys.platform == "darwin", reason="a folder name that isn't UTF-8 needs Linux")
def test_surrogate_path(tmp_path):
    """A wiki path that isn't UTF-8 can't be a key."""
    raw = os.path.join(os.fsencode(tmp_path), b"w\xff")
    os.mkdir(raw)
    git(os.fsdecode(raw), "init", "-q")
    with pytest.raises(CA.Die, match="isn't UTF-8"):
        CA.location_key(os.fsdecode(raw))


def _posix_chmod():
    return not IS_WIN and os.geteuid() != 0


@pytest.mark.checks("copilot-allows/write-refused")
@pytest.mark.skipif(not _posix_chmod(), reason="chmod has no effect (Windows, or root)")
def test_write_refused(w):
    """A read-only Copilot folder: exit 2 naming the file, nothing changed."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    f.write_bytes(b'{"locations": {}}')
    os.chmod(f.parent, 0o500)
    try:
        r = ca(d, env, "--write")
    finally:
        os.chmod(f.parent, 0o700)
    assert r.rc == 2 and b"can't write " in r.err and b"permissions-config.json" in r.err, r
    assert f.read_bytes() == b'{"locations": {}}' and [p.name for p in f.parent.iterdir()] == ["permissions-config.json"]


@pytest.mark.checks("copilot-allows/replace-refused")
def test_replace_refused(w, monkeypatch):
    """os.replace refused (Windows, while Copilot holds the file): exit 2,
    the file unchanged, the temp file gone."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    f.write_bytes(b'{"locations": {}}')

    def refuse(a, b):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(CA.os, "replace", refuse)
    r = ca(d, env, "--write")
    assert r.rc == 2 and b"can't write " in r.err and b"it is unchanged" in r.err, r
    assert f.read_bytes() == b'{"locations": {}}'
    assert sorted(p.name for p in f.parent.iterdir()) == ["permissions-config.json", "permissions-config.json.bak"]


@pytest.mark.checks("copilot-allows/mode-kept")
@pytest.mark.skipif(IS_WIN, reason="POSIX modes")
def test_mode_kept(w):
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    f.write_bytes(b'{"locations": {}}')
    os.chmod(f, 0o640)
    assert ca(d, env, "--write").rc == 0
    assert f.stat().st_mode & 0o7777 == 0o640
    assert (f.parent / "permissions-config.json.bak").stat().st_mode & 0o7777 == 0o640


@pytest.mark.checks("copilot-allows/copilot-home-realpath")
@pytest.mark.skipif(IS_WIN, reason="a symlink needs privileges on Windows")
def test_copilot_home_realpath(w, tmp_path):
    """Home through a symlink: COPILOT_HOME at home's real folder is home."""
    d, env, _ = w
    (tmp_path / "real-home").mkdir()
    os.symlink(tmp_path / "real-home", tmp_path / "link-home")
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    r = ca(d, env, extra={"HOME": posix(tmp_path / "link-home"), "COPILOT_HOME": posix(tmp_path / "real-home")})
    assert r.rc == 2 and b"isn't a folder the wiki guard protects" in r.err, r


# --- report: wiki-check's line (#311); wiki-check's own cases are in test_wiki_check.py

def _report(d, env):
    got = []
    call_main(lambda: got.append(CA.report(posix(d), CA.contract.PLUGIN)), None, cwd=d, env=env)
    return got[0]


@pytest.mark.checks("copilot-allows/report-levels")
def test_report_levels(w):
    """None without a Copilot folder; INFO with the count and the line;
    OK once written; nothing written by the report itself."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    write(d / (INST + "tracker.md"), TRACKER)
    assert _report(d, dict(env, COPILOT_HOME=posix(d.parent / "none"))) == []
    (lvl, text, fix), = _report(d, dict(env, CLAUDECODE="1"))
    assert lvl == "INFO" and fix == "" and text.startswith("Copilot's saved approvals lack 5 approvals the wiki's "
                                                           "allows and bindings give; Copilot will ask for them."), text
    assert text.endswith("copilot-allows --write`") and "scripts/wiki.py' copilot-allows" in text, text
    assert not f.exists()
    assert ca(d, env, "--write").rc == 0
    # The path with forward slashes, as COPILOT_HOME and home are given (contract.expand), on Windows too.
    assert _report(d, env) == [("OK", "Copilot's saved approvals (%s) have the wiki's allows" % posix(f), "")]


@pytest.mark.parametrize("extra", [
    pytest.param({"COPILOT_HOME": "relative/cop"}, id="copilot-allows/report-bad-copilot-home"),
    pytest.param({"HOME": None}, id="copilot-allows/report-no-home"),
])
def test_report_refusal(extra, w):
    """A refusal of the command's is an INFO line, never an exception."""
    d, env, _ = w
    env = dict(env, COPILOT_HOME=None, **extra) if "HOME" in extra else dict(env, **extra)
    (lvl, text, _), = _report(d, env)
    assert lvl == "INFO" and text.startswith("Copilot's saved approvals can't be compared with the wiki's allows: "), text


@pytest.mark.checks("copilot-allows/report-bad-settings")
def test_report_bad_settings(w):
    d, env, f = w
    write(d / ".claude/settings.json", "{")
    (lvl, text, _), = _report(d, env)
    assert lvl == "INFO" and "isn't valid JSON" in text and not f.exists(), text


@pytest.mark.checks("copilot-allows/report-one", "copilot-allows/report-nothing-no-file",
                    "copilot-allows/report-nothing-with-file")
def test_report_count_and_nothing(w):
    """One missing approval in the singular. Nothing to add and no file: no
    line; nothing to add and a file: OK."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    (_, text, _), = _report(d, env)
    assert text.startswith("Copilot's saved approvals lack 1 approval the wiki's allows and bindings give;"), text
    write(d / ".claude/settings.json", settings(["Read(notes/**)"]))
    assert _report(d, env) == []
    f.write_text('{"locations": {}}', encoding="utf-8")
    assert [lvl for lvl, _, _ in _report(d, env)] == ["OK"]


@pytest.mark.checks("copilot-allows/report-malformed-approval")
def test_report_malformed_approval(w):
    """An approval whose serverName isn't a string: INFO, no exception."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    raw = json.dumps({"locations": {key(d): {"tool_approvals": [{"kind": "mcp", "serverName": [1], "toolName": "x"}]}}})
    f.write_text(raw, encoding="utf-8")
    (lvl, text, _), = _report(d, env)
    assert lvl == "INFO" and "isn't the shape Copilot writes" in text, text
    assert f.read_text(encoding="utf-8") == raw


@pytest.mark.checks("copilot-allows/git-bash-copilot-home")
def test_git_bash_copilot_home(w, monkeypatch):
    """A folder sourcelib.native can't open (on Windows a drive-less /x) is
    a refusal of the command, exit 2, and an INFO line in the report."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git add *)"]))
    real = CA.sourcelib.native

    def native(p):
        if p.startswith(posix(f.parent)):
            raise CA.sourcelib.GitBashPath("%s is a Git Bash path, which Python on Windows can't use" % p)
        return real(p)
    monkeypatch.setattr(CA.sourcelib, "native", native)
    r = ca(d, env, "--write")
    assert r.rc == 2 and b"is a Git Bash path" in r.err and b"fix COPILOT_HOME or HOME first" in r.err, r
    (lvl, text, _), = _report(d, env)
    assert lvl == "INFO" and "is a Git Bash path" in text, text
    assert not f.exists()


@pytest.mark.checks("copilot-allows/runners-cover-guard-wrappers")
def test_runners_cover_guard_wrappers():
    """Every word the guard's _CMD_WRAPPERS takes as a command wrapper is a
    runner here (a trailing .exe dropped)."""
    import re
    names = {n.replace("\\.exe", "") for n in re.findall(r"(?<=\|)([a-z][a-z0-9-]*(?:\\\.exe)?)(?=[|)])",
                                                           guard._CMD_WRAPPERS)}
    assert {"env", "stdbuf", "setsid", "watch", "invoke-expression", "cmd"} <= names, names
    assert names - CA.RUNNERS == set()
    for r in ("Bash(stdbuf *)", "Bash(busybox *)", "Bash(nodejs *)", "Bash(lua5.4 *)", "Bash(ts-node *)",
              "PowerShell(mshta *)", "PowerShell(cscript.exe *)"):
        assert CA.map_allow(r) == (None, "runs another command: Copilot asks"), r


@pytest.mark.checks("copilot-allows/reader-deny-unresolved-type")
def test_reader_deny_unresolved_type(w):
    """A reader_deny counts from every instance, also one whose type doesn't
    resolve, and with one pair of quotes off, as the guard reads it."""
    d, env, _ = w
    write(d / (INST + "tracker.md"), TRACKER)
    write(d / (INST + "ghost.md"), "---\nkey: ghost\ntype: no-such-type\nreader_deny:\n"
          "  - mcp:acme/search_issues\n  - 'mcp:acme/run_read'\n---\n")
    out = ca(d, env).out.decode()
    assert "Skip: mcp:acme/search_issues (in the reader_deny of instance ghost)" in out, out
    assert "Skip: mcp:acme/run_read (in the reader_deny of instance ghost)" in out, out


@pytest.mark.checks("copilot-allows/bad-user-settings")
def test_bad_user_settings(w):
    """An invalid ~/.claude/settings.json is refused (its denies would be
    lost): exit 2, nothing written; the report says so."""
    d, env, f = w
    write(d / ".claude/settings.json", settings(["Bash(git *)"]))
    write(d.parent / "home/.claude/settings.json", '{"permissions": {"deny": ["Bash(git push *)"]}')
    r = ca(d, env, "--write")
    assert r.rc == 2 and b"settings.json isn't valid JSON" in r.err and not f.exists(), r
    (lvl, text, _), = _report(d, env)
    assert lvl == "INFO" and "settings.json isn't valid JSON" in text, text


@pytest.mark.parametrize("shown,nt,want", [
    pytest.param("/d/a/wt/plugins/wiki", True, "`py -3 -I -S -X utf8 'D:/a/wt/plugins/wiki/scripts/wiki.py' copilot-allows "
                 "--write`", id="copilot-allows/line-git-bash-path"),
    pytest.param("D:\\a\\wt\\plugins\\wiki", True, "`py -3 -I -S -X utf8 'D:/a/wt/plugins/wiki/scripts/wiki.py' "
                 "copilot-allows --write`", id="copilot-allows/line-windows-path"),
    pytest.param("/x.invalid/plugins/wiki", False, "`python3 -I -S -X utf8 '/x.invalid/plugins/wiki/scripts/wiki.py' "
                 "copilot-allows --write`", id="copilot-allows/line-posix-path"),
])
def test_terminal_line(shown, nt, want, monkeypatch):
    """The line names the plugin as the session context's {wiki} line does:
    a Git Bash /d/... as D:/..., never as Python on Windows can't run it."""
    monkeypatch.setattr(os, "name", "nt" if nt else "posix")
    assert CA.terminal_line(shown) == want
