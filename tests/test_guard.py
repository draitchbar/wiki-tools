"""The guard (guard.py): every hook fixture, the hooks.json command, and the
guard failing closed on broken source files (formerly the guard-fixtures and
guard-broken sections of run-tests.sh).

Fixtures live in tests/fixtures/<group>/<pass|block|ask>-<case>.json (group
push or guard). "pass" expects exit 0 and no output, "block" 2, "ask" exit 0
and the "ask" reply on stdout (hookjson.ask); a <case>.msg beside it holds
the exact message (for "ask", the reply's reason) (@PLUGIN@ the plugin folder as bash prints it,
@PLUGIN_DRIVE@ as Claude Code substitutes it on Windows, C:/...; @WIKI@ the
test wiki). They run on a copy of tests/guard-wiki with HOME=/home/u, the
home the fixtures use, in-process in both modes. A few chosen fixtures
(BOUNDARY) and the launcher tests below run through hooks.json's command and
py-launch.sh, in both modes (docs/adr.md, 6).
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import contract
import guard
import hookjson
import pytest

from conftest import (BASH, IS_WIN, PLUGIN, PLUGIN_BASH, PLUGIN_P, SCRIPTS, TESTS, boundary_run, call_main,
                      copytree, home_env, hooks_guard_command, msys, norm, posix, write)

FIXTURES = TESTS / "fixtures"
GUARD_WIKI = TESTS / "guard-wiki"


def subst(text, wiki):
    return (text.replace("@PLUGIN_DRIVE@", PLUGIN_P).replace("@PLUGIN@", PLUGIN_BASH)
            .replace("@WIKI@", wiki))


@pytest.fixture
def gw(tmp_path):
    return copytree(GUARD_WIKI, tmp_path / "gw")


def _fixture_params():
    out = []
    for f in sorted(FIXTURES.glob("*/*.json")):
        case = f.stem
        if case.startswith(("pass-", "block-", "ask-")):
            out.append(pytest.param(f, id="%s/%s" % (f.parent.name, case)))
    return out


def _message(r, wiki):
    return norm(r.err.decode("utf-8", errors="surrogateescape").rstrip("\n"), wiki)


@pytest.mark.parametrize("fixture", _fixture_params())
def test_fixture(fixture, gw, guard_run):
    _check_fixture(fixture, gw, guard_run)


def _check_fixture(fixture, gw, guard_run, launcher=False):
    wiki = str(gw).replace("\\", "/")
    data = subst(fixture.read_bytes().decode("utf-8"), wiki)
    r = guard_run(data, wiki, launcher=launcher)
    assert r.rc == (2 if fixture.stem.startswith("block-") else 0), r
    got = _message(r, wiki)
    if r.rc == 0:
        # A pass prints nothing; an ask prints only its reply.
        assert r.err == b"", r
        if fixture.stem.startswith("ask-"):
            got = _ask_reason(r)
        else:
            assert r.out == b"", r
    # The message, when a <case>.msg is beside it: same guard run.
    msg = fixture.with_suffix(".msg")
    if msg.is_file():
        want = subst(msg.read_bytes().decode("utf-8"), wiki).rstrip("\n")
        assert norm(got, wiki) == norm(want, wiki)


# The fixtures that also cross the process boundary (hooks.json's command,
# sh, py-launch.sh, Python's stdin/stdout/stderr), in both modes: each covers
# something the boundary can break that the in-process run can't see.
BOUNDARY = [
    # A refusal: exit 2 and the message on stderr.
    ("refusal", "push/block-git-push"),
    # An allow: exit 0, nothing on stdout or stderr.
    ("allow", "guard/pass-ordinary-bash"),
    # Non-ASCII in the command and in the reply: stdin and stdout encodings.
    ("non-ascii", "guard/ask-save-sh-allow-non-ascii"),
    # Quotes, $( ) and a subshell word in the command: no shell expands the input.
    ("quoting", "guard/block-claude-subst"),
    # A PowerShell form: & "$env:..." with backslashes, the Windows tool.
    ("powershell", "guard/pass-powershell-user-skill-env"),
    # The longest input (over 2,000 characters), read whole from stdin.
    ("long-input", "guard/block-save-sh-allow-too-long"),
    # A path rule: Write under a protected root, HOME passed through bash.
    ("path-rule", "guard/block-write-into-root"),
    # An MCP tool, refused, with its message.
    ("mcp", "push/block-mcp-github-push-files"),
]


@pytest.mark.parametrize("fixture", [pytest.param(FIXTURES / (f + ".json"), id="py-launch/boundary-" + n)
                                     for n, f in BOUNDARY])
def test_boundary(fixture, gw, guard_run):
    """The chosen fixtures through hooks.json's command, whatever --e2e
    says: same exit code, output and message as in-process."""
    _check_fixture(fixture, gw, guard_run, launcher=True)


def _ask_reason(r):
    """The reason of the "ask" reply on r's stdout, which holds nothing else."""
    reply = json.loads(r.out)
    reason = reply["hookSpecificOutput"].pop("permissionDecisionReason")
    assert reply == {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask"}}
    return reason


@pytest.mark.parametrize("msg", [pytest.param(m, id="fixtures/%s has a fixture" % m.name)
                                 for m in sorted(FIXTURES.glob("*/*.msg"))])
def test_message_has_fixture(msg):
    """Every message is checked (test_fixture): a pass-, block- or ask- fixture beside it."""
    assert msg.with_suffix(".json").is_file() and msg.stem.startswith(("pass-", "block-", "ask-"))


# --- the checks: an ordered list, each one tested -------------------------

@pytest.mark.checks("guard/no-push-first")
def test_no_push_first():
    """git push is checked before anything else can decide."""
    assert guard.CHECKS[0] is guard.no_push


# Saving on (.claude/settings.wiki.json in the working tree, "save":
# {"enabled": true}): the push refusals name /wiki:save; only the wording changes. Any
# other content, or a file that can't be read, keeps the old message. The
# gh refusal never changes.
SAVE_ON = b'{"save": {"enabled": true, "url": "https://example.com/wiki.git", "base": "main"}}'
SAVE_HINT = [
    ("git-push", "push/block-git-push", True),
    ("mcp-github", "push/block-mcp-github-push-files", True),
    ("gh-api", "guard/block-gh-api-put", False),
]
SAVE_CONFIGS = [
    ("on", SAVE_ON, True),
    ("absent", None, False),
    ("other-sections", b'{"later": {"x": 1}, "save": {"enabled": true}}', True),
    ("off", b'{"save": {"enabled": false, "url": "https://example.com/wiki.git"}}', False),
    ("enabled-string", b'{"save": {"enabled": "true"}}', False),
    ("not-object", b'[{"save": {"enabled": true}}]', False),
    ("save-not-object", b'{"save": [{"enabled": true}]}', False),
    # The old, flat format: saving is off, so is the hint.
    ("flat", b'{"enabled": true, "url": "https://example.com/wiki.git", "base": "main"}', False),
    ("truncated", SAVE_ON[:20], False),
    ("not-utf8", b'{"save": {"enabled": true}, "x": "\xff"}', False),
    ("deep", b"[" * 5000 + b"]" * 5000, False),
    ("folder", "folder", False),
    # A FIFO, which open() would wait on (the guard checks for a regular file).
    ("fifo", "fifo", False),
]


@pytest.mark.parametrize("fixture,named,config", [
    pytest.param(f, named and on, config, id="guard/save-hint-%s-%s" % (case, cname))
    for case, f, named in SAVE_HINT for cname, config, on in SAVE_CONFIGS])
def test_save_hint(fixture, named, config, gw, guard_run):
    wiki = str(gw).replace("\\", "/")
    path = gw / ".claude" / "settings.wiki.json"
    if config == "folder":
        path.mkdir(parents=True)
    elif config == "fifo":
        if not hasattr(os, "mkfifo"):
            pytest.skip("no FIFOs here")
        path.parent.mkdir(parents=True, exist_ok=True)
        os.mkfifo(path)
    elif config is not None:
        write(path, config)
    r = guard_run(subst((FIXTURES / (fixture + ".json")).read_text(encoding="utf-8"), wiki), wiki)
    assert r.rc == 2
    want = (FIXTURES / (fixture + ".msg")).read_text(encoding="utf-8").rstrip("\n")
    assert _message(r, wiki) == norm(want + (" Or run /wiki:save." if named else ""), wiki)


def _deciding_check(data, wiki):
    """The name of the check that refuses the hook input data, "" if none
    (in-process, on the test wiki, with HOME=/home/u as the fixtures)."""
    got = []

    def run():
        call = hookjson.parse(data.encode("utf-8"))
        if call is not None:
            check = guard.decide(call)[0]
            got.append(check.__name__ if check else "")
    call_main(run, None, env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": wiki})
    return got[0] if got else ""


@pytest.mark.checks("guard/every-check-has-a-fixture")
def test_every_check_has_a_fixture(gw):
    """Each check in CHECKS refuses at least one block- fixture (the broken
    source files of test_fail_closed for broken_sources), so a removed or
    reordered check shows in the fixtures."""
    wiki = str(gw).replace("\\", "/")
    hit = {_deciding_check(subst(f.read_text(encoding="utf-8"), wiki), wiki)
           for f in sorted(FIXTURES.glob("*/block-*.json"))}
    BROKEN["instance-no-frontmatter"](gw)
    hit.add(_deciding_check(ORDINARY, wiki))
    missing = [c.__name__ for c in guard.CHECKS if c.__name__ not in hit]
    assert not missing


def _parsed(path):
    call = hookjson.parse((FIXTURES / path).read_bytes())
    return {k: getattr(call, k) for k in hookjson.HookCall.__slots__}


@pytest.mark.parametrize("path,want", [
    pytest.param("guard/pass-ordinary-bash.json", dict(
        kind="shell", shell="bash", command="pdftotext -layout contract.pdf /tmp/c.txt", paths=(),
        contents=("", ""), pattern=" ", subagent="", cwd="/home/u/wikis/mywiki", tool="Bash", inputs={}),
        id="hookjson/parse-bash"),
    pytest.param("guard/block-powershell-multiline.json", dict(
        kind="shell", shell="powershell", command="Get-Date;proton-drive ls", paths=(),
        contents=("", ""), pattern=" ", subagent="", cwd="C:\\Users\\u\\wikis\\mywiki",
        tool="PowerShell", inputs={}),
        id="hookjson/parse-powershell"),
    pytest.param("guard/block-edit-helper-content.json", dict(
        kind="write", shell="", command="", paths=("/home/u/wikis/mywiki/tool.py",),
        contents=("", "", 'os.system("proton-drive fs trash /x")'), pattern=" ", subagent="",
        cwd="/home/u/wikis/mywiki", tool="Edit", inputs={}),
        id="hookjson/parse-edit"),
    pytest.param("guard/block-write-no-path.json", dict(
        kind="write", shell="", command="", paths=(), contents=("x", "", ""), pattern=" ",
        subagent="", cwd="/home/u/wikis/mywiki", tool="Write", inputs={}),
        id="hookjson/parse-write-no-path"),
    pytest.param("guard/block-codebase-grep-main.json", dict(
        kind="read", shell="", command="", paths=("/home/u/src/components",), contents=("", ""),
        pattern="foo ", subagent="", cwd="/home/u/wikis/mywiki", tool="Grep", inputs={}),
        id="hookjson/parse-grep"),
    pytest.param("guard/pass-codebase-read-agent.json", dict(
        kind="read", shell="", command="", paths=("/home/u/src/components/app/A.java",),
        contents=("", ""), pattern=" ", subagent="a1", cwd="/home/u/wikis/mywiki", tool="Read", inputs={}),
        id="hookjson/parse-read-subagent"),
    # An MCP call: only its top-level string inputs, for the reader limits.
    pytest.param("guard/block-mcp-reader-dispatch-other.json", dict(
        kind="mcp", shell="", command="", paths=(), contents=(), pattern=" ", subagent="",
        cwd="/home/u/wikis/mywiki", tool="mcp__claude_ai_Atlassian_MCP__executeRead",
        inputs={"name": "getConfluencePage", "cloudId": "c1"}),
        id="hookjson/parse-mcp"),
])
def test_parse(path, want):
    assert _parsed(path) == want


@pytest.mark.checks("hookjson/parse-multiedit")
def test_parse_multiedit():
    data = _bash_input("MultiEdit", {"file_path": "/home/u/wikis/mywiki/a.py", "edits": [
        {"old_string": "a", "new_string": "b\tc"}, {"old_string": "d", "new_string": "e\nf"}]})
    call = hookjson.parse(data.encode("utf-8"))
    assert (call.kind, call.paths, call.contents) == ("write", ("/home/u/wikis/mywiki/a.py",),
                                                      ("", "", "", "b c", "e;f"))


@pytest.mark.parametrize("path", [pytest.param(p, id="hookjson/parse-none-" + p.split("/")[1][:-5])
                                  for p in ("push/block-non-string-command.json",
                                            "push/block-malformed.json")])
def test_parse_none(path):
    assert hookjson.parse((FIXTURES / path).read_bytes()) is None


@pytest.mark.parametrize("tool,ti,want", [
    pytest.param("WebFetch", {"url": "https://example.com"}, ("harmless", "", ""),
                 id="hookjson/parse-harmless"),
    pytest.param("mcp__example__search", {"query": "x"}, ("mcp", "", ""), id="hookjson/parse-kind-mcp"),
    pytest.param("LSP", {"file_path": "/home/u/src/components/A.java"}, ("unknown", "", ""),
                 id="hookjson/parse-unknown"),
    pytest.param("Monitor", {"command": "tail -f log.txt", "timeout_ms": 1000},
                 ("shell", "bash", "tail -f log.txt"), id="hookjson/parse-monitor"),
    pytest.param("Monitor", {"ws": {"url": "wss://example.com/x", "protocols": ["a"]}},
                 ("harmless", "", ""), id="hookjson/parse-monitor-ws"),
    pytest.param("Monitor", {"description": "x"}, ("shell", "bash", ""),
                 id="hookjson/parse-monitor-neither"),
])
def test_parse_kind(tool, ti, want):
    call = hookjson.parse(_bash_input(tool, ti).encode())
    assert (call.kind, call.shell, call.command) == want


@pytest.mark.checks("hookjson/parse-notebook-edit")
def test_parse_notebook_edit():
    call = hookjson.parse(_bash_input("NotebookEdit", {
        "notebook_path": "/home/u/wikis/mywiki/a.ipynb", "new_source": "x = 1", "cell_id": "c1",
        "cell_type": "code", "edit_mode": "replace"}).encode())
    assert (call.kind, call.paths, call.contents) == ("write", ("/home/u/wikis/mywiki/a.ipynb",),
                                                      ("", "x = 1", ""))


# Tools the guard doesn't check may carry any JSON under the keys it reads
# for the others; tools it checks may not.
ODD_INPUT = {"content": [{"type": "text", "text": "x"}], "path": 3, "command": {"a": 1},
             "pattern": None, "new_string": ["x"]}


@pytest.mark.parametrize("tool,parsed", [
    pytest.param("mcp__example__write_page", True, id="hookjson/parse-mcp-non-string"),
    pytest.param("TodoWrite", True, id="hookjson/parse-harmless-non-string"),
    pytest.param("NoSuchTool", True, id="hookjson/parse-unknown-non-string"),
    pytest.param("Bash", False, id="hookjson/parse-shell-non-string"),
    pytest.param("Write", False, id="hookjson/parse-write-non-string"),
    pytest.param("Grep", False, id="hookjson/parse-read-non-string"),
])
def test_parse_non_string(tool, parsed):
    assert (hookjson.parse(_bash_input(tool, ODD_INPUT).encode()) is not None) == parsed


@pytest.mark.parametrize("tool,want", [
    pytest.param("mcp__example__write_page", 0, id="guard/mcp-non-string-input"),
    pytest.param("TodoWrite", 0, id="guard/harmless-non-string-input"),
    pytest.param("NoSuchTool", 2, id="guard/unknown-non-string-input"),
])
def test_non_string_input(tool, want, gw, guard_run):
    assert guard_run(_bash_input(tool, ODD_INPUT), str(gw)).rc == want


@pytest.mark.checks("hookjson/harmless-list")
def test_harmless_list():
    """No tool that runs commands, writes or reads files is on the list."""
    assert not hookjson.HARMLESS & {"Bash", "PowerShell", "Monitor", "Write", "Edit", "MultiEdit",
                                    "NotebookEdit", "Read", "Grep", "Glob", "LSP"}


@pytest.mark.checks("hookjson/harmless-names")
def test_harmless_names():
    """The built-in tools a wiki session uses stay allowed, current names and
    legacy ones. One payload of each kind runs through the guard as a
    fixture: pass-harmless-tool, pass-real-agent, pass-task-legacy-agent."""
    assert {"Agent", "Skill", "TaskCreate", "ToolSearch", "EnterWorktree", "ExitWorktree", "TodoWrite",
            "Task", "BashOutput", "KillShell"} <= hookjson.HARMLESS


# --- hooks.json: one guard command, run as Claude Code runs it ------------

HOOKS = (PLUGIN / "hooks" / "hooks.json").read_text()


@pytest.mark.checks("py-launch/hooks-json-guard")
def test_hooks_json_guard():
    assert hooks_guard_command()


@pytest.mark.checks("py-launch/hooks-json-matcher")
def test_hooks_json_matcher():
    matchers = [h["matcher"] for h in json.loads(HOOKS)["hooks"]["PreToolUse"]]
    assert matchers == ["*"]


@pytest.mark.checks("hooks-json/sync-status-matcher")
def test_hooks_json_sync_status_matcher():
    """The sync status (and its open-questions reminder) runs at startup and
    after /clear, not on resume or compaction."""
    groups = [g for g in json.loads(HOOKS)["hooks"]["SessionStart"]
              if any("sync-status.sh" in h["command"] for h in g["hooks"])]
    assert [g.get("matcher") for g in groups] == ["startup|clear"]


@pytest.mark.parametrize("tool,ti,want", [
    pytest.param("Monitor", {"command": "git push"}, 2, id="py-launch/hooks-json-monitor-push"),
    pytest.param("Monitor", {"ws": {"url": "wss://example.com/x"}}, 0, id="py-launch/hooks-json-monitor-ws"),
    pytest.param("NotebookEdit", {"notebook_path": "/home/u/Scans/a.ipynb", "new_source": "x"}, 2,
                 id="py-launch/hooks-json-notebook-edit-root"),
    pytest.param("mcp__example__search", {"query": ["x"]}, 0, id="py-launch/hooks-json-mcp"),
    pytest.param("WebSearch", {"query": "x"}, 0, id="py-launch/hooks-json-harmless"),
    pytest.param("LSP", {"file_path": "/home/u/src/components/A.java"}, 2,
                 id="py-launch/hooks-json-unknown"),
])
def test_hooks_json_every_tool(tool, ti, want, gw, guard_run):
    """The matcher sends every tool to the guard; through hooks.json's
    command, whatever --e2e says."""
    assert guard_run(_bash_input(tool, ti), str(gw), launcher=True).rc == want


@pytest.mark.checks("py-launch/hooks-json-guard-once")
def test_hooks_json_guard_once():
    assert sum("py-launch" in ln for ln in HOOKS.splitlines()) == 1


def _shell(name):
    """sh, bash or dash as Claude Code would find it, or None."""
    if IS_WIN:
        p = Path(BASH).parent / (name + ".exe")
        return str(p) if p.is_file() else None
    return shutil.which(name)


# Claude Code runs hook commands with sh, which on Linux is often dash: its
# "." ignores arguments, so the command sources the launcher only under bash
# and otherwise runs it with bash (found 2026-11-07 in a real session).
@pytest.mark.parametrize("sh,cmd,want", [
    pytest.param(sh, cmd, want, id="py-launch/hooks-json-under-%s-%s" % (sh, kind))
    for sh in ("sh", "bash", "dash")
    for kind, cmd, want in (("push", "git push", 2), ("pass", "ls", 0))])
def test_hooks_json_under_shell(sh, cmd, want, run, gw, tmp_path):
    exe = _shell(sh)
    if not exe:
        pytest.skip("no %s" % sh)
    data = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": "/tmp"})
    r = run([exe, "-c", hooks_guard_command()], input=data.encode(), merged=True,
            env={"CLAUDE_PLUGIN_ROOT": PLUGIN_BASH, "CLAUDE_PLUGIN_DATA": str(tmp_path / "pdata"),
                 "CLAUDE_PROJECT_DIR": str(gw)})
    assert r.rc == want, r
    if want == 2:
        assert r.merged.startswith(b"wiki guard: git push is not allowed")
    else:
        assert r.merged == b""


@pytest.mark.checks("guard/crash-blocks")
def test_crash_blocks(run, gw, tmp_path):
    """guard.py's last resort: an exception blocks (exit 2), never passes.
    A copy of the plugin whose hookjson.parse raises."""
    plug = copytree(PLUGIN, tmp_path / "plug")
    hj = plug / "scripts" / "hookjson.py"
    write(hj, hj.read_text() + "\n\ndef parse(data):\n    raise RuntimeError('boom')\n")
    r = run(["bash", "-c", hooks_guard_command()], merged=True, input=b'{"tool_name":"Bash"}',
            env={"CLAUDE_PLUGIN_ROOT": str(plug).replace("\\", "/"),
                 "CLAUDE_PLUGIN_DATA": str(tmp_path / "pdata"), "CLAUDE_PROJECT_DIR": str(gw)})
    assert r.rc == 2
    assert b"guard.py failed (RuntimeError); refusing (fail closed)." in r.merged


# --- a plugin that runs from a git clone (the cloud setup script's) --------

def _clone_cases():
    """(id, git clone?, tool, input with @TOP@ the clone, want). Reads of the
    clone follow the plugin root's rules: refused in a shell command (its
    text names a protected path), allowed through Read."""
    top, plug = "@TOP@", "@TOP@/plugins/wiki"
    return [
        ("checkout", True, "Bash", {"command": "git -C %s checkout x" % top}, 2),
        ("git-dir", True, "Bash", {"command": "git --git-dir=%s/.git reset --hard x" % top}, 2),
        ("rev-parse", True, "Bash", {"command": "git -C %s rev-parse --short HEAD" % top}, 2),
        ("tilde", True, "Bash", {"command": "git -C ~/clone checkout x"}, 2),
        ("write-git", True, "Write", {"file_path": top + "/.git/HEAD", "content": "x"}, 2),
        ("write-top", True, "Edit", {"file_path": top + "/README.md", "old_string": "a",
                                     "new_string": "b"}, 2),
        ("read-git-head", True, "Read", {"file_path": top + "/.git/HEAD"}, 0),
        ("ordinary", True, "Bash", {"command": "git status"}, 0),
        ("core-script", True, "Bash", {"command": "bash %s/scripts/sources.sh list" % plug}, 0),
        ("no-git", False, "Bash", {"command": "git -C %s checkout x" % top}, 0),
    ]


@pytest.mark.parametrize("git_clone,tool,ti,want", [
    pytest.param(*c[1:], marks=pytest.mark.checks("guard/clone-" + c[0]), id=c[0])
    for c in _clone_cases()])
def test_plugin_clone(git_clone, tool, ti, want, run, gw, tmp_path):
    """The guard of a plugin at <top>/plugins/wiki, <top> a git clone (it
    has .git): <top> is protected as the plugin folder is, so a session
    can't check out another commit or edit .git/ to change its own guard.
    Run through hooks.json's command from a copy of the plugin."""
    top = tmp_path / "clone"
    plug = copytree(PLUGIN, top / "plugins" / "wiki")
    if git_clone:
        (top / ".git").mkdir()
    data = json.dumps({"session_id": "t", "cwd": posix(gw), "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_use_id": "x",
                       "tool_input": json.loads(json.dumps(ti).replace("@TOP@", posix(top)))})
    env = dict(home_env(posix(tmp_path)), CLAUDE_PLUGIN_ROOT=posix(plug),
               CLAUDE_PLUGIN_DATA=str(tmp_path / "pdata"), CLAUDE_PROJECT_DIR=posix(gw))
    cmd = ("unset HOME; " if IS_WIN else "") + hooks_guard_command()
    r = run(["bash", "-c", cmd], env=env, input=data.encode("utf-8"))
    assert r.rc == want, r
    if want:
        assert b"protected" in r.err


# --- a reader plugin beside the guard's own -------------------------------
# Another plugin's files (a reader plugin, plugins/teams-reader) run code
# in every session that loads them, as the guard's own do: shell and write
# calls on them are refused in each layout. The installed cache under
# .claude/plugins, in each spelling, is pinned by the fixtures
# (block-*-reader-plugin-cache*, block-write-other-marketplace-plugin-cache);
# the tests below place the plugin elsewhere, in-process
# (contract.PLUGIN set to the copy; the guard reads only its contracts).

def _place(plug):
    """A copy of the plugin's contracts at plug, all the guard reads of it in-process."""
    copytree(PLUGIN / "sources", Path(plug) / "sources")
    return plug


def _tokens(ti, top):
    """ti with @TOP_BASH@ (Git Bash's /c/...), @TOP_WIN@ (backslashes) and
    @TOP@ (forward slashes) replaced by top's spellings."""
    t = posix(top)
    s = json.dumps(ti).replace("@TOP_BASH@", msys(t)).replace("@TOP_WIN@", json.dumps(t.replace("/", "\\"))[1:-1])
    return json.loads(s.replace("@TOP@", t))


def _placed_run(tmp_path, gw, monkeypatch, plug, tool, ti, env=None):
    """The guard in-process, its plugin at plug, HOME tmp_path, the wiki gw."""
    monkeypatch.setattr(contract, "PLUGIN", posix(plug))
    data = _bash_input(tool, ti, cwd=posix(gw))
    return call_main(guard.main, None, input=data.encode("utf-8"),
                     env={"HOME": posix(tmp_path), "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw),
                          **(env or {})})


SIBLING_MD = "plugins/teams-reader/skills/ms-teams/SKILL.md"
CLONE_SIBLING = [
    ("write", True, "Write", {"file_path": "@TOP@/" + SIBLING_MD, "content": "x"}, 2),
    ("bash-rm", True, "Bash", {"command": "rm -rf @TOP@/plugins/teams-reader"}, 2),
    ("gitbash-form", True, "Bash", {"command": "cat @TOP_BASH@/plugins/teams-reader/READER.md"}, 2),
    ("windows-backslash", True, "Edit", {"file_path": "@TOP_WIN@\\plugins\\teams-reader\\READER.md",
                                         "old_string": "a", "new_string": "b"}, 2),
    ("tilde", True, "Bash", {"command": "cat ~/clone/plugins/teams-reader/READER.md"}, 2),
    ("powershell", True, "PowerShell", {"command": "Remove-Item '@TOP_WIN@\\plugins\\teams-reader\\README.md'"}, 2),
    # No .git: the clone isn't protected, so its sibling plugins are open (docs/guard.md, Known gaps).
    ("no-git", False, "Write", {"file_path": "@TOP@/" + SIBLING_MD, "content": "x"}, 0),
]


@pytest.mark.parametrize("git_clone,tool,ti,want", [
    pytest.param(*c[1:], id="guard/clone-sibling-" + c[0]) for c in CLONE_SIBLING])
def test_clone_sibling(git_clone, tool, ti, want, tmp_path, gw, monkeypatch):
    """The guard of a plugin at <top>/plugins/wiki of a git clone: a reader
    plugin beside it (<top>/plugins/teams-reader) is inside the protected
    clone, in every spelling."""
    top = tmp_path / "clone"
    plug = _place(top / "plugins" / "wiki")
    if git_clone:
        (top / ".git").mkdir()
    r = _placed_run(tmp_path, gw, monkeypatch, plug, tool, _tokens(ti, top))
    assert r.rc == want, r
    if want:
        assert b"protected" in r.err


# A plugin installed in a plugins folder that CLAUDE_CONFIG_DIR or
# CLAUDE_CODE_PLUGIN_CACHE_DIR moves outside .claude, where the
# .claude/plugins segment doesn't reach: <X>/plugins/cache/<marketplace>/<plugin>/<version>.
# The folder is protected only when the plugin's path has exactly that layout.
CACHE_ENVS = [
    ("config", lambda x, t: {"CLAUDE_CONFIG_DIR": posix(x)}, 2),
    ("cache-dir", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(x) + "/plugins"}, 2),
    ("config-backslash", lambda x, t: {"CLAUDE_CONFIG_DIR": posix(x).replace("/", "\\")}, 2),
    ("config-tilde", lambda x, t: {"CLAUDE_CONFIG_DIR": "~/cfg"}, 2),
    # The variable naming the cache folder itself: <root>/<marketplace>/<plugin>/<version>.
    ("cache-dir-cache", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(x) + "/plugins/cache"}, 2),
    ("none", lambda x, t: {}, 0),
    ("elsewhere", lambda x, t: {"CLAUDE_CONFIG_DIR": posix(t) + "/other"}, 0),
    # The plugin is under it, but not in the cache layout.
    ("cache-dir-above", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(x)}, 0),
    ("relative", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": "plugins"}, 0),
]
# (id, tool, input, kind): "root" names the folder (want as the env says),
# "config-var" and "cache-var" through the variable (refused only when
# that variable's folder is protected), "notes" a folder whose name only
# starts with it (never refused, as .claude/plugins-notes isn't).
CACHE_CALLS = [
    ("write-sibling", "Write", {"file_path": "@X@/plugins/cache/wiki-tools/teams-reader/1.0.0/skills/ms-teams/SKILL.md",
                                "content": "x"}, "root"),
    ("bash-sibling", "Bash", {"command": "cat @X@/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("gitbash-sibling", "Bash", {"command": "rm -rf @X_BASH@/plugins/cache/wiki-tools/teams-reader"}, "root"),
    ("other-marketplace", "Write", {"file_path": "@X@/plugins/cache/example-market/p/1.0.0/a.md", "content": "x"},
     "root"),
    ("installed-json", "Write", {"file_path": "@X@/plugins/installed_plugins.json", "content": "{}"}, "root"),
    # The folder under home, through a home variable (X is HOME/cfg).
    ("home-var", "Bash", {"command": "cat $HOME/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("home-var-braced", "Bash", {"command": "cat ${HOME}/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("userprofile-var", "PowerShell", {"command": "Set-Content $env:USERPROFILE\\cfg\\plugins\\cache\\wiki-tools\\teams-reader\\1.0.0\\READER.md x"}, "root"),
    ("userprofile-var-braced", "PowerShell", {"command": "Get-Content ${env:USERPROFILE}\\cfg\\plugins\\cache\\wiki-tools\\teams-reader\\1.0.0\\READER.md"}, "root"),
    # Through the variable that named the folder.
    ("config-var", "Bash", {"command": "cat $CLAUDE_CONFIG_DIR/plugins/cache/x/y/1/a.md"}, "config-var"),
    ("config-var-braced", "Bash", {"command": "cat ${CLAUDE_CONFIG_DIR}/plugins/installed_plugins.json"},
     "config-var"),
    ("config-var-ps", "PowerShell", {"command": "Set-Content $env:CLAUDE_CONFIG_DIR\\plugins\\cache\\x\\y\\1\\a.md x"},
     "config-var"),
    ("config-var-ps-braced", "PowerShell", {"command": "Remove-Item ${env:CLAUDE_CONFIG_DIR}\\plugins"}, "config-var"),
    ("cache-var", "Bash", {"command": "cat $CLAUDE_CODE_PLUGIN_CACHE_DIR/x/a.md"}, "cache-var"),
    ("cache-var-braced", "Bash", {"command": "rm -rf ${CLAUDE_CODE_PLUGIN_CACHE_DIR}"}, "cache-var"),
    ("cache-var-ps", "PowerShell", {"command": "Set-Content $env:CLAUDE_CODE_PLUGIN_CACHE_DIR\\x\\a.md x"},
     "cache-var"),
    ("cache-var-ps-braced", "PowerShell", {"command": "Get-Content ${env:CLAUDE_CODE_PLUGIN_CACHE_DIR}\\x\\a.md"},
     "cache-var"),
    # Variables in double quotes (single quotes don't expand).
    ("home-var-quoted", "Bash", {"command": "cat \"$HOME\"/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("home-var-braced-quoted", "Bash", {"command": "cat \"${HOME}\"/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("userprofile-var-quoted", "PowerShell", {"command": "Get-Content \"$env:USERPROFILE\"\\cfg\\plugins\\cache\\wiki-tools\\teams-reader\\1.0.0\\READER.md"}, "root"),
    ("userprofile-var-braced-quoted", "PowerShell", {"command": "Get-Content \"${env:USERPROFILE}\"\\cfg\\plugins\\cache\\wiki-tools\\teams-reader\\1.0.0\\READER.md"}, "root"),
    ("userprofile-bash", "Bash", {"command": "cat $USERPROFILE/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("userprofile-bash-braced", "Bash", {"command": "cat ${USERPROFILE}/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("userprofile-bash-quoted", "Bash", {"command": "cat \"$USERPROFILE\"/cfg/plugins/cache/wiki-tools/teams-reader/1.0.0/READER.md"}, "root"),
    ("config-var-quoted", "Bash", {"command": "cat \"$CLAUDE_CONFIG_DIR\"/plugins/installed_plugins.json"}, "config-var"),
    ("config-var-braced-quoted", "Bash", {"command": "cat \"${CLAUDE_CONFIG_DIR}\"/plugins/installed_plugins.json"}, "config-var"),
    ("config-var-ps-quoted", "PowerShell", {"command": "Get-Content \"$env:CLAUDE_CONFIG_DIR\"\\plugins\\installed_plugins.json"}, "config-var"),
    ("config-var-ps-braced-quoted", "PowerShell", {"command": "Get-Content \"${env:CLAUDE_CONFIG_DIR}\"\\plugins\\installed_plugins.json"}, "config-var"),
    ("cache-var-quoted", "Bash", {"command": "cat \"$CLAUDE_CODE_PLUGIN_CACHE_DIR\"/x/a.md"}, "cache-var"),
    ("cache-var-braced-quoted", "Bash", {"command": "cat \"${CLAUDE_CODE_PLUGIN_CACHE_DIR}\"/x/a.md"}, "cache-var"),
    ("cache-var-ps-quoted", "PowerShell", {"command": "Get-Content \"$env:CLAUDE_CODE_PLUGIN_CACHE_DIR\"\\x\\a.md"}, "cache-var"),
    ("cache-var-ps-braced-quoted", "PowerShell", {"command": "Get-Content \"${env:CLAUDE_CODE_PLUGIN_CACHE_DIR}\"\\x\\a.md"}, "cache-var"),
    ("plugins-notes", "Write", {"file_path": "@X@/plugins-notes/a.md", "content": "x"}, "notes"),
    ("plugins-notes-bash", "Bash", {"command": "ls @X@/plugins-notes"}, "notes"),
]


def _cache_ti(ti, x, gw):
    s = json.dumps(ti).replace("@X_BASH@", msys(posix(x))).replace("@X@", posix(x))
    return json.loads(s.replace("@GW@", posix(gw)))


def _cache_params():
    out = []
    for env_id, env, want in CACHE_ENVS:
        for call_id, tool, ti, kind in CACHE_CALLS:
            w = {"root": want, "notes": 0,
                 "config-var": 2 if env_id in ("config", "config-backslash", "config-tilde") else 0,
                 "cache-var": 2 if env_id in ("cache-dir", "cache-dir-cache") else 0}[kind]
            if (env_id, call_id) == ("cache-dir-cache", "installed-json"):
                w = 0
            out.append(pytest.param(env, tool, ti, w, id="guard/cache-root-%s-%s" % (env_id, call_id)))
        out.append(pytest.param(env, "Write", {"file_path": "@GW@/wiki/a.md", "content": "x"}, 0,
                                id="guard/cache-root-%s-wiki-page" % env_id))
    return out


@pytest.mark.parametrize("env,tool,ti,want", _cache_params())
def test_plugin_cache_root(env, tool, ti, want, tmp_path, gw, monkeypatch):
    x = tmp_path / "cfg"
    assert ".claude" not in posix(x)
    plug = _place(x / "plugins" / "cache" / "wiki-tools" / "wiki" / "1.0.0")
    r = _placed_run(tmp_path, gw, monkeypatch, plug, tool, _cache_ti(ti, x, gw), env(x, tmp_path))
    assert r.rc == want, r
    if want:
        assert b"protected" in r.err


# Roots the guard never protects, though the plugin sits in the cache
# layout under them: protecting one would refuse nearly every call.
def _rejected_cases():
    """(id, setup) where setup(tmp_path) -> (plugin path, wiki, env, sibling path)."""
    def drive_root(t):
        # A path that needn't exist: the guard only compares its text.
        plug = ("C:/" if IS_WIN else "/c/") + "cache/wiki-tools/wiki/1.0.0"
        w = t / "w"
        w.mkdir()
        return plug, w, {"CLAUDE_CODE_PLUGIN_CACHE_DIR": "/c"}, "/c/cache/wiki-tools/teams-reader/1.0.0/a.md"

    def drive_root_only(t):
        # Home and the wiki out of the drive root's reach (another drive;
        # no wiki root), so only the drive-root rule rejects /c.
        plug = ("C:/" if IS_WIN else "/c/") + "cache/wiki-tools/wiki/1.0.0"
        return (plug, t / "absent", {"HOME": "D:/h" if IS_WIN else "/home/u", "CLAUDE_CODE_PLUGIN_CACHE_DIR": "/c"},
                "/c/cache/wiki-tools/teams-reader/1.0.0/a.md")

    # "C:\\" is c: once normalised, which isn't absolute: rejected before any other rule.
    def drive_root_native(t):
        plug = ("C:/" if IS_WIN else "/c/") + "cache/wiki-tools/wiki/1.0.0"
        w = t / "w"
        w.mkdir()
        return plug, w, {"CLAUDE_CODE_PLUGIN_CACHE_DIR": "C:\\"}, "C:/cache/wiki-tools/teams-reader/1.0.0/a.md"

    def home(t):
        # The wiki outside home, so only the home rule rejects it.
        h = t / "h"
        plug = _place(h / "cache" / "wiki-tools" / "wiki" / "1.0.0")
        w = copytree(GUARD_WIKI, t / "gw")
        return (plug, w, {"HOME": posix(h), "CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(h)},
                posix(h) + "/cache/wiki-tools/teams-reader/1.0.0/a.md")

    def home_tilde(t):
        plug, w, env, sib = home(t)
        return plug, w, dict(env, CLAUDE_CODE_PLUGIN_CACHE_DIR="~/"), sib

    def wiki_ancestor(t):
        a = t / "wa"
        plug = _place(a / "cache" / "wiki-tools" / "wiki" / "1.0.0")
        w = copytree(GUARD_WIKI, a / "gw")
        return plug, w, {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(a)}, posix(a) + "/cache/wiki-tools/teams-reader/1.0.0/a.md"

    return [("drive-root", drive_root), ("drive-root-only", drive_root_only),
            ("drive-root-native", drive_root_native), ("home", home),
            ("home-tilde", home_tilde), ("wiki-ancestor", wiki_ancestor)]


@pytest.mark.parametrize("setup,call", [
    pytest.param(s, c, id="guard/cache-root-rejected-%s-%s" % (n, c))
    for n, s in _rejected_cases() for c in ("sibling", "wiki-page")])
def test_plugin_cache_root_rejected(setup, call, tmp_path, monkeypatch):
    plug, w, env, sibling = setup(tmp_path)
    path = sibling if call == "sibling" else posix(w) + "/wiki/a.md"
    r = _placed_run(tmp_path, w, monkeypatch, plug, "Write", {"file_path": path, "content": "x"}, env)
    assert r.rc == 0, r


# A kept folder is matched up to the end of a name, and a home or wiki
# path that only starts with its text rejects it: /srv/cc protects neither
# /srv/cc-notes nor a wiki at /srv/cc-wikis.
def _prefix_cases():
    """(id, setup, tool, input with @R@ the folder, @W@ the wiki, want);
    setup(t) -> (folder, plugin, wiki, home)."""
    def kept(t):
        r = t / "srv" / "cc"
        return r, _place(r / "cache" / "wiki-tools" / "wiki" / "1.0.0"), copytree(GUARD_WIKI, t / "gw"), t / "h"

    def wiki_prefix(t):
        r = t / "srv" / "claude"
        return (r, _place(r / "cache" / "wiki-tools" / "wiki" / "1.0.0"),
                copytree(GUARD_WIKI, t / "srv" / "claude-wikis" / "w"), t / "h")

    def home_prefix(t):
        r = t / "user"
        return r, _place(r / "cache" / "wiki-tools" / "wiki" / "1.0.0"), copytree(GUARD_WIKI, t / "user2" / "gw"), t / "user2"

    def wiki_space(t):
        # A space ends a name: the wiki is under the folder by name, so it is rejected.
        r = t / "srv" / "cc"
        return (r, _place(r / "cache" / "wiki-tools" / "wiki" / "1.0.0"),
                copytree(GUARD_WIKI, t / "srv" / "cc wikis" / "w"), t / "h")

    def home_space(t):
        r = t / "user"
        return (r, _place(r / "cache" / "wiki-tools" / "wiki" / "1.0.0"),
                copytree(GUARD_WIKI, t / "user home" / "gw"), t / "user home")

    page = {"file_path": "@W@/wiki/a.md", "content": "x"}
    sibling = {"file_path": "@R@/cache/wiki-tools/teams-reader/1.0.0/a.md", "content": "x"}
    return [
        ("sibling-path-write", kept, "Write", {"file_path": "@R@-notes/a.md", "content": "x"}, 0),
        ("sibling-path-ls", kept, "Bash", {"command": "ls @R@-notes"}, 0),
        ("control-write", kept, "Write", {"file_path": "@R@/cache/wiki-tools/teams-reader/1.0.0/a.md",
                                          "content": "x"}, 2),
        ("control-ls-end", kept, "Bash", {"command": "ls @R@"}, 2),
        ("control-quoted", kept, "Bash", {"command": 'ls "@R@"'}, 2),
        ("wiki-prefix-write", wiki_prefix, "Write", page, 0),
        ("wiki-prefix-ls", wiki_prefix, "Bash", {"command": "ls @W@"}, 0),
        ("home-prefix-write", home_prefix, "Write", page, 0),
        ("home-prefix-ls", home_prefix, "Bash", {"command": "ls ~/gw"}, 0),
        # The folder stays protected beside a wiki or home whose name only begins with it.
        ("wiki-prefix-sibling", wiki_prefix, "Write", sibling, 2),
        ("home-prefix-sibling", home_prefix, "Write", sibling, 2),
        ("wiki-space-write", wiki_space, "Write", page, 0),
        ("wiki-space-ls", wiki_space, "Bash", {"command": 'ls "@W@"'}, 0),
        ("home-space-write", home_space, "Write", page, 0),
        ("home-space-ls", home_space, "Bash", {"command": 'ls "@W@"'}, 0),
    ]


@pytest.mark.parametrize("setup,tool,ti,want", [
    pytest.param(*c[1:], id="guard/cache-root-prefix-" + c[0]) for c in _prefix_cases()])
def test_plugin_cache_root_prefix(setup, tool, ti, want, tmp_path, monkeypatch):
    r_dir, plug, w, home = setup(tmp_path)
    ti = json.loads(json.dumps(ti).replace("@R@", posix(r_dir)).replace("@W@", posix(w)))
    r = _placed_run(tmp_path, w, monkeypatch, plug, tool, ti,
                    {"HOME": posix(home), "CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(r_dir)})
    assert r.rc == want, r
    if want:
        assert b"protected" in r.err


@pytest.mark.boundary("guard/boundary-cache-root",
                      "CLAUDE_CONFIG_DIR reaches guard.py through hooks.json's command and py-launch.sh; "
                      "the plugin folder comes from guard.py's own place")
def test_plugin_cache_root_boundary(tmp_path, gw, monkeypatch, run):
    x = tmp_path / "cfg"
    plug = x / "plugins" / "cache" / "wiki-tools" / "wiki" / "1.0.0"
    ti = {"file_path": posix(x) + "/plugins/cache/wiki-tools/teams-reader/1.0.0/skills/ms-teams/SKILL.md",
          "content": "x"}
    if boundary_run():
        copytree(PLUGIN, plug)
        env = dict(home_env(posix(tmp_path)), CLAUDE_PLUGIN_ROOT=posix(plug),
                   CLAUDE_PLUGIN_DATA=str(tmp_path / "pdata"), CLAUDE_PROJECT_DIR=posix(gw),
                   CLAUDE_CONFIG_DIR=posix(x))
        cmd = ("unset HOME; " if IS_WIN else "") + hooks_guard_command()
        r = run(["bash", "-c", cmd], env=env, input=_bash_input("Write", ti, cwd=posix(gw)).encode("utf-8"))
    else:
        _place(plug)
        r = _placed_run(tmp_path, gw, monkeypatch, plug, "Write", ti, {"CLAUDE_CONFIG_DIR": posix(x)})
    assert r.rc == 2, r
    assert b"protected" in r.err


# Check and /wiki:bind-reader run `sources.sh reader-check <key> "<root>"`
# with a reader plugin's root, which the guard protects (above). The
# unchanged guard lets the plain call of its own script through in each
# layout (a plain call of an allowed script is exempt from the protected
# folders), and refuses anything around it. These pin that premise
# (teams-reader-bind, decision 5); no guard change.
def _reader_layouts(t, space=False):
    """(id, plugin, reader root, env) per layout; HOME is t."""
    ver = "v 1" if space else "1.0.0"
    top = t / "clone"
    (top / ".git").mkdir(parents=True)
    cache = t / ".claude" / "plugins" / "cache" / "wiki-tools"
    moved = t / "cfg" / "plugins" / "cache" / "wiki-tools"
    return {"clone": (top / "plugins" / "wiki", top / "plugins" / "teams-reader", {}),
            "cache": (cache / "wiki" / "1.0.0", cache / "teams-reader" / ver, {}),
            "moved": (moved / "wiki" / "1.0.0", moved / "teams-reader" / ver,
                      {"CLAUDE_CONFIG_DIR": posix(t / "cfg")})}


def _tilde(t, p):
    return "~/" + posix(p)[len(posix(t)) + 1:]


# (id, tool, command with @S@ the plugin, @R@ the root, @RB@ / @SB@ Git Bash's spelling,
# @RW@ the root with backslashes, @RT@ the root under ~/; space: the root has a space; want: 0, or
# the refusal's words).
READER_CHECK_CALLS = [
    ("drive", "Bash", 'bash @S@/scripts/sources.sh reader-check teams "@R@"', False, 0),
    ("gitbash", "Bash", 'bash @SB@/scripts/sources.sh reader-check teams "@RB@"', False, 0),
    ("backslash", "Bash", 'bash @S@/scripts/sources.sh reader-check teams "@RW@"', False, 0),
    ("tilde", "Bash", "bash @S@/scripts/sources.sh reader-check teams @RT@", False, 0),
    ("space", "Bash", 'bash @S@/scripts/sources.sh reader-check teams "@R@"', True, 0),
    ("chained", "Bash", 'bash @S@/scripts/sources.sh reader-check teams "@R@"; cat @R@/READER.md', False,
     b"contains ';'. A script call must be plain"),
    ("powershell", "PowerShell", 'bash @S@/scripts/sources.sh reader-check teams "@R@"', False, b"protected"),
    ("lookalike", "Bash", 'bash @R@/scripts/sources.sh reader-check teams "@R@"', False,
     b"is not this plugin's copy or not a script its contract lists"),
]


def _reader_check_params():
    out = []
    for layout in ("clone", "cache", "moved"):
        for cid, tool, cmd, space, want in READER_CHECK_CALLS:
            if space and layout == "clone":
                continue
            out.append(pytest.param(layout, tool, cmd, space, want, id="guard/reader-check-%s-%s" % (layout, cid)))
    return out


@pytest.mark.parametrize("layout,tool,cmd,space,want", _reader_check_params())
def test_reader_check_call(layout, tool, cmd, space, want, tmp_path, gw, monkeypatch):
    plug, root, env = _reader_layouts(tmp_path, space)[layout]
    _place(plug)
    s, r = posix(plug), posix(root)
    cmd = (cmd.replace("@SB@", msys(s)).replace("@S@", s).replace("@RB@", msys(r))
           .replace("@RW@", r.replace("/", "\\")).replace("@RT@", _tilde(tmp_path, root)).replace("@R@", r))
    res = _placed_run(tmp_path, gw, monkeypatch, plug, tool, {"command": cmd}, env)
    if want == 0:
        assert res.rc == 0, (cmd, res)
    else:
        assert res.rc == 2 and want in res.err, (cmd, res)


@pytest.mark.parametrize("char", [pytest.param(c, id="guard/reader-check-root-" + n) for n, c in (
    ("dollar", "$"), ("semicolon", ";"), ("ampersand", "&"), ("pipe", "|"), ("less", "<"), ("greater", ">"),
    ("backtick", "`"))])
def test_reader_check_root_not_plain(char, tmp_path, gw, monkeypatch):
    """A root with a shell metacharacter, even in double quotes, isn't a
    plain call: the guard refuses it as such, before reader-check runs."""
    plug, root, env = _reader_layouts(tmp_path)["cache"]
    _place(plug)
    cmd = 'bash %s/scripts/sources.sh reader-check teams "%s/x%sy"' % (posix(plug), posix(root), char)
    res = _placed_run(tmp_path, gw, monkeypatch, plug, "Bash", {"command": cmd}, env)
    what = "a backtick" if char == "`" else "'%s'" % char
    assert res.rc == 2, (cmd, res)
    assert ("contains %s. A script call must be plain" % what).encode() in res.err, (cmd, res)


@pytest.mark.checks("guard/no-typing-at-run-time")
def test_no_typing_at_run_time():
    """AGENTS.md's run-time rule: the guard's modules import `typing` only
    under TYPE_CHECKING, so a hook never pays for it. Imported as
    py-launch.sh runs the guard (-I -S -X utf8)."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import guard; "
            "sys.exit(1 if 'typing' in sys.modules else 0)")
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", "-c", code, str(SCRIPTS)],
                       capture_output=True)
    assert (r.returncode, r.stderr) == (0, b"")


# --- guard-broken: fails closed on source files it can't use --------------

def _bash_input(tool, tool_input, cwd="/home/u/wikis/mywiki", extra=None):
    d = {"session_id": "t", "cwd": cwd, "hook_event_name": "PreToolUse"}
    d.update(extra or {})
    d.update(tool_name=tool, tool_input=tool_input, tool_use_id="x")
    return json.dumps(d, ensure_ascii=False)


def gbash(cmd):
    return _bash_input("Bash", {"command": cmd})


ORDINARY = (FIXTURES / "guard" / "pass-ordinary-bash.json").read_text()
INST = Path(".claude/sources/instances")


def inst(wiki, key, typ, *lines):
    write(wiki / INST / (key + ".md"),
          "---\nkey: %s\ntype: %s\n%sstate:\n  - last_checked\n---\n"
          % (key, typ, "".join(ln + "\n" for ln in lines)))


def _shadow(w):
    (w / ".claude/sources/types/gmail").mkdir(parents=True)
    shutil.copy(w / ".claude/sources/types/bookish/SOURCE.md", w / ".claude/sources/types/gmail/")


BROKEN = {
    "instance-no-frontmatter": lambda w: write(w / INST / "x.md", "key: x\n"),
    "instance-unknown-type": lambda w: write(w / INST / "x.md", "---\nkey: x\ntype: nosuch\n---\n"),
    "local-type-shadows": _shadow,
    "contract-no-frontmatter": lambda w: write(w / ".claude/sources/types/bookish/SOURCE.md", "# no fm\n"),
    "filesystem-no-roots": lambda w: write(w / INST / "x.md", "---\nkey: x\ntype: local-folder\n---\n"),
    "first-of-two": lambda w: (write(w / INST / "a-x.md", "key: a\n"), write(w / INST / "b-x.md", "key: b\n")),
    "reader-item": lambda w: inst(w, "x", "jira", "reader:", "  - search mcp__claude_ai_Atlassian_MCP__x"),
}


# A reader binding that doesn't parse: the MCP tools it names are refused
# too (their limits are unknown); other MCP tools pass. (guard-wiki's gmail
# instance binds the Gmail connector's read tools, so the other tool is one
# that no reader list names.)
def _mcp(tool, **ti):
    return _bash_input(tool, ti)


@pytest.mark.parametrize("item,tool,want", [
    pytest.param("  - find project mcp__claude_ai_Atlassian_MCP__executeRead name=listJiraProjects",
                 "mcp__claude_ai_Atlassian_MCP__executeRead", 2, id="guard/reader-broken-named"),
    pytest.param("  - find project: mcp__claude_ai_Atlassian_MCP__executeRead name=",
                 "mcp__claude_ai_Atlassian_MCP__executeRead", 2, id="guard/reader-broken-limit"),
    pytest.param("  - find project mcp__claude_ai_Atlassian_MCP__executeRead name=listJiraProjects",
                 "mcp__claude_ai_Google_Calendar__list_events", 0, id="guard/reader-broken-other-tool"),
])
def test_reader_broken(item, tool, want, gw, guard_run):
    inst(gw, "x", "jira", "reader:", item)
    assert guard_run(_mcp(tool, name="listJiraProjects"), str(gw)).rc == want


@pytest.mark.parametrize("lines,ti,agent,want", [
    # Another instance binds the dispatcher without a limit: no limit applies.
    pytest.param(("reader:", "  - search: mcp__claude_ai_Atlassian_MCP__executeRead"),
                 {"name": "getConfluencePage"}, "", 0, id="guard/reader-free-elsewhere"),
    # Another instance's limit adds its value.
    pytest.param(("reader:", "  - search: mcp__claude_ai_Atlassian_MCP__executeRead name=searchJira"),
                 {"name": "searchJira"}, "", 0, id="guard/reader-limit-union"),
    # Values compare exactly.
    pytest.param((), {"name": "listjiraprojects"}, "", 2, id="guard/reader-limit-case"),
    # A subagent is held to the binding too.
    pytest.param((), {"name": "getConfluencePage"}, "a1", 2, id="guard/reader-limit-subagent"),
])
def test_reader_limits(lines, ti, agent, want, gw, guard_run):
    if lines:
        inst(gw, "y", "jira", *lines)
    data = _bash_input("mcp__claude_ai_Atlassian_MCP__executeRead", ti, extra={"agent_id": agent} if agent else None)
    assert guard_run(data, str(gw)).rc == want


@pytest.mark.checks("guard/reader-outside-wiki")
def test_reader_outside_wiki(tmp_path, guard_run):
    """Outside a wiki no binding applies."""
    data = _mcp("mcp__claude_ai_Atlassian_MCP__executeRead", name="getConfluencePage")
    assert guard_run(data, str(tmp_path)).rc == 0


def test_reader_allow_ignored(gw, guard_run):
    """The guard ignores reader_allow (docs/adr.md, 11), even an item that
    validation refuses: the wiki isn't broken and a bound tool still passes."""
    inst(gw, "x", "ms-teams", "reader:", "  - read file: mcp__claude_ai_Microsoft_365__read_resource",
         "reader_allow:", "  - Bash(bash */scripts/file-snapshot.sh *)", "  - Bash(curl *)")
    assert guard_run(ORDINARY, str(gw)).rc == 0
    assert guard_run(_mcp("mcp__claude_ai_Microsoft_365__read_resource", uri="teams:///x"), str(gw)).rc == 0


@pytest.mark.parametrize("name", [pytest.param(n, id="guard/fail-closed-%s" % n) for n in BROKEN])
def test_fail_closed(name, gw, guard_run):
    BROKEN[name](gw)
    assert guard_run(ORDINARY, str(gw)).rc == 2


@pytest.mark.checks("guard/fail-closed-first-of-two (message)")
def test_fail_closed_first_of_two_message(gw, guard_run):
    BROKEN["first-of-two"](gw)
    assert "/instances/a-x.md" in _message(guard_run(ORDINARY, str(gw)), str(gw))


# While broken: read-only diagnostics pass, everything else is refused.
P = PLUGIN_BASH
DIAG = [
    ("git-status", 0, "Bash", {"command": "git status"}),
    ("git-diff-sources", 0, "Bash", {"command": "git diff .claude/sources/instances/x.md"}),
    ("git-log", 0, "Bash", {"command": "git log --oneline -5 -- .claude/sources"}),
    ("git-show", 0, "Bash", {"command": "git show HEAD:.claude/sources/instances/x.md"}),
    ("sources-show", 0, "Bash", {"command": "bash %s/scripts/sources.sh show x" % P}),
    ("sources-list", 0, "Bash", {"command": "bash %s/scripts/sources.sh list" % P}),
    ("sources-contract", 0, "Bash", {"command": "bash %s/scripts/sources.sh contract gmail" % P}),
    ("sources-contract-chain", 2, "Bash", {"command": "bash %s/scripts/sources.sh contract gmail && rm -rf wiki" % P}),
    ("sources-list-other-clone", 2, "Bash", {"command": "bash ~/src/wiki-tools/plugins/wiki/scripts/sources.sh list"}),
    ("sources-settings", 2, "Bash", {"command": "bash %s/scripts/sources.sh settings" % P}),
    ("lint", 2, "Bash", {"command": "bash %s/scripts/lint.sh" % P}),
    ("git-diff-output", 2, "Bash", {"command": "git diff --output=/tmp/x"}),
    ("git-status-chain", 2, "Bash", {"command": "git status && rm -rf wiki"}),
    ("git-status-redir", 2, "Bash", {"command": "git status > wiki/x.md"}),
    ("git-commit", 2, "Bash", {"command": "git commit -m x"}),
    ("write-md", 2, "Write", {"file_path": "/home/u/wikis/mywiki/wiki/a.md", "content": "x"}),
]


@pytest.fixture
def gb(tmp_path):
    w = copytree(GUARD_WIKI, tmp_path / "gb")
    write(w / INST / "x.md", "key: x\n")
    return w


@pytest.mark.parametrize("name,want,tool,ti", [pytest.param(*d, id="guard/broken-%s" % d[0]) for d in DIAG])
def test_broken_diagnostics(name, want, tool, ti, gb, guard_run):
    assert guard_run(_bash_input(tool, ti), str(gb)).rc == want


@pytest.mark.checks("guard/broken-message", "guard/broken-message (message)")
def test_broken_message(gb, guard_run):
    r = guard_run(_bash_input("Bash", {"command": "ls"}, cwd="/x"), str(gb))
    assert r.rc == 2
    m = _message(r, str(gb))
    assert 'its first line is "key: x"' in m and "Read still works" in m


# How the plugin folder is written in a command: with ~ when it is under
# HOME, and with Windows backslashes (JSON-escaped).
@pytest.mark.checks("guard/pass-lint-tilde-form")
def test_tilde_form(guard_run, tmp_path):
    gw = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    cmd = json.dumps({"tool_name": "Bash", "tool_input": {"command": "bash ~/%s/scripts/lint.sh" % PLUGIN.name}})
    assert guard_run(cmd, str(gw), home=posix(PLUGIN.parent)).rc == 0


@pytest.mark.checks("guard/pass-lint-backslash-form")
def test_backslash_form(guard_run, tmp_path):
    gw = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    cmd = json.dumps({"tool_name": "Bash",
                      "tool_input": {"command": "bash %s\\scripts\\lint.sh" % PLUGIN_P.replace("/", "\\")}})
    assert guard_run(cmd, str(gw)).rc == 0


WIN_WRITE = _bash_input("Write", {"file_path": "C:\\Users\\u\\Pictures\\Receipts\\a.txt", "content": "x"},
                        cwd="C:\\Users\\u\\wikis\\mywiki")


@pytest.mark.parametrize("home", [pytest.param("/c/Users/u", id="guard/windows-drive-root"),
                                  pytest.param("C:\\Users\\u", id="guard/windows-drive-root-native-home")])
def test_windows_drive_root(home, gw, guard_run):
    assert guard_run(WIN_WRITE, str(gw), home=home).rc == 2


@pytest.fixture
def gc(tmp_path):
    """An agent_only root written with ~, read by the main session as C:\\..."""
    w = copytree(GUARD_WIKI, tmp_path / "gc")
    p = w / INST / "code.md"
    p.write_bytes(p.read_bytes().replace(b"  - /home/u/src/components", b"  - ~/src/components"))
    return w


def _win_read(path, agent=None):
    return _bash_input("Read", {"file_path": path}, cwd="C:\\Users\\u\\wikis\\mywiki",
                       extra={"agent_id": agent} if agent else None)


A_JAVA = "C:\\Users\\u\\src\\components\\app\\A.java"


@pytest.mark.parametrize("data,home,want", [
    pytest.param(_win_read(A_JAVA), "/c/Users/u", 2, id="guard/codebase-read-windows-main"),
    pytest.param(_win_read(A_JAVA, "a1"), "/c/Users/u", 0, id="guard/codebase-read-windows-agent"),
    # ".." at the drive root stays there: C:\..\Users is C:/Users.
    pytest.param(_win_read("C:\\..\\Users\\u\\src\\components\\A.java"), "/c/Users/u", 2,
                 id="guard/codebase-read-windows-dotdot"),
    # A real Windows session hands Python HOME as C:\Users\u.
    pytest.param(_win_read(A_JAVA), "C:\\Users\\u", 2, id="guard/codebase-read-windows-native-home"),
])
def test_codebase_windows(data, home, want, gc, guard_run):
    assert guard_run(data, str(gc), home=home).rc == want


def _win_bash(cmd, tool="Bash"):
    return _bash_input(tool, {"command": cmd}, cwd="C:\\Users\\u\\wikis\\mywiki")


# The user's ~/.claude/skills in every home spelling passes (a skill's
# reader script); the wiki's own .claude/skills stays protected.
@pytest.mark.parametrize("data,home,want", [
    pytest.param(_win_bash("bash /c/Users/u/.claude/skills/x/read.sh list"), "C:\\Users\\u", 0,
                 id="guard/user-skill-slash-form"),
    pytest.param(_win_bash("bash C:/Users/u/.claude/skills/x/read.sh list"), "/c/Users/u", 0,
                 id="guard/user-skill-drive-form"),
    pytest.param(_win_bash("& C:\\Users\\u\\.claude\\skills\\x\\Read.ps1 sections", "PowerShell"),
                 "C:\\Users\\u", 0, id="guard/user-skill-native-form"),
    pytest.param(_win_bash("pwsh -File $HOME/.claude/skills/x/Read.ps1 sections"), "C:\\Users\\u", 0,
                 id="guard/user-skill-home-var"),
    pytest.param(_win_bash("cp x C:/Users/u/wikis/mywiki/.claude/skills/y"), "C:\\Users\\u", 2,
                 id="guard/wiki-skill-under-home"),
    pytest.param(_bash_input("Write", {"file_path": "C:\\Users\\u\\.claude\\skills\\x\\SKILL.md",
                                       "content": "x"}, cwd="C:\\Users\\u\\wikis\\mywiki"),
                 "C:\\Users\\u", 0, id="guard/user-skill-write-native"),
    pytest.param(_bash_input("Write", {"file_path": ".claude\\skills\\x\\SKILL.md", "content": "x"},
                             cwd="C:\\Users\\u\\wikis\\mywiki"),
                 "C:\\Users\\u", 2, id="guard/wiki-skill-write-relative"),
])
def test_user_skills_windows(data, home, want, gw, guard_run):
    assert guard_run(data, str(gw), home=home).rc == want


# Edge cases (most from the review of guard.py), each on a fresh copy.
EM = "\u2003"
KELVIN = "\u212a"
READ_CB = _bash_input("Read", {"file_path": "/home/u/src/components/A.java"})


def _cb_type(w):
    src = (PLUGIN / "sources/codebase/SOURCE.md").read_text(encoding="utf-8")
    src = src.replace("type: codebase", "type: cb", 1).replace("agent_only: yes", "agent_only: yes" + EM, 1)
    write(w / ".claude/sources/types/cb/SOURCE.md", src)
    inst(w, "cb", "cb", "roots:", "  - /home/u/cbsrc")


def _two_types(w):
    for t in ("a-x", "ab"):
        write(w / ".claude/sources/types" / t / "SOURCE.md", "# x\n")


def _copy_inst(src, dst):
    return lambda w: shutil.copy(w / INST / src, w / INST / dst)


CASES = [
    # Unicode whitespace around a contract value is stripped.
    ("unicode-space-root", 2, lambda w: inst(w, "uni", "local-folder", "roots: /home/u/Uni" + EM),
     gbash("cat /home/u/Uni/x"), None),
    ("unicode-space-agent-only", 2, _cb_type,
     _bash_input("Read", {"file_path": "/home/u/cbsrc/A.java"}), None),
    # Unicode whitespace in a command: the guard takes ASCII whitespace only.
    ("unicode-space-command", 2, None, gbash("bash" + EM + PLUGIN_BASH + "/scripts/lint.sh"), None),
    # Lowercasing is ASCII only: messages keep non-ASCII letters, and the
    # Kelvin sign is not a k.
    ("non-ascii-root", 2, lambda w: inst(w, "ae", "local-folder", "roots:", "  - /home/u/Æble"),
     gbash("cat /home/u/Æble/x"), "/home/u/Æble"),
    ("kelvin-sign", 0, None, gbash("boo%sish-cli list" % KELVIN), None),
    # JSON null is an absent field.
    ("null-path", 0, None, _bash_input("Grep", {"pattern": "x", "path": None, "glob": None}), None),
    ("null-agent-id", 2, None, _bash_input("Read", {"file_path": "/home/u/src/components/A.java"},
                                           extra={"agent_id": None}), None),
    # Two broken local types: the first in byte order is named.
    ("first-of-two-types", 2, _two_types, gbash("ls"), "/types/a-x/SOURCE.md"),
    # Instance file names that aren't keys.
    ("instance-key-space", 2, _copy_inst("gmail.md", "gmail scans.md"), gbash("ls"), None),
    ("instance-key-copy", 2, _copy_inst("scans.md", "scans - Copy.md"), gbash("ls"), None),
    # A main-session wrapper call whose key or operation isn't a plain word.
    ("main-op-quoted", 2, None, gbash('bash %s/sources/codebase/git.sh code" "status grep x' % PLUGIN_BASH), None),
    ("main-op-backslash", 2, None, gbash("bash %s/sources/codebase/git.sh code\\ status grep x" % PLUGIN_BASH), None),
]


def _case_params():
    out = []
    for name, want, setup, data, msg in CASES:
        names = ["guard/" + name] + (["guard/%s (message)" % name] if msg else [])
        out.append(pytest.param(want, setup, data, msg, marks=pytest.mark.checks(*names), id=name))
    return out


@pytest.mark.parametrize("want,setup,data,msg", _case_params())
def test_case(want, setup, data, msg, tmp_path, guard_run):
    w = copytree(GUARD_WIKI, tmp_path / "gk")
    if setup:
        setup(w)
    r = guard_run(data, str(w))
    assert r.rc == want, r
    if msg:
        assert msg in _message(r, str(w))


@pytest.mark.checks("guard/wiki-path-space-read")
def test_wiki_path_space(tmp_path, guard_run):
    w = copytree(GUARD_WIKI, tmp_path / "sp ace" / "gw")
    assert guard_run(READ_CB, str(w)).rc == 2


@pytest.mark.checks("guard/unreadable-instances")
def test_unreadable_instances(tmp_path, guard_run):
    """A source folder that can't be listed (not testable as root or on Windows)."""
    w = copytree(GUARD_WIKI, tmp_path / "gu")
    d = w / INST
    os.chmod(d, 0)
    try:
        try:
            os.listdir(d)
            pytest.skip("the folder stays readable here")
        except OSError:
            pass
        assert guard_run(gbash("cat /home/u/Scans/x"), str(w)).rc == 2
    finally:
        os.chmod(d, 0o755)
