"""The guard (guard.py): every hook fixture, the hooks.json command, and the
guard failing closed on broken source files (formerly the guard-fixtures and
guard-broken sections of run-tests.sh).

Fixtures live in tests/fixtures/<group>/<pass|allow|block|ask>-<case>.json
(group push or guard). Every decision is exit 0 with nothing on stderr:
"pass" expects no output, "allow" the "allow" reply on stdout
(hookjson.allow, only for a wiki.py call in the call form), "block" the
"deny" reply (hookjson.deny), "ask" the "ask" reply (hookjson.ask);
conftest's guard_verdict reads them. A fixture whose case starts with
"wiki-" (the wiki.py call form) runs with cwd @WIKI@ in a guard wiki that
is a git repository: the guard allows a wiki.py call only in the wiki. A
<case>.msg beside it holds the exact message, the reply's reason (@PLUGIN@
the plugin folder as bash prints it,
@PLUGIN_DRIVE@ as Claude Code substitutes it on Windows, C:/...; @WIKI@ the
test wiki, @WIKI_BASH@ as Git Bash spells it, /c/..., and @WIKI_WIN@ with
backslashes, JSON-escaped). They run on a copy of tests/guard-wiki with
HOME=/home/u, the home the fixtures use, in-process in both modes. A few chosen fixtures
(BOUNDARY) and the launcher tests below run through hooks.json's command
(wiki.py hook guard), in both modes (docs/adr.md, 6).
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

from conftest import (IS_WIN, PLUGIN, PLUGIN_BASH, PLUGIN_P, SCRIPTS, TESTS, boundary_run, call_main,
                      copytree, git, guard_verdict, home_env, hooks_entries, hooks_guard_command, msys, norm, posix,
                      write)

FIXTURES = TESTS / "fixtures"
GUARD_WIKI = TESTS / "guard-wiki"

# A main-session call of a main_op of codebase's wrapper, in the call form,
# %s the plugin root.
CF_RUN = "python3 -I -S -X utf8 '%s/scripts/wiki.py' run codebase git.py code status"


def subst(text, wiki):
    return (text.replace("@PLUGIN_DRIVE@", PLUGIN_P).replace("@PLUGIN@", PLUGIN_BASH)
            .replace("@WIKI_BASH@", msys(wiki)).replace("@WIKI_WIN@", json.dumps(wiki.replace("/", "\\"))[1:-1])
            .replace("@WIKI@", wiki))


@pytest.fixture
def gw(tmp_path):
    return copytree(GUARD_WIKI, tmp_path / "gw")


@pytest.fixture(scope="module")
def gw_read(tmp_path_factory):
    """gw_read(git_repo) -> the guard wiki for tests that only read it (the
    guard never writes): one copy per module, made a git repository for
    git_repo=True. A fresh copy per test cost a copy, a git init and the
    guard's first reads of new files (slow on Windows), for nothing a test
    changes."""
    made = {}

    def _gw(git_repo=False):
        if git_repo not in made:
            w = copytree(GUARD_WIKI, tmp_path_factory.mktemp("gw-read") / "gw")
            if git_repo:
                git(w, "init", "-q")
            made[git_repo] = w
        return made[git_repo]
    return _gw


DECISION = {"pass": "allow", "allow": "allow", "block": "deny", "ask": "ask"}
PREFIXES = tuple(k + "-" for k in DECISION)


def _fixture_params():
    out = []
    for f in sorted(FIXTURES.glob("*/*.json")):
        case = f.stem
        if case.startswith(PREFIXES):
            out.append(pytest.param(f, id="%s/%s" % (f.parent.name, case)))
    return out


def _message(r, wiki):
    """The reason of the guard's deny or ask reply in r, "" if none."""
    return norm(guard_verdict(r)[1] or "", wiki)


@pytest.mark.parametrize("fixture", _fixture_params())
def test_fixture(fixture, gw_read, guard_run):
    _check_fixture(fixture, gw_read(_is_wiki_fixture(fixture)), guard_run)


def _is_wiki_fixture(fixture):
    return fixture.stem.split("-", 1)[1].startswith("wiki-")


def wiki_fixture(fixture, gw):
    """For a wiki- fixture (the call form): the guard wiki made a git
    repository, and a bare-root fixture skipped where the plugin's path
    can't be written bare."""
    if not _is_wiki_fixture(fixture):
        return
    if "-bare-root" in fixture.stem and not guard._CF_ROOT_BARE.fullmatch(PLUGIN_P):
        pytest.skip("the plugin's path has a character a bare root can't hold")
    if not (gw / ".git").exists():
        git(gw, "init", "-q")


def _check_fixture(fixture, gw, guard_run, launcher=False):
    wiki = str(gw).replace("\\", "/")
    wiki_fixture(fixture, gw)
    data = subst(fixture.read_bytes().decode("utf-8"), wiki)
    r = guard_run(data, wiki, launcher=launcher)
    # The decision from the name: a pass prints nothing, an allow only the
    # allow reply, a block only the deny reply, an ask only the ask reply;
    # exit 0, nothing on stderr.
    decision, reason = guard_verdict(r)
    kind = fixture.stem.split("-", 1)[0]
    assert decision == DECISION[kind], r
    assert (reason is None) == (kind == "pass"), r
    # The message, when a <case>.msg is beside it: same guard run.
    msg = fixture.with_suffix(".msg")
    if msg.is_file():
        want = subst(msg.read_bytes().decode("utf-8"), wiki).rstrip("\n")
        assert norm(reason or "", wiki) == norm(want, wiki)


# The fixtures that also cross the process boundary (hooks.json's command,
# sh, wiki.py, Python's stdin/stdout/stderr), in both modes: each covers
# something the boundary can break that the in-process run can't see.
BOUNDARY = [
    # A refusal: exit 0, the JSON deny on stdout, nothing on stderr.
    ("refusal", "push/block-git-push"),
    # Input that isn't JSON: refused the same way (fail closed).
    ("parse-failure", "push/block-truncated-json"),
    # An allow: exit 0, nothing on stdout or stderr.
    ("allow", "guard/pass-ordinary-bash"),
    # Non-ASCII in the command and in the reply: stdin and stdout encodings.
    ("non-ascii", "guard/ask-wiki-save-allow-non-ascii"),
    # Quotes, $( ) and a subshell word in the command: no shell expands the input.
    ("quoting", "guard/block-claude-subst"),
    # A PowerShell form: & "$env:..." with backslashes, the Windows tool.
    ("powershell", "guard/pass-powershell-user-skill-env"),
    # The longest input (over 2,000 characters), read whole from stdin.
    ("long-input", "guard/block-wiki-save-allow-too-long"),
    # A path rule: Write under a protected root, HOME passed through bash.
    ("path-rule", "guard/block-write-into-root"),
    # An MCP tool, refused, with its message.
    ("mcp", "push/block-mcp-github-push-files"),
    # A standard wrapper's plain .sh call (K4): the plugin's contracts read
    # from the hook's own plugin folder, the call form in the reply.
    ("standard-sh", "guard/block-standard-sh-powershell"),
]


@pytest.mark.parametrize("fixture", [pytest.param(FIXTURES / (f + ".json"), id="hooks-json/boundary-" + n)
                                     for n, f in BOUNDARY])
def test_boundary(fixture, gw_read, guard_run):
    """The chosen fixtures through hooks.json's command, whatever --e2e
    says: same exit code, output and message as in-process."""
    _check_fixture(fixture, gw_read(_is_wiki_fixture(fixture)), guard_run, launcher=True)


@pytest.mark.parametrize("msg", [pytest.param(m, id="fixtures/%s has a fixture" % m.name)
                                 for m in sorted(FIXTURES.glob("*/*.msg"))])
def test_message_has_fixture(msg):
    """Every message is checked (test_fixture): a pass-, allow-, block- or ask- fixture beside it."""
    assert msg.with_suffix(".json").is_file() and msg.stem.startswith(PREFIXES)


# --- the checks: an ordered list, each one tested -------------------------

@pytest.mark.checks("guard/no-push-first")
def test_no_push_first():
    """git push is checked before anything else can decide."""
    assert guard.CHECKS[0] is guard.no_push


@pytest.mark.checks("guard/model-callable")
def test_model_callable():
    """The wiki.py commands a tool call may run, and run; never
    install-source-file, hook or guard-canary. Each but run and expand-saved
    names a former .sh script the guard refuses with the call form
    (old_script)."""
    assert guard.MODEL_CALLABLE == {"ocr", "sync-status", "lint", "wiki-check", "sources",
                                    "decode-download", "expand-saved", "file-snapshot", "save", "run"}
    assert [guard.old_script("/x/scripts/%s.sh" % c) for c in sorted(guard.MODEL_CALLABLE)] == [
        "" if c in ("run", "expand-saved") else c for c in sorted(guard.MODEL_CALLABLE)]
    assert [guard.old_script(s) for s in ("scripts/lint.sh", "/x/myscripts/lint.sh", "/x/scripts/lint.py",
                                          "/x/scripts/run.sh", "/x/scripts/hook.sh", None)] == [
        "lint", "", "", "", "", ""]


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
    assert guard_verdict(r)[0] == "deny", r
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
    # None of these commands holds a tab (test_parse_tab).
    assert _parsed(path) == dict(want, tab=False, readings=())


@pytest.mark.checks("hookjson/parse-tab")
def test_parse_tab():
    """A tab in the command becomes a space, and tab says it was there."""
    call = hookjson.parse(_bash_input("Bash", {"command": "echo 'a\tb'"}).encode())
    assert (call.command, call.tab) == ("echo 'a b'", True)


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
    pytest.param("WebFetch", {"url": "https://example.com"}, ("unknown", "", ""),
                 id="hookjson/parse-former-harmless"),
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
    pytest.param("TodoWrite", True, id="hookjson/parse-former-harmless-non-string"),
    pytest.param("NoSuchTool", True, id="hookjson/parse-unknown-non-string"),
    pytest.param("Bash", False, id="hookjson/parse-shell-non-string"),
    pytest.param("Write", False, id="hookjson/parse-write-non-string"),
    pytest.param("Grep", False, id="hookjson/parse-read-non-string"),
])
def test_parse_non_string(tool, parsed):
    assert (hookjson.parse(_bash_input(tool, ODD_INPUT).encode()) is not None) == parsed


@pytest.mark.parametrize("tool,want", [
    pytest.param("mcp__example__write_page", "allow", id="guard/mcp-non-string-input"),
    pytest.param("TodoWrite", "allow", id="guard/former-harmless-non-string-input"),
    pytest.param("NoSuchTool", "allow", id="guard/unknown-non-string-input"),
    pytest.param("write_bash", "deny", id="guard/denied-non-string-input"),
])
def test_non_string_input(tool, want, gw_read, guard_run):
    gw = gw_read()
    assert guard_verdict(guard_run(_bash_input(tool, ODD_INPUT), str(gw)))[0] == want


# The former hookjson.HARMLESS list (#311): unknown now, and passing.
FORMER_HARMLESS = (
    "Agent", "Artifact", "AskUserQuestion", "CronCreate", "CronDelete", "CronList",
    "EndConversation", "EnterPlanMode", "EnterWorktree", "ExitPlanMode", "ExitWorktree",
    "ListAgents", "ListMcpResourcesTool", "PushNotification", "ReadMcpResourceTool", "ReadNotifications",
    "RemoteTrigger", "ReportFindings", "ScheduleWakeup", "SendFeedback", "SendMessage",
    "SendUserFile", "ShareOnboardingGuide", "Skill", "SubagentHandback", "TaskCreate", "TaskGet",
    "TaskList", "TaskStop", "TaskUpdate", "TaskOutput", "TodoWrite", "ToolSearch",
    "WaitForMcpServers", "WebFetch", "WebSearch", "Workflow", "Task", "BashOutput", "KillShell",
    "skill", "stop_bash", "task_complete", "tool_search_tool", "store_memory", "list_sessions",
    "send_session_message", "write_agent", "read_agent", "list_agents", "read_powershell",
    "list_powershell", "stop_powershell", "read_bash", "list_bash",
)


def _recorded_tools():
    """The tool names of the recorded PreToolUse payloads (tests/fixtures/clients/)."""
    return {json.loads(f.read_text(encoding="utf-8"))["tool_name"]
            for f in sorted((FIXTURES / "clients").glob("*-pre-*.json"))}


@pytest.mark.checks("hookjson/denied-list")
def test_denied_list(gw_read):
    """hookjson.DENIED: no tool the guard classifies is on it, every name
    has its reason, and each is refused by known_tool with that reason."""
    assert set(hookjson.DENIED) == {"write_bash", "write_powershell",
                                    "view", "create", "apply_patch", "str_replace_editor"}
    assert not {t.lower() for t in hookjson._KINDS} & set(hookjson.DENIED)
    wiki = str(gw_read()).replace("\\", "/")
    for key, why in hookjson.DENIED.items():
        assert key == key.lower() and why
        # Any case: a client sending another spelling is refused too.
        for tool in (key, key.upper(), key.capitalize()):
            assert hookjson.kind(tool) == "unknown"
            call = hookjson.parse(_bash_input(tool, {"x": "y"}).encode())
            got = guard.known_tool(call, guard.Context(call))
            assert got == "%s is not allowed in wiki sessions: %s." % (tool, why)
            assert _deciding_check(_bash_input(tool, {"x": "y"}, cwd=wiki), wiki) == "known_tool", tool


# Copilot's native names and case variants of the tools the guard checks
# (docs/development.md, "Agents"): refused, never passed unchecked.
OTHER_SPELLINGS = ("bash", "powershell", "edit", "grep", "glob", "BASH", "write", "read", "monitor",
                   "multiedit", "notebookedit", "Powershell", "MultiEDIT", "notebookEdit")


@pytest.mark.checks("guard/other-spelling-refused")
def test_other_spelling_refused(gw_read):
    """An unknown tool whose name is a classified tool's in another case
    is refused by known_tool, with a shell or write input that would
    otherwise pass unchecked; Claude's own spellings stay classified."""
    wiki = str(gw_read()).replace("\\", "/")
    ti = {"command": "rm -rf /", "file_path": "/etc/x"}
    for tool in OTHER_SPELLINGS:
        assert hookjson.kind(tool) == "unknown" and hookjson.other_spelling(tool), tool
        call = hookjson.parse(_bash_input(tool, ti).encode())
        assert guard.known_tool(call, guard.Context(call)) == (
            "%s is not allowed in wiki sessions: it is another spelling of a tool the guard checks under "
            "its own name; refused so a client change can't skip the checks." % tool)
        assert _deciding_check(_bash_input(tool, ti, cwd=wiki), wiki) == "known_tool", tool
    assert not any(hookjson.other_spelling(t) for t in hookjson._KINDS)
    assert not hookjson.other_spelling("TodoWrite") and not hookjson.other_spelling("bash2")


PASSING = sorted({*FORMER_HARMLESS, "LSP", "web_fetch", "fetch_copilot_cli_documentation", "NoSuchTool",
                  "report_intent", "sql", "session_store_sql", "session_artifacts", "dynamic_workflows_manage",
                  "extensions_manage", "tool_search_tool"} | (_recorded_tools() - set(hookjson._KINDS)))


@pytest.mark.parametrize("where", ["wiki", "no-wiki", "broken-wiki"])
@pytest.mark.checks("guard/unknown-passes")
def test_unknown_passes(where, gw, tmp_path):
    """An unclassified tool without a dash passes to the client's own
    policy (no reply): the former HARMLESS names, the recorded built-ins,
    LSP, Copilot's web_fetch and fetch_copilot_cli_documentation, a
    made-up one; in a wiki, outside one, and in a broken wiki."""
    assert set(PASSING) >= _recorded_tools() - set(hookjson._KINDS)
    if where == "broken-wiki":
        BROKEN["instance-no-frontmatter"](gw)
    wiki = str(gw if where != "no-wiki" else tmp_path).replace("\\", "/")
    for tool in PASSING:
        assert hookjson.kind(tool) == "unknown", tool
        assert _deciding_check(_bash_input(tool, {"x": "y"}, cwd=wiki), wiki) == "", tool


class _Untouchable(guard.Context):
    """A Context whose sources and copilot-reads.md rows raise if read."""
    __slots__ = ()

    @property
    def sources(self):
        raise AssertionError("sources read")

    def copilot_reads(self):
        raise AssertionError("copilot-reads.md read")


@pytest.mark.parametrize("tool", ["TodoWrite", "Agent", "NoSuchTool", "write_bash", "create_github_pr"])
@pytest.mark.checks("guard/unknown-short-cut")
def test_unknown_short_cut(tool, gw_read):
    """decide's short cut: an unknown tool without a dash reads no source
    file and no copilot-reads.md row (a Context whose both raise), in a
    wiki with instances; only known_tool judges it."""
    wiki = str(gw_read()).replace("\\", "/")
    assert list((gw_read() / INST).glob("*.md"))
    got = []

    def run():
        call = hookjson.parse(_bash_input(tool, {"x": "y"}, cwd=wiki).encode())
        check = guard.decide(call, _Untouchable(call))[0]
        got.append(check.__name__ if check else "")
    call_main(run, None, env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": wiki})
    assert got == ["known_tool" if tool in ("write_bash", "create_github_pr") else ""]


@pytest.mark.checks("guard/dashed-unknown-refused")
def test_dashed_unknown_refused(gw, tmp_path):
    """Every unopened Copilot MCP name <server>-<tool> is refused by
    known_tool in the guard wiki (not bound for Copilot: literal bindings)
    and a broken one; in a folder with no sources (bound for Copilot) only
    one holding github, which gets the GitHub refusal (O1, #311: the others
    were refused there in phase 1)."""
    for where in ("wiki", "no-wiki", "broken-wiki"):
        if where == "broken-wiki":
            BROKEN["instance-no-frontmatter"](gw)
        wiki = str(gw if where != "no-wiki" else tmp_path).replace("\\", "/")
        for tool in ("acme-get_page", "spikemcp-probe", "github-create_pull_request"):
            want = "" if where == "no-wiki" and "github" not in tool else "known_tool"
            assert _deciding_check(_bash_input(tool, {"x": "y"}, cwd=wiki), wiki) == want, (where, tool)
    call = hookjson.parse(_bash_input("github-create_pull_request", {}).encode())
    assert guard.known_tool(call, guard.Context(call)).startswith("github-create_pull_request is a GitHub tool")


# --- hooks.json: one guard command, run as Claude Code runs it ------------

HOOKS = (PLUGIN / "hooks" / "hooks.json").read_text()


@pytest.mark.checks("hooks-json/guard")
def test_hooks_json_guard():
    assert hooks_guard_command()


@pytest.mark.checks("hooks-json/matcher")
def test_hooks_json_matcher():
    matchers = [h["matcher"] for h in json.loads(HOOKS)["hooks"]["PreToolUse"]]
    assert matchers == ["*"]


@pytest.mark.checks("hooks-json/sync-status-matcher")
def test_hooks_json_sync_status_matcher():
    """The sync status (and its open-questions reminder) runs at startup and
    after /clear, not on resume or compaction."""
    groups = [g for g in json.loads(HOOKS)["hooks"]["SessionStart"]
              if any(h["command"].endswith(" hook session-start status") for h in g["hooks"])]
    assert [g.get("matcher") for g in groups] == ["startup|clear"]


@pytest.mark.parametrize("tool,ti,want", [
    pytest.param("Monitor", {"command": "git push"}, "deny", id="hooks-json/monitor-push"),
    pytest.param("Monitor", {"ws": {"url": "wss://example.com/x"}}, "allow", id="hooks-json/monitor-ws"),
    pytest.param("NotebookEdit", {"notebook_path": "/home/u/Scans/a.ipynb", "new_source": "x"}, "deny",
                 id="hooks-json/notebook-edit-root"),
    pytest.param("mcp__example__search", {"query": ["x"]}, "allow", id="hooks-json/mcp"),
    pytest.param("WebSearch", {"query": "x"}, "allow", id="hooks-json/harmless"),
    pytest.param("LSP", {"file_path": "/home/u/src/components/A.java"}, "allow",
                 id="hooks-json/unknown"),
    pytest.param("write_bash", {"shellId": "s1", "input": "x"}, "deny", id="hooks-json/denied"),
])
def test_hooks_json_every_tool(tool, ti, want, gw_read, guard_run):
    """The matcher sends every tool to the guard; through hooks.json's
    command, whatever --e2e says."""
    gw = gw_read()
    assert guard_verdict(guard_run(_bash_input(tool, ti), str(gw), launcher=True))[0] == want


@pytest.mark.checks("hooks-json/guard-once")
def test_hooks_json_guard_once():
    """One hook runs the guard, PreToolUse's; its two lines (command,
    powershell) each start it once."""
    hooks = [h for _, _, h in hooks_entries() if "hook guard" in h["command"] + h.get("powershell", "")]
    assert len(hooks) == 1
    assert [h["command"].count("hook guard") for h in hooks] == [1]
    assert [h["powershell"].count("hook guard") for h in hooks] == [1]
    assert sum("hook guard" in ln for ln in HOOKS.splitlines()) == 2


# The command line under sh, bash and dash (Claude Code runs hook commands
# with sh, which on Linux is often dash): tests/test_hooks_e2e.py.


@pytest.mark.checks("guard/crash-blocks")
def test_crash_blocks(run, gw_read, tmp_path, hook_python):
    """guard.py's last resort: an exception blocks (exit 2), never passes.
    A copy of the plugin whose hookjson.parse raises."""
    gw = gw_read()
    plug = copytree(PLUGIN, tmp_path / "plug")
    hj = plug / "scripts" / "hookjson.py"
    write(hj, hj.read_text() + "\n\ndef parse(data):\n    raise RuntimeError('boom')\n")
    r = run(["bash", "-c", hooks_guard_command()], merged=True, input=b'{"tool_name":"Bash"}',
            env=dict(hook_python.env(), CLAUDE_PLUGIN_ROOT=posix(plug), CLAUDE_PROJECT_DIR=str(gw)))
    assert r.rc == 2
    assert b"guard.py failed (RuntimeError); refusing (fail closed)." in r.merged


# --- a plugin that runs from a git clone (the cloud setup script's) --------

def _clone_cases():
    """(id, git clone?, tool, input with @TOP@ the clone, want). Reads of the
    clone follow the plugin root's rules: refused in a shell command (its
    text names a protected path), allowed through Read."""
    top, plug = "@TOP@", "@TOP@/plugins/wiki"
    return [
        ("checkout", True, "Bash", {"command": "git -C %s checkout x" % top}, "deny"),
        ("git-dir", True, "Bash", {"command": "git --git-dir=%s/.git reset --hard x" % top}, "deny"),
        ("rev-parse", True, "Bash", {"command": "git -C %s rev-parse --short HEAD" % top}, "deny"),
        ("tilde", True, "Bash", {"command": "git -C ~/clone checkout x"}, "deny"),
        ("write-git", True, "Write", {"file_path": top + "/.git/HEAD", "content": "x"}, "deny"),
        ("write-top", True, "Edit", {"file_path": top + "/README.md", "old_string": "a",
                                     "new_string": "b"}, "deny"),
        ("read-git-head", True, "Read", {"file_path": top + "/.git/HEAD"}, "allow"),
        ("ordinary", True, "Bash", {"command": "git status"}, "allow"),
        ("wrapper", True, "Bash", {"command": CF_RUN % plug}, "allow"),
        ("no-git", False, "Bash", {"command": "git -C %s checkout x" % top}, "allow"),
    ]


@pytest.mark.parametrize("git_clone,tool,ti,want", [
    pytest.param(*c[1:], marks=pytest.mark.checks("guard/clone-" + c[0]), id=c[0])
    for c in _clone_cases()])
def test_plugin_clone(git_clone, tool, ti, want, run, gw_read, tmp_path, hook_python):
    """The guard of a plugin at <top>/plugins/wiki, <top> a git clone (it
    has .git): <top> is protected as the plugin folder is, so a session
    can't check out another commit or edit .git/ to change its own guard.
    Run through hooks.json's command from a copy of the plugin. The wiki is
    a git repository: the wrapper case is a call-form call, which runs only
    in the wiki."""
    gw = gw_read(True)
    top = tmp_path / "clone"
    plug = copytree(PLUGIN, top / "plugins" / "wiki")
    if git_clone:
        (top / ".git").mkdir()
    data = json.dumps({"session_id": "t", "cwd": posix(gw), "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_use_id": "x",
                       "tool_input": json.loads(json.dumps(ti).replace("@TOP@", posix(top)))})
    env = dict(home_env(posix(tmp_path)), CLAUDE_PLUGIN_ROOT=posix(plug), CLAUDE_PROJECT_DIR=posix(gw),
               **hook_python.env())
    cmd = ("unset HOME; " if IS_WIN else "") + hooks_guard_command()
    r = run(["bash", "-c", cmd], env=env, input=data.encode("utf-8"))
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if want == "deny":
        assert "protected" in reason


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
    ("write", True, "Write", {"file_path": "@TOP@/" + SIBLING_MD, "content": "x"}, "deny"),
    ("bash-rm", True, "Bash", {"command": "rm -rf @TOP@/plugins/teams-reader"}, "deny"),
    ("gitbash-form", True, "Bash", {"command": "cat @TOP_BASH@/plugins/teams-reader/READER.md"}, "deny"),
    ("windows-backslash", True, "Edit", {"file_path": "@TOP_WIN@\\plugins\\teams-reader\\READER.md",
                                         "old_string": "a", "new_string": "b"}, "deny"),
    ("tilde", True, "Bash", {"command": "cat ~/clone/plugins/teams-reader/READER.md"}, "deny"),
    ("powershell", True, "PowerShell", {"command": "Remove-Item '@TOP_WIN@\\plugins\\teams-reader\\README.md'"}, "deny"),
    # No .git: the clone isn't protected, so its sibling plugins are open (docs/guard.md, Known gaps).
    ("no-git", False, "Write", {"file_path": "@TOP@/" + SIBLING_MD, "content": "x"}, "allow"),
]


@pytest.mark.parametrize("git_clone,tool,ti,want", [
    pytest.param(*c[1:], id="guard/clone-sibling-" + c[0]) for c in CLONE_SIBLING])
def test_clone_sibling(git_clone, tool, ti, want, tmp_path, gw_read, monkeypatch):
    """The guard of a plugin at <top>/plugins/wiki of a git clone: a reader
    plugin beside it (<top>/plugins/teams-reader) is inside the protected
    clone, in every spelling."""
    gw = gw_read()
    top = tmp_path / "clone"
    plug = _place(top / "plugins" / "wiki")
    if git_clone:
        (top / ".git").mkdir()
    r = _placed_run(tmp_path, gw, monkeypatch, plug, tool, _tokens(ti, top))
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if want == "deny":
        assert "protected" in reason


# The guard matches paths without case, but a message names the path as
# the call wrote it: a plugin in a folder with capitals (a clone or
# worktree under such a folder, issue #164) gets the fixtures' exact
# messages, @PLUGIN@ in its own case, on any system and clone path.
@pytest.mark.parametrize("case", ["block-unknown-type-script", "block-sources-sh-piped"])
def test_message_case_plugin(case, tmp_path, gw_read, monkeypatch):
    gw = gw_read()
    plug = _place(tmp_path / "Wiki-Tools" / "plugins" / "wiki")
    fixture = FIXTURES / "guard" / (case + ".json")
    shown = msys(posix(plug))
    data = fixture.read_text(encoding="utf-8").replace("@PLUGIN@", shown)
    monkeypatch.setattr(contract, "PLUGIN", posix(plug))
    r = call_main(guard.main, None, input=data.encode("utf-8"),
                  env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw)})
    want = fixture.with_suffix(".msg").read_text(encoding="utf-8").rstrip("\n").replace("@PLUGIN@", shown)
    assert guard_verdict(r) == ("deny", want)


STD_SH = ("the plugin's source wrappers run only in the call form: {wiki} run %s %s <arguments>, as the "
          "type's contract lists them ({wiki} sources contract %s); a plain call of %s is refused.")


@pytest.mark.checks("guard/standard-sh-listed-still-refused")
@pytest.mark.parametrize("tool,path", [("Bash", "@TOP_BASH@"), ("Bash", "@TOP@"), ("Monitor", "@TOP_BASH@"),
                                       ("PowerShell", "@TOP_WIN@"), ("Bash", "~/other/plugins/wiki")])
def test_standard_sh_listed(tool, path, tmp_path, gw_read, monkeypatch):
    """A standard type whose contract lists a .sh wrapper, the file there (no
    type of the plugin has one; a copy of the plugin made so): its plain
    call was allowed and is refused, by a subagent too, from every shell
    tool, in the plugin and in another folder, naming the call form with
    that wrapper."""
    plug = _place(tmp_path / "plugins" / "wiki")
    c = plug / "sources" / "codebase" / "SOURCE.md"
    write(c, c.read_text(encoding="utf-8").replace("\nscripts:\n", "\nscripts:\n  - x.sh\n", 1))
    write(plug / "sources" / "codebase" / "x.sh", "echo x\n")
    sep = "\\" if "WIN" in path else "/"
    ti = _tokens({"command": "bash %s code status" % sep.join([path, "sources", "codebase", "x.sh"])}, plug)
    monkeypatch.setattr(contract, "PLUGIN", posix(plug))
    for extra in (None, {"agent_id": "a1", "agent_type": "wiki:source-researcher"}):
        data = _bash_input(tool, ti, cwd=posix(gw_read()), extra=extra)
        r = call_main(guard.main, None, input=data.encode("utf-8"),
                      env={"HOME": posix(tmp_path), "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw_read())})
        assert guard_verdict(r) == ("deny", "wiki guard: " + STD_SH % ("codebase", "x.sh", "codebase", "x.sh")), r


LOCAL_SH = [
    # A wiki's local type: the plain call of a wrapper its contract lists
    # stays allowed, in the main session and for a subagent.
    ("guard/local-sh-plain-still-allowed", "bookish/fetch.sh books list", None, "allow"),
    ("guard/local-sh-plain-still-allowed", "bookish/fetch.sh books list", "wiki:source-researcher", "allow"),
    # A local agent_only type: its main_ops in the main session, every
    # operation for a subagent, as before.
    ("guard/local-sh-agent-only-main-op", "vault/peek.sh vault status", None, "allow"),
    ("guard/local-sh-agent-only-main-op", "vault/peek.sh vault grep ref foo", None, "deny"),
    ("guard/local-sh-agent-only-main-op", "vault/peek.sh vault grep ref foo", "wiki:source-researcher", "allow"),
]


@pytest.mark.parametrize("call,agent,want", [pytest.param(*c[1:], marks=pytest.mark.checks(c[0])) for c in LOCAL_SH])
def test_local_sh(call, agent, want, gw_read, guard_run):
    extra = {"agent_id": "a1", "agent_type": agent} if agent else None
    data = _bash_input("Bash", {"command": "bash .claude/sources/types/" + call}, extra=extra)
    r = guard_run(data, str(gw_read()))
    assert guard_verdict(r)[0] == want, r
    if want == "deny":
        assert "only subagents may" in _message(r, str(gw_read())), r


# A plugin installed in a plugins folder that CLAUDE_CONFIG_DIR or
# CLAUDE_CODE_PLUGIN_CACHE_DIR moves outside .claude, where the
# .claude/plugins segment doesn't reach: <X>/plugins/cache/<marketplace>/<plugin>/<version>.
# The folder is protected only when the plugin's path has exactly that layout.
CACHE_ENVS = [
    ("config", lambda x, t: {"CLAUDE_CONFIG_DIR": posix(x)}, "deny"),
    ("cache-dir", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(x) + "/plugins"}, "deny"),
    ("config-backslash", lambda x, t: {"CLAUDE_CONFIG_DIR": posix(x).replace("/", "\\")}, "deny"),
    ("config-tilde", lambda x, t: {"CLAUDE_CONFIG_DIR": "~/cfg"}, "deny"),
    # The variable naming the cache folder itself: <root>/<marketplace>/<plugin>/<version>.
    ("cache-dir-cache", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(x) + "/plugins/cache"}, "deny"),
    ("none", lambda x, t: {}, "allow"),
    ("elsewhere", lambda x, t: {"CLAUDE_CONFIG_DIR": posix(t) + "/other"}, "allow"),
    # The plugin is under it, but not in the cache layout.
    ("cache-dir-above", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(x)}, "allow"),
    ("relative", lambda x, t: {"CLAUDE_CODE_PLUGIN_CACHE_DIR": "plugins"}, "allow"),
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
            w = {"root": want, "notes": "allow",
                 "config-var": "deny" if env_id in ("config", "config-backslash", "config-tilde") else "allow",
                 "cache-var": "deny" if env_id in ("cache-dir", "cache-dir-cache") else "allow"}[kind]
            if (env_id, call_id) == ("cache-dir-cache", "installed-json"):
                w = "allow"
            out.append(pytest.param(env, tool, ti, w, id="guard/cache-root-%s-%s" % (env_id, call_id)))
        out.append(pytest.param(env, "Write", {"file_path": "@GW@/wiki/a.md", "content": "x"}, "allow",
                                id="guard/cache-root-%s-wiki-page" % env_id))
    return out


@pytest.fixture(scope="module")
def cache_layout(tmp_path_factory):
    """(home, X, the plugin placed in X's cache layout, the guard wiki), made
    once per module: the cases only read them (as gw_read)."""
    t = tmp_path_factory.mktemp("cache-root")
    x = t / "cfg"
    assert ".claude" not in posix(x)
    plug = _place(x / "plugins" / "cache" / "wiki-tools" / "wiki" / "1.0.0")
    return t, x, plug, copytree(GUARD_WIKI, t / "gw")


@pytest.mark.parametrize("env,tool,ti,want", _cache_params())
def test_plugin_cache_root(env, tool, ti, want, cache_layout, monkeypatch):
    t, x, plug, gw = cache_layout
    r = _placed_run(t, gw, monkeypatch, plug, tool, _cache_ti(ti, x, gw), env(x, t))
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if want == "deny":
        assert "protected" in reason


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
    assert guard_verdict(r)[0] == "allow", r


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
        ("sibling-path-write", kept, "Write", {"file_path": "@R@-notes/a.md", "content": "x"}, "allow"),
        ("sibling-path-ls", kept, "Bash", {"command": "ls @R@-notes"}, "allow"),
        ("control-write", kept, "Write", {"file_path": "@R@/cache/wiki-tools/teams-reader/1.0.0/a.md",
                                          "content": "x"}, "deny"),
        ("control-ls-end", kept, "Bash", {"command": "ls @R@"}, "deny"),
        ("control-quoted", kept, "Bash", {"command": 'ls "@R@"'}, "deny"),
        ("wiki-prefix-write", wiki_prefix, "Write", page, "allow"),
        ("wiki-prefix-ls", wiki_prefix, "Bash", {"command": "ls @W@"}, "allow"),
        ("home-prefix-write", home_prefix, "Write", page, "allow"),
        ("home-prefix-ls", home_prefix, "Bash", {"command": "ls ~/gw"}, "allow"),
        # The folder stays protected beside a wiki or home whose name only begins with it.
        ("wiki-prefix-sibling", wiki_prefix, "Write", sibling, "deny"),
        ("home-prefix-sibling", home_prefix, "Write", sibling, "deny"),
        ("wiki-space-write", wiki_space, "Write", page, "allow"),
        ("wiki-space-ls", wiki_space, "Bash", {"command": 'ls "@W@"'}, "allow"),
        ("home-space-write", home_space, "Write", page, "allow"),
        ("home-space-ls", home_space, "Bash", {"command": 'ls "@W@"'}, "allow"),
    ]


@pytest.mark.parametrize("setup,tool,ti,want", [
    pytest.param(*c[1:], id="guard/cache-root-prefix-" + c[0]) for c in _prefix_cases()])
def test_plugin_cache_root_prefix(setup, tool, ti, want, tmp_path, monkeypatch):
    r_dir, plug, w, home = setup(tmp_path)
    ti = json.loads(json.dumps(ti).replace("@R@", posix(r_dir)).replace("@W@", posix(w)))
    r = _placed_run(tmp_path, w, monkeypatch, plug, tool, ti,
                    {"HOME": posix(home), "CLAUDE_CODE_PLUGIN_CACHE_DIR": posix(r_dir)})
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if want == "deny":
        assert "protected" in reason


@pytest.mark.boundary("guard/boundary-cache-root",
                      "CLAUDE_CONFIG_DIR reaches guard.py through hooks.json's command and wiki.py; "
                      "the plugin folder comes from guard.py's own place")
def test_plugin_cache_root_boundary(tmp_path, gw_read, monkeypatch, run, hook_python):
    gw = gw_read()
    x = tmp_path / "cfg"
    plug = x / "plugins" / "cache" / "wiki-tools" / "wiki" / "1.0.0"
    ti = {"file_path": posix(x) + "/plugins/cache/wiki-tools/teams-reader/1.0.0/skills/ms-teams/SKILL.md",
          "content": "x"}
    if boundary_run():
        copytree(PLUGIN, plug)
        env = dict(home_env(posix(tmp_path)), CLAUDE_PLUGIN_ROOT=posix(plug), CLAUDE_PROJECT_DIR=posix(gw),
                   CLAUDE_CONFIG_DIR=posix(x), **hook_python.env())
        cmd = ("unset HOME; " if IS_WIN else "") + hooks_guard_command()
        r = run(["bash", "-c", cmd], env=env, input=_bash_input("Write", ti, cwd=posix(gw)).encode("utf-8"))
    else:
        _place(plug)
        r = _placed_run(tmp_path, gw, monkeypatch, plug, "Write", ti, {"CLAUDE_CONFIG_DIR": posix(x)})
    decision, reason = guard_verdict(r)
    assert decision == "deny", r
    assert "protected" in reason


@pytest.mark.checks("guard/no-typing-at-run-time")
def test_no_typing_at_run_time():
    """AGENTS.md's run-time rule: the guard's modules import `typing` only
    under TYPE_CHECKING, so a hook never pays for it. Imported as
    the hooks run the guard (-I -S -X utf8)."""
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
                 "mcp__claude_ai_Atlassian_MCP__executeRead", "deny", id="guard/reader-broken-named"),
    pytest.param("  - find project: mcp__claude_ai_Atlassian_MCP__executeRead name=",
                 "mcp__claude_ai_Atlassian_MCP__executeRead", "deny", id="guard/reader-broken-limit"),
    pytest.param("  - find project mcp__claude_ai_Atlassian_MCP__executeRead name=listJiraProjects",
                 "mcp__claude_ai_Google_Calendar__list_events", "allow", id="guard/reader-broken-other-tool"),
])
def test_reader_broken(item, tool, want, gw, guard_run):
    inst(gw, "x", "jira", "reader:", item)
    assert guard_verdict(guard_run(_mcp(tool, name="listJiraProjects"), str(gw)))[0] == want


@pytest.mark.parametrize("lines,ti,agent,want", [
    # Another instance binds the dispatcher without a limit: no limit applies.
    pytest.param(("reader:", "  - search: mcp__claude_ai_Atlassian_MCP__executeRead"),
                 {"name": "getConfluencePage"}, "", "allow", id="guard/reader-free-elsewhere"),
    # Another instance's limit adds its value.
    pytest.param(("reader:", "  - search: mcp__claude_ai_Atlassian_MCP__executeRead name=searchJira"),
                 {"name": "searchJira"}, "", "allow", id="guard/reader-limit-union"),
    # Values compare exactly.
    pytest.param((), {"name": "listjiraprojects"}, "", "deny", id="guard/reader-limit-case"),
    # A subagent is held to the binding too.
    pytest.param((), {"name": "getConfluencePage"}, "a1", "deny", id="guard/reader-limit-subagent"),
])
def test_reader_limits(lines, ti, agent, want, gw, guard_run):
    if lines:
        inst(gw, "y", "jira", *lines)
    data = _bash_input("mcp__claude_ai_Atlassian_MCP__executeRead", ti, extra={"agent_id": agent} if agent else None)
    assert guard_verdict(guard_run(data, str(gw)))[0] == want


# mcp:<server>/<tool> items bind mcp__<server>__<tool> as a literal does
# (docs/adr.md, 11); a reader item of a newer form leaves the wiki usable
# and refuses the MCP tools it names unless another item binds them.
EX = "mcp__example_srv__executeRead"
FIND = "  - find project: mcp:example_srv/executeRead name=listProjects"


def _decide_mcp(gw, guard_run, tool, **ti):
    return guard_verdict(guard_run(_mcp(tool, **ti), str(gw)))[0]


@pytest.mark.parametrize("lines,ti,want", [
    pytest.param((FIND,), {"name": "other"}, "deny", id="guard/reader-mcp-limit-other"),
    pytest.param((FIND,), {"name": "listProjects"}, "allow", id="guard/reader-mcp-limit"),
    pytest.param(("  - search: mcp:example_srv/executeRead",), {"name": "other"}, "allow",
                 id="guard/reader-mcp-free"),
    # @copilot gives no Claude rule, but the guard reads its limit as a
    # literal's (its tool's local name).
    pytest.param(("  - find project: mcp:example_srv/executeRead name=listProjects @copilot",),
                 {"name": "other"}, "deny", id="guard/reader-mcp-copilot-limit"),
    # A literal's limit and an mcp: item's limit on the same tool add up.
    pytest.param((FIND, "  - search: mcp__example_srv__executeRead name=search"), {"name": "search"}, "allow",
                 id="guard/reader-mcp-union-with-literal"),
    pytest.param((FIND, "  - search: mcp__example_srv__executeRead name=search"), {"name": "other"}, "deny",
                 id="guard/reader-mcp-union-other"),
])
def test_reader_mcp(lines, ti, want, gw, guard_run):
    inst(gw, "x", "jira", "reader:", *lines)
    assert _decide_mcp(gw, guard_run, EX, **ti) == want
    assert guard_verdict(guard_run(ORDINARY, str(gw)))[0] == "allow"


@pytest.mark.checks("guard/reader-mcp-copilot-cross-instance")
def test_reader_mcp_copilot_cross_instance(gw, guard_run):
    """An unlimited @copilot item in one instance lifts another's Claude
    limit on the same tool, as an unlimited literal does: the guard reads
    the marker as no limit. Validation refuses one tool bound both with and
    without @copilot (readers.instance_errors); the guard doesn't."""
    inst(gw, "x", "jira", "reader:", FIND)
    inst(gw, "y", "jira", "reader:", "  - search: mcp:example_srv/executeRead @copilot")
    assert _decide_mcp(gw, guard_run, EX, name="other") == "allow"


@pytest.mark.checks("guard/reader-mcp-broken-named")
def test_reader_mcp_broken_named(gw, guard_run):
    """An mcp: item that doesn't parse (a '__' in the server) breaks the
    wiki, and the tool it names is refused."""
    inst(gw, "x", "jira", "reader:", "  - search: mcp:a__b/t")
    data = gbash("ls")
    r = guard_run(data, str(gw))
    assert guard_verdict(r)[0] == "deny"
    assert _deciding_check(data, str(gw)) == "broken_sources"
    assert _decide_mcp(gw, guard_run, "mcp__a__b__t") == "deny"
    assert _deciding_check(_mcp("mcp__a__b__t"), str(gw)) == "reader_tools"


@pytest.mark.parametrize("item", [
    pytest.param("  - read page: plugin:page", id="guard/reader-plugin-not-broken"),
    # Malformed: once an error that broke the wiki, now a newer form like any
    # unknown <word>: form (the plugin: form is withdrawn).
    pytest.param("  - read page: plugin:Bad name=x", id="guard/reader-plugin-malformed-not-broken"),
    pytest.param("  - read page: future:page", id="guard/reader-newer-not-broken"),
    pytest.param("  - read page: mcp:example_srv/t @future", id="guard/reader-newer-marker-not-broken"),
])
def test_reader_forms_not_broken(item, gw, guard_run):
    """Newer-form reader items, the withdrawn plugin: form among them, leave
    the wiki usable."""
    inst(gw, "x", "jira", "reader:", item)
    assert guard_verdict(guard_run(ORDINARY, str(gw)))[0] == "allow"


@pytest.mark.parametrize("item,tool", [
    pytest.param("  - read page: mcp:example_srv/t @future", "mcp__example_srv__t", id="guard/reader-newer-tool-refused"),
    pytest.param("  - read page: mcp__example_srv__t name=x @future", "mcp__example_srv__t",
                 id="guard/reader-newer-literal-refused"),
    # The cloud name of a paired server too (sources/connectors.md).
    pytest.param("  - read page: mcp:claude_ai_Atlassian_MCP/t @future", "mcp__Atlassian_MCP__t",
                 id="guard/reader-newer-cloud-refused"),
    pytest.param("  - read page: mcp:claude_ai_Atlassian_MCP/t @future", "mcp__Atlassian-MCP__t",
                 id="guard/reader-newer-cloud-hyphen-refused"),
])
def test_reader_newer_tool(item, tool, gw, guard_run):
    """The MCP tools of a newer-form item are refused, with a message; bound
    without a limit by another instance, they pass."""
    inst(gw, "x", "jira", "reader:", item)
    data = _mcp(tool, name="x")
    r = guard_run(data, str(gw))
    assert guard_verdict(r)[0] == "deny"
    assert "a form this copy of the wiki plugin can't read" in _message(r, str(gw))
    assert _deciding_check(data, str(gw)) == "reader_tools"
    inst(gw, "y", "jira", "reader:", "  - search: " + tool)
    assert _decide_mcp(gw, guard_run, tool, name="x") == "allow"


@pytest.mark.checks("guard/reader-newer-cloud-free-local")
def test_reader_newer_cloud_free_local(gw, guard_run):
    """A newer item's tool bound unlimited elsewhere under its local name
    passes under its cloud name too."""
    inst(gw, "x", "jira", "reader:", "  - read page: mcp:claude_ai_Atlassian_MCP/t @future")
    inst(gw, "y", "jira", "reader:", "  - search: mcp__claude_ai_Atlassian_MCP__t")
    assert _decide_mcp(gw, guard_run, "mcp__Atlassian_MCP__t", name="x") == "allow"


@pytest.mark.checks("guard/reader-newer-limited-elsewhere")
def test_reader_newer_limited_elsewhere(gw, guard_run):
    """A newer item's tool bound with a limit elsewhere: its local name
    takes that limit; its cloud name, which the guard never limits, stays
    refused."""
    inst(gw, "x", "jira", "reader:", "  - read page: mcp:claude_ai_Atlassian_MCP/t @future")
    inst(gw, "y", "jira", "reader:", "  - search: mcp__claude_ai_Atlassian_MCP__t name=ok")
    local = "mcp__claude_ai_Atlassian_MCP__t"
    assert _decide_mcp(gw, guard_run, local, name="bad") == "deny"
    assert _decide_mcp(gw, guard_run, local, name="ok") == "allow"
    data = _mcp("mcp__Atlassian_MCP__t", name="ok")
    r = guard_run(data, str(gw))
    assert guard_verdict(r)[0] == "deny"
    assert "a form this copy of the wiki plugin can't read" in _message(r, str(gw))


@pytest.mark.parametrize("item,want", [
    pytest.param("  - read page: mcp:example_srv/t @future", "deny", id="guard/reader-newer-reads-connectors"),
    pytest.param("  - read page: mcp:example_srv/t", "allow", id="guard/reader-plain-skips-connectors"),
])
def test_reader_newer_reads_connectors(item, want, tmp_path, gw, monkeypatch):
    """With no MCP deny in the wiki, a newer reader item alone makes the
    guard read sources/connectors.md (for its tools' cloud names): a
    table it can't read breaks the wiki. A plain binding reads it quietly
    (its bound tools' cloud names): an unreadable table breaks nothing."""
    for f in (gw / INST).glob("*.md"):
        f.unlink()
    inst(gw, "x", "jira", "reader:", item)
    plug = _place(tmp_path / "plug")
    write(plug / "sources" / "connectors.md", "# no frontmatter\n")
    r = _placed_run(tmp_path, gw, monkeypatch, plug, "Bash", {"command": "ls"})
    assert guard_verdict(r)[0] == want
    if want == "deny":
        assert "connectors.md' can't be used" in _message(r, str(gw))


@pytest.mark.checks("guard/reader-mcp-copilot-name-known")
def test_reader_mcp_copilot_name_known(gw, guard_run):
    """The Copilot name <server>-<tool> of a bound mcp: item is that item's
    MCP tool (J2, the exact-name rule); another tool of its server stays
    unknown (known_tool). The parity matrix: test_guard_copilot_names.py."""
    inst(gw, "x", "jira", "reader:", "  - search: mcp:example_srv/executeRead")
    data = _mcp("example_srv-executeRead", name="x")
    assert guard_verdict(guard_run(data, str(gw)))[0] == "allow"
    other = _mcp("example_srv-executeWrite", name="x")
    assert guard_verdict(guard_run(other, str(gw)))[0] == "deny"
    assert _deciding_check(other, str(gw)) == "known_tool"


@pytest.mark.checks("guard/reader-outside-wiki")
def test_reader_outside_wiki(tmp_path, guard_run):
    """Outside a wiki no binding applies."""
    data = _mcp("mcp__claude_ai_Atlassian_MCP__executeRead", name="getConfluencePage")
    assert guard_verdict(guard_run(data, str(tmp_path)))[0] == "allow"


def test_reader_allow_ignored(gw, guard_run):
    """The guard ignores reader_allow (docs/adr.md, 11), even an item that
    validation refuses: the wiki isn't broken and a bound tool still passes."""
    inst(gw, "x", "ms-teams", "reader:", "  - read file: mcp__claude_ai_Microsoft_365__read_resource",
         "reader_allow:", "  - Bash(bash */scripts/file-snapshot.sh *)", "  - Bash(curl *)")
    assert guard_verdict(guard_run(ORDINARY, str(gw)))[0] == "allow"
    assert guard_verdict(guard_run(_mcp("mcp__claude_ai_Microsoft_365__read_resource", uri="teams:///x"), str(gw)))[0] == "allow"


@pytest.mark.parametrize("name", [pytest.param(n, id="guard/fail-closed-%s" % n) for n in BROKEN])
def test_fail_closed(name, gw, guard_run):
    BROKEN[name](gw)
    assert guard_verdict(guard_run(ORDINARY, str(gw)))[0] == "deny"


@pytest.mark.checks("guard/fail-closed-first-of-two (message)")
def test_fail_closed_first_of_two_message(gw, guard_run):
    BROKEN["first-of-two"](gw)
    r = guard_run(ORDINARY, str(gw))
    assert guard_verdict(r)[0] == "deny"
    assert "/instances/a-x.md" in _message(r, str(gw))


# While broken: read-only diagnostics pass, everything else is refused.
P = PLUGIN_BASH
DIAG = [
    ("git-status", "allow", "Bash", {"command": "git status"}),
    ("git-diff-sources", "allow", "Bash", {"command": "git diff .claude/sources/instances/x.md"}),
    ("git-log", "allow", "Bash", {"command": "git log --oneline -5 -- .claude/sources"}),
    ("git-show", "allow", "Bash", {"command": "git show HEAD:.claude/sources/instances/x.md"}),
    # The old form is no diagnostic (call-form/broken-sources-diagnostic
    # tests the call form's).
    ("old-sources-show", "deny", "Bash", {"command": "bash %s/scripts/sources.sh show x" % P}),
    ("old-sources-list", "deny", "Bash", {"command": "bash %s/scripts/sources.sh list" % P}),
    ("old-sources-contract", "deny", "Bash", {"command": "bash %s/scripts/sources.sh contract gmail" % P}),
    ("sources-contract-chain", "deny", "Bash", {"command": "bash %s/scripts/sources.sh contract gmail && rm -rf wiki" % P}),
    ("sources-list-other-clone", "deny", "Bash", {"command": "bash ~/src/wiki-tools/plugins/wiki/scripts/sources.sh list"}),
    ("sources-settings", "deny", "Bash", {"command": "bash %s/scripts/sources.sh settings" % P}),
    ("lint", "deny", "Bash", {"command": "bash %s/scripts/lint.sh" % P}),
    ("git-diff-output", "deny", "Bash", {"command": "git diff --output=/tmp/x"}),
    ("git-status-chain", "deny", "Bash", {"command": "git status && rm -rf wiki"}),
    ("git-status-redir", "deny", "Bash", {"command": "git status > wiki/x.md"}),
    ("git-commit", "deny", "Bash", {"command": "git commit -m x"}),
    ("write-md", "deny", "Write", {"file_path": "/home/u/wikis/mywiki/wiki/a.md", "content": "x"}),
]


@pytest.fixture
def gb(tmp_path):
    w = copytree(GUARD_WIKI, tmp_path / "gb")
    write(w / INST / "x.md", "key: x\n")
    return w


@pytest.mark.parametrize("name,want,tool,ti", [pytest.param(*d, id="guard/broken-%s" % d[0]) for d in DIAG])
def test_broken_diagnostics(name, want, tool, ti, gb, guard_run):
    assert guard_verdict(guard_run(_bash_input(tool, ti), str(gb)))[0] == want


@pytest.mark.checks("guard/broken-message", "guard/broken-message (message)")
def test_broken_message(gb, guard_run):
    r = guard_run(_bash_input("Bash", {"command": "ls"}, cwd="/x"), str(gb))
    assert guard_verdict(r)[0] == "deny", r
    m = _message(r, str(gb))
    assert 'its first line is "key: x"' in m and "Read still works" in m


# How the plugin folder is written in a command: with ~ when it is under
# HOME, and with Windows backslashes (JSON-escaped): either is the plugin's
# folder, so a shell command naming a file in it is refused. (Until step K
# a plain call of a standard .sh wrapper in these forms was allowed; no
# standard type has one now.)
@pytest.mark.checks("guard/plugin-tilde-form")
def test_tilde_form(guard_run, gw_read):
    gw = gw_read()
    cmd = json.dumps({"tool_name": "Bash", "tool_input": {
        "command": "cp x ~/%s/sources/codebase/git.py" % PLUGIN.name}})
    r = guard_run(cmd, str(gw), home=posix(PLUGIN.parent))
    assert guard_verdict(r)[0] == "deny", r
    assert "protected '~/%s/sources'" % PLUGIN.name in _message(r, str(gw)), r


@pytest.mark.checks("guard/plugin-backslash-form")
def test_backslash_form(guard_run, gw_read):
    gw = gw_read()
    cmd = json.dumps({"tool_name": "Bash", "tool_input": {
        "command": "cp x %s\\sources\\codebase\\git.py" % PLUGIN_P.replace("/", "\\")}})
    r = guard_run(cmd, str(gw))
    assert guard_verdict(r)[0] == "deny", r
    assert "protected '@PLUGIN@/sources'" in _message(r, str(gw)), r


WIN_WRITE = _bash_input("Write", {"file_path": "C:\\Users\\u\\Pictures\\Receipts\\a.txt", "content": "x"},
                        cwd="C:\\Users\\u\\wikis\\mywiki")


@pytest.mark.parametrize("home", [pytest.param("/c/Users/u", id="guard/windows-drive-root"),
                                  pytest.param("C:\\Users\\u", id="guard/windows-drive-root-native-home")])
def test_windows_drive_root(home, gw_read, guard_run):
    gw = gw_read()
    assert guard_verdict(guard_run(WIN_WRITE, str(gw), home=home))[0] == "deny"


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
    pytest.param(_win_read(A_JAVA), "/c/Users/u", "deny", id="guard/codebase-read-windows-main"),
    pytest.param(_win_read(A_JAVA, "a1"), "/c/Users/u", "allow", id="guard/codebase-read-windows-agent"),
    # ".." at the drive root stays there: C:\..\Users is C:/Users.
    pytest.param(_win_read("C:\\..\\Users\\u\\src\\components\\A.java"), "/c/Users/u", "deny",
                 id="guard/codebase-read-windows-dotdot"),
    # A real Windows session hands Python HOME as C:\Users\u.
    pytest.param(_win_read(A_JAVA), "C:\\Users\\u", "deny", id="guard/codebase-read-windows-native-home"),
])
def test_codebase_windows(data, home, want, gc, guard_run):
    assert guard_verdict(guard_run(data, str(gc), home=home))[0] == want


def _win_bash(cmd, tool="Bash"):
    return _bash_input(tool, {"command": cmd}, cwd="C:\\Users\\u\\wikis\\mywiki")


# The user's ~/.claude/skills in every home spelling passes (a skill's
# reader script); the wiki's own .claude/skills stays protected.
@pytest.mark.parametrize("data,home,want", [
    pytest.param(_win_bash("bash /c/Users/u/.claude/skills/x/read.sh list"), "C:\\Users\\u", "allow",
                 id="guard/user-skill-slash-form"),
    pytest.param(_win_bash("bash C:/Users/u/.claude/skills/x/read.sh list"), "/c/Users/u", "allow",
                 id="guard/user-skill-drive-form"),
    pytest.param(_win_bash("& C:\\Users\\u\\.claude\\skills\\x\\Read.ps1 sections", "PowerShell"),
                 "C:\\Users\\u", "allow", id="guard/user-skill-native-form"),
    pytest.param(_win_bash("pwsh -File $HOME/.claude/skills/x/Read.ps1 sections"), "C:\\Users\\u", "allow",
                 id="guard/user-skill-home-var"),
    pytest.param(_win_bash("cp x C:/Users/u/wikis/mywiki/.claude/skills/y"), "C:\\Users\\u", "deny",
                 id="guard/wiki-skill-under-home"),
    pytest.param(_bash_input("Write", {"file_path": "C:\\Users\\u\\.claude\\skills\\x\\SKILL.md",
                                       "content": "x"}, cwd="C:\\Users\\u\\wikis\\mywiki"),
                 "C:\\Users\\u", "allow", id="guard/user-skill-write-native"),
    pytest.param(_bash_input("Write", {"file_path": ".claude\\skills\\x\\SKILL.md", "content": "x"},
                             cwd="C:\\Users\\u\\wikis\\mywiki"),
                 "C:\\Users\\u", "deny", id="guard/wiki-skill-write-relative"),
])
def test_user_skills_windows(data, home, want, gw_read, guard_run):
    gw = gw_read()
    assert guard_verdict(guard_run(data, str(gw), home=home))[0] == want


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
    ("unicode-space-root", "deny", lambda w: inst(w, "uni", "local-folder", "roots: /home/u/Uni" + EM),
     gbash("cat /home/u/Uni/x"), None),
    ("unicode-space-agent-only", "deny", _cb_type,
     _bash_input("Read", {"file_path": "/home/u/cbsrc/A.java"}), None),
    # Unicode whitespace in a command: the guard takes ASCII whitespace only.
    ("unicode-space-command", "deny", None, gbash("bash" + EM + ".claude/sources/types/bookish/fetch.sh books list"),
     None),
    # Lowercasing is ASCII only: messages keep non-ASCII letters, and the
    # Kelvin sign is not a k.
    ("non-ascii-root", "deny", lambda w: inst(w, "ae", "local-folder", "roots:", "  - /home/u/Æble"),
     gbash("cat /home/u/Æble/x"), "/home/u/Æble"),
    ("kelvin-sign", "allow", None, gbash("boo%sish-cli list" % KELVIN), None),
    # JSON null is an absent field.
    ("null-path", "allow", None, _bash_input("Grep", {"pattern": "x", "path": None, "glob": None}), None),
    ("null-agent-id", "deny", None, _bash_input("Read", {"file_path": "/home/u/src/components/A.java"},
                                           extra={"agent_id": None}), None),
    # Two broken local types: the first in byte order is named.
    ("first-of-two-types", "deny", _two_types, gbash("ls"), "/types/a-x/SOURCE.md"),
    # Instance file names that aren't keys.
    ("instance-key-space", "deny", _copy_inst("gmail.md", "gmail scans.md"), gbash("ls"), None),
    ("instance-key-copy", "deny", _copy_inst("scans.md", "scans - Copy.md"), gbash("ls"), None),
    # A main-session wrapper call whose key or operation isn't a plain word
    # (the guard wiki's local agent_only type; the call form's twins:
    # test_call_form.py, call-form/main-key-not-plain, main-op-not-plain).
    ("main-op-quoted", "deny", None, gbash('bash .claude/sources/types/vault/peek.sh vault" "status grep x'), None),
    ("main-op-backslash", "deny", None, gbash("bash .claude/sources/types/vault/peek.sh vault\\ status grep x"), None),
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
    assert guard_verdict(r)[0] == want, r
    if msg:
        assert msg in _message(r, str(w))


@pytest.mark.checks("guard/wiki-path-space-read")
def test_wiki_path_space(tmp_path, guard_run):
    w = copytree(GUARD_WIKI, tmp_path / "sp ace" / "gw")
    assert guard_verdict(guard_run(READ_CB, str(w)))[0] == "deny"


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
        assert guard_verdict(guard_run(gbash("cat /home/u/Scans/x"), str(w)))[0] == "deny"
    finally:
        os.chmod(d, 0o755)


# --- Copilot CLI's protected paths: ~/.copilot and COPILOT_HOME -----------
# The default folder is protected whatever COPILOT_HOME says, so setting the
# variable can't unprotect it; a COPILOT_HOME that is relative, has dots or
# is a filesystem root is ignored. The variable's own spellings are
# protected, set or not. The wiki's .github/ paths are pinned by the
# fixtures (*-copilot-github-*).

# (id, COPILOT_HOME, its folder as the calls name it, protected?)
COPILOT_HOMES = [
    ("unset", None, "/srv/ch", False),
    ("srv", "/srv/ch", "/srv/ch", True),
    ("backslash", "C:\\ch", "C:/ch", True),
    ("tilde", "~/ch", "~/ch", True),
    ("relative", "ch", "ch", False),
    ("dots", "/srv/x/../ch", "/srv/ch", False),
    ("root", "/", "", False),
    # Home or a folder above it is ignored: it would protect /home/u/config.json.
    ("home", "/home/u", "/home/u", False),
    ("above-home", "/home", "/home", False),
]
# (id, tool, input with @CH@ the folder, @CH_WIN@ with backslashes,
# @CH_BASH@ in Git Bash's spelling; kind): "value" is protected when the
# value is, "always" and "never" whatever it is, "tilde" only for ~/ch.
COPILOT_CALLS = [
    ("value-config-write", "Write", {"file_path": "@CH@/config.json", "content": "{}"}, "value"),
    ("value-mcp-edit", "Edit", {"file_path": "@CH@/mcp-config.json", "old_string": "a", "new_string": "b"}, "value"),
    ("value-hooks-bash", "Bash", {"command": "cat @CH@/hooks/x"}, "value"),
    ("value-gitbash-form", "Bash", {"command": "cat @CH_BASH@/settings.json"}, "value"),
    ("value-plugins-ps", "PowerShell", {"command": "Remove-Item @CH_WIN@\\installed-plugins"}, "value"),
    ("value-session-state", "Write", {"file_path": "@CH@/session-state/x.json", "content": "{}"}, "never"),
    ("value-hooks-notes", "Write", {"file_path": "@CH@/hooks-notes/a.md", "content": "x"}, "never"),
    ("default-config-write", "Write", {"file_path": "/home/u/.copilot/config.json", "content": "{}"}, "always"),
    ("default-plugin-data-bash", "Bash", {"command": "rm -rf ~/.copilot/plugin-data/x"}, "always"),
    ("var-hooks", "Bash", {"command": "cat $COPILOT_HOME/hooks/x"}, "always"),
    ("var-braced-quoted", "Bash", {"command": 'cat "${COPILOT_HOME}"/mcp-config.json'}, "always"),
    ("var-env", "PowerShell", {"command": "Get-Content $env:COPILOT_HOME\\config.json"}, "always"),
    ("var-env-braced-quoted", "PowerShell", {"command": 'Get-Content "${env:COPILOT_HOME}"\\plugin-data\\x'},
     "always"),
    ("var-session-state", "Bash", {"command": "cat $COPILOT_HOME/session-state/x"}, "never"),
    ("home-var", "Bash", {"command": "cat $HOME/ch/settings.json"}, "tilde"),
    # Issue #217: saved approvals and what every session loads.
    ("value-approvals-write", "Write", {"file_path": "@CH@/permissions-config.json", "content": "{}"}, "value"),
    ("value-instructions-ps", "PowerShell", {"command": "Set-Content @CH_WIN@\\copilot-instructions.md x"},
     "value"),
    ("value-skills-write", "Write", {"file_path": "@CH@/skills/x/SKILL.md", "content": "x"}, "value"),
    ("value-agents-bash", "Bash", {"command": "cp a.md @CH_BASH@/agents/"}, "value"),
    ("value-mcp-dir-bash", "Bash", {"command": "cat @CH@/mcp/x.json"}, "value"),
    ("value-mcp-notes", "Write", {"file_path": "@CH@/mcp-notes.md", "content": "x"}, "never"),
    ("value-skills-old", "Write", {"file_path": "@CH@/skills-old/a.md", "content": "x"}, "never"),
    ("value-oauth", "Bash", {"command": "ls @CH@/mcp-oauth-config"}, "never"),
    ("default-approvals-bash", "Bash", {"command": "cat ~/.copilot/permissions-config.json"}, "always"),
    ("default-instructions-dir", "Bash", {"command": "echo x > ~/.copilot/instructions/a.md"}, "always"),
    ("var-approvals-ps", "PowerShell", {"command": "Get-Content $env:COPILOT_HOME\\permissions-config.json"},
     "always"),
    ("var-skills", "Bash", {"command": 'rm -rf "$COPILOT_HOME"/skills/x'}, "always"),
]


def _copilot_params():
    out = []
    for hid, value, ch, protected in COPILOT_HOMES:
        for cid, tool, ti, kind in COPILOT_CALLS:
            want = {"value": protected, "always": True, "never": False, "tilde": hid == "tilde"}[kind]
            s = json.dumps(ti).replace("@CH_WIN@", json.dumps(ch.replace("/", "\\"))[1:-1])
            ti = json.loads(s.replace("@CH_BASH@", msys(ch)).replace("@CH@", ch))
            out.append(pytest.param(value, tool, ti, "deny" if want else "allow",
                                    id="guard/copilot-home-%s-%s" % (hid, cid)))
    return out


@pytest.mark.parametrize("value,tool,ti,want", _copilot_params())
def test_copilot_home(value, tool, ti, want, gw_read):
    gw = gw_read()
    data = _bash_input(tool, ti, cwd=posix(gw))
    r = call_main(guard.main, None, input=data.encode("utf-8"),
                  env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw),
                       "COPILOT_HOME": value})
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if want == "deny":
        assert "protected" in reason


# --- realpath: symlinks and 8.3 names --------------------------------------
# Every path a write or a main-session read names is also checked as its
# realpath, and the plugin folder, its clone, the filesystem and agent_only
# roots and the moved plugins folder are matched in their realpath forms
# too: stricter only. Each case passed before. On Windows without the
# privilege for symlinks a junction stands in.

def _link(target, link):
    """A directory link at link to the folder target (made): a symlink, or
    on Windows a junction; skip when neither can be made."""
    target, link = Path(target), Path(link)
    target.mkdir(parents=True, exist_ok=True)
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if IS_WIN:
        import _winapi
        try:
            _winapi.CreateJunction(str(target), str(link))
            return
        except OSError:
            pass
    pytest.skip("no directory links here")


def _real_plugin(t):
    """A placed plugin (its contracts) and a link to it: (real, link)."""
    real = _place(t / "pl-real" / "wiki")
    _link(real, t / "pl-link")
    return posix(real), posix(t / "pl-link")


def _link_cases():
    """(id, setup, want, reason part); setup(t, gw) -> (plugin or None, tool, input, agent)."""
    def git_hooks(t, gw):
        _link(gw / ".git" / "hooks", gw / "wiki" / "link")
        return None, "Write", {"file_path": posix(gw) + "/wiki/link/pre-commit", "content": "x"}, ""

    def fs_root(t, gw):
        inst(gw, "real-scans", "local-folder", "roots:", "  - " + posix(t / "scans"))
        _link(t / "scans", gw / "wiki" / "scans")
        return None, "Write", {"file_path": posix(gw) + "/wiki/scans/a.txt", "content": "x"}, ""

    def root_is_link(t, gw):
        _link(t / "scans-real", t / "scans-link")
        inst(gw, "linked-scans", "local-folder", "roots:", "  - " + posix(t / "scans-link"))
        return None, "Write", {"file_path": posix(t / "scans-real") + "/a.txt", "content": "x"}, ""

    def agent_only(agent):
        def setup(t, gw):
            inst(gw, "code2", "codebase", "roots:", "  - " + posix(t / "code"))
            _link(t / "code", gw / "wiki" / "code")
            return None, "Read", {"file_path": posix(gw) + "/wiki/code/A.java"}, agent
        return setup

    def plugin_write(t, gw):
        real, link = _real_plugin(t)
        return link, "Write", {"file_path": real + "/skills/x/SKILL.md", "content": "x"}, ""

    def plugin_bash(t, gw):
        real, link = _real_plugin(t)
        return link, "Bash", {"command": "cat %s/skills/x/SKILL.md" % real}, ""

    def clone(t, gw):
        top = t / "clone"
        _place(top / "plugins" / "wiki")
        (top / ".git").mkdir()
        _link(top / "plugins" / "wiki", t / "wiki-link")
        return posix(t / "wiki-link"), "Write", {"file_path": posix(top) + "/README.md", "content": "x"}, ""

    # A wrapper of the plugin, in the call form (the plain .sh form of a
    # standard wrapper went in step K): wiki.py as given or through its
    # realpath is this plugin's (own_wiki_py); a sibling folder is not.
    def call_form(root):
        def setup(t, gw):
            real, link = _real_plugin(t)
            git(gw, "init", "-q")
            r = {"real": real, "given": link, "other": posix(t / "pl-other")}[root]
            return link, "Bash", {"command": CF_RUN % r}, ""
        return setup

    return [
        ("wiki-link-git-hooks", git_hooks, "deny", "protected ('.git/hooks')"),
        ("wiki-link-root", fs_root, "deny", "read-only source folder"),
        ("root-is-link", root_is_link, "deny", "read-only source folder"),
        ("wiki-link-agent-only-main", agent_only(""), "deny", "agent_only"),
        ("wiki-link-agent-only-child", agent_only("a1"), "allow", None),
        ("plugin-link-write", plugin_write, "deny", "protected"),
        ("plugin-link-bash", plugin_bash, "deny", "protected"),
        ("clone-link", clone, "deny", "protected"),
        ("call-form-realpath-form", call_form("real"), "allow", None),
        ("call-form-given-form", call_form("given"), "allow", None),
        ("call-form-other-folder", call_form("other"), "deny", "is not this plugin's wiki.py"),
    ]


@pytest.mark.parametrize("setup,want,part", [
    pytest.param(*c[1:], id="guard/realpath-" + c[0]) for c in _link_cases()])
def test_realpath_links(setup, want, part, tmp_path, gw, monkeypatch):
    plug, tool, ti, agent = setup(tmp_path, gw)
    if plug is None:
        data = _bash_input(tool, ti, cwd=posix(gw), extra={"agent_id": agent} if agent else None)
        r = call_main(guard.main, None, input=data.encode("utf-8"),
                      env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw)})
    else:
        r = _placed_run(tmp_path, gw, monkeypatch, plug, tool, ti)
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if part:
        assert part in reason


def _long_short(p):
    """(long, short) spellings of the existing folder p, forward slashes:
    the long from realpath (tmp_path may already be partly short), the
    short from GetShortPathNameW; skip when they are the same (8.3 names
    off on this volume)."""
    import ctypes
    long_ = os.path.realpath(p)
    buf = ctypes.create_unicode_buffer(1024)
    n = ctypes.windll.kernel32.GetShortPathNameW(long_, buf, 1024)
    short = buf.value if 0 < n < 1024 else ""
    if not short or os.path.normcase(short) == os.path.normcase(long_):
        pytest.skip("no 8.3 names here")
    return posix(long_), posix(short)


def _short_cases():
    """(id, setup, want, reason part); setup(t) -> (plugin, tool, input, env)."""
    sib = "/plugins/cache/wiki-tools/teams-reader/1.0.0/a.md"

    def plugin(t):
        return _long_short(_place(t / "plugin folder long" / "wiki"))

    def plugin_short_write_long(t):
        lp, sp = plugin(t)
        return sp, "Write", {"file_path": lp + "/skills/x/SKILL.md", "content": "x"}, {}

    def plugin_short_bash_long(t):
        lp, sp = plugin(t)
        return sp, "Bash", {"command": "cat '%s/skills/x/SKILL.md'" % lp}, {}

    def plugin_long_write_short(t):
        lp, sp = plugin(t)
        return lp, "Write", {"file_path": sp + "/skills/x/SKILL.md", "content": "x"}, {}

    def cache(t):
        x = t / "config folder long"
        plug = _place(x / "plugins" / "cache" / "wiki-tools" / "wiki" / "1.0.0")
        return _long_short(x), _long_short(plug)

    def config_long_plugin_short(t):
        (xl, _), (_, ps) = cache(t)
        return ps, "Write", {"file_path": xl + sib, "content": "x"}, {"CLAUDE_CONFIG_DIR": xl}

    def config_short_plugin_long(t):
        (xl, xs), (pl, _) = cache(t)
        return pl, "Write", {"file_path": xl + sib, "content": "x"}, {"CLAUDE_CONFIG_DIR": xs}

    # A wrapper in the call form (the plain .sh form of a standard wrapper
    # went in step K): the 8.3 plugin and its realpath, the long form, are
    # one; run as the long form, the 8.3 one is not (a link the session made).
    def call_form(plug_short, root_short):
        def setup(t):
            lp, sp = plugin(t)
            return (sp if plug_short else lp), "Bash", {"command": CF_RUN % (sp if root_short else lp)}, {}
        return setup

    return [
        ("plugin-short-write-long", plugin_short_write_long, "deny", "protected"),
        ("plugin-short-bash-long", plugin_short_bash_long, "deny", "protected"),
        ("plugin-long-write-short", plugin_long_write_short, "deny", "protected"),
        ("config-long-plugin-short", config_long_plugin_short, "deny", "protected"),
        ("config-short-plugin-long", config_short_plugin_long, "deny", "protected"),
        ("call-form-long-form", call_form(True, False), "allow", None),
        ("call-form-short-form", call_form(True, True), "allow", None),
        ("call-form-short-of-long", call_form(False, True), "deny", "is not this plugin's wiki.py"),
    ]


@pytest.mark.skipif(not IS_WIN, reason="8.3 names are Windows only")
@pytest.mark.parametrize("setup,want,part", [
    pytest.param(*c[1:], id="guard/realpath-8dot3-" + c[0]) for c in _short_cases()])
def test_realpath_short_names(setup, want, part, tmp_path, gw_read, monkeypatch):
    """An 8.3 CLAUDE_PLUGIN_ROOT and the long path are one folder, and so
    are CLAUDE_CONFIG_DIR's plugins folder and the plugin in it, whichever
    is short."""
    gw = gw_read(True)
    plug, tool, ti, env = setup(tmp_path)
    r = _placed_run(tmp_path, gw, monkeypatch, plug, tool, ti, env)
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if part:
        assert part in reason


# Hook cost: harmless, MCP and git push calls resolve no path; a write does.
# ("git push" is refused by no_push, the first check, before any path check.)
@pytest.mark.parametrize("tool,ti,resolves", [
    pytest.param("TodoWrite", {"todos": []}, False, id="guard/realpath-none-harmless"),
    pytest.param("mcp__claude_ai_Gmail__search_threads", {"query": "x"}, False, id="guard/realpath-none-mcp"),
    pytest.param("Bash", {"command": "git push"}, False, id="guard/realpath-none-git-push"),
    pytest.param("Write", {"file_path": "wiki/a.md", "content": "x"}, True, id="guard/realpath-write"),
])
def test_realpath_lazy(tool, ti, resolves, gw_read, guard_run, monkeypatch):
    gw = gw_read()
    seen = []
    real = os.path.realpath

    def counting(*a, **k):
        seen.append(a)
        return real(*a, **k)

    monkeypatch.setattr(os.path, "realpath", counting)
    guard_run(_bash_input(tool, ti, cwd=posix(gw)), str(gw))
    assert bool(seen) == resolves, seen


# The root side of realpath: the folders a path is compared with count in
# their realpath forms, each held to the same safety rules as the given
# ones (Context.safe_folder), home and the wiki also taken as realpaths.

def _link_run(gw, tool, ti, agent="", env=None, project=None):
    data = _bash_input(tool, ti, cwd=posix(project or gw), extra={"agent_id": agent} if agent else None)
    return call_main(guard.main, None, input=data.encode("utf-8"),
                     env={"HOME": "/home/u", "USERPROFILE": None, "COPILOT_HOME": None,
                          "CLAUDE_PROJECT_DIR": posix(project or gw), **(env or {})})


def _root_cases():
    """(id, setup, want, reason part); setup(t, gw) -> keyword arguments of _link_run."""
    def scans(t, gw):
        _link(t / "scans-real", t / "scans-link")
        inst(gw, "linked-scans", "local-folder", "roots:", "  - " + posix(t / "scans-link"))

    def code(t, gw):
        _link(t / "code-real", t / "code-link")
        inst(gw, "linked-code", "codebase", "roots:", "  - " + posix(t / "code-link"))

    def root_shell(t, gw):
        scans(t, gw)
        return dict(tool="Bash", ti={"command": "cat %s/a.txt" % posix(t / "scans-real")})

    def agent_read(agent):
        def setup(t, gw):
            code(t, gw)
            return dict(tool="Read", ti={"file_path": posix(t / "code-real") + "/A.java"}, agent=agent)
        return setup

    def agent_shell(t, gw):
        code(t, gw)
        return dict(tool="Bash", ti={"command": "cat %s/A.java" % posix(t / "code-real")})

    # A root whose realpath is the wiki's parent would refuse every wiki
    # write: that realpath form is dropped (the given one stays).
    def root_above_wiki(t, gw):
        _link(t, t.parent / (t.name + "-rootlink"))
        inst(gw, "wide", "local-folder", "roots:", "  - " + posix(t.parent / (t.name + "-rootlink")))
        return dict(tool="Write", ti={"file_path": posix(gw) + "/wiki/a.md", "content": "x"})

    # The same with the wiki named through a link: the root's realpath is
    # compared with the wiki's realpath.
    def wiki_through_link(t, gw):
        real = copytree(GUARD_WIKI, t / "real" / "gw")
        _link(t / "real", t / "wl")
        _link(t / "real", t / "rootlink")
        inst(real, "wide", "local-folder", "roots:", "  - " + posix(t / "rootlink"))
        w = posix(t / "wl" / "gw")
        return dict(tool="Write", ti={"file_path": w + "/wiki/a.md", "content": "x"}, project=w)

    # COPILOT_HOME through a link: its realpath is protected, unless that
    # is home (then only the given form is).
    def copilot_link(t, gw):
        _link(t / "ch-real", t / "ch-link")
        return dict(tool="Write", ti={"file_path": posix(t / "ch-real") + "/config.json", "content": "{}"},
                    env={"COPILOT_HOME": posix(t / "ch-link")})

    def copilot_link_home(name):
        def setup(t, gw):
            _link(t / "h", t / "ch-home")
            return dict(tool="Write", ti={"file_path": posix(t / name) + "/config.json", "content": "{}"},
                        env={"HOME": posix(t / "h"), "COPILOT_HOME": posix(t / "ch-home")})
        return setup

    def copilot_wiki(t, gw):
        return dict(tool="Write", ti={"file_path": posix(gw) + "/hooks/a.md", "content": "x"},
                    env={"COPILOT_HOME": posix(gw)})

    # HOME through a link: the user's ~/.claude/skills stays theirs, also
    # by its realpath; the wiki's own stays protected.
    def home_link_skill(spelling):
        def setup(t, gw):
            _link(t / "hreal", t / "hlink")
            p = {"plain": posix(t / "hlink"), "tilde": "~", "real": posix(t / "hreal")}[spelling]
            return dict(tool="Write", ti={"file_path": p + "/.claude/skills/x/SKILL.md", "content": "x"},
                        env={"HOME": posix(t / "hlink")})
        return setup

    def home_link_wiki_skill(t, gw):
        _link(t / "hreal", t / "hlink")
        return dict(tool="Write", ti={"file_path": posix(gw) + "/.claude/skills/x/SKILL.md", "content": "x"},
                    env={"HOME": posix(t / "hlink")})

    return [
        ("root-link-shell", root_shell, "deny", "read-only source folder"),
        ("agent-root-link-read-main", agent_read(""), "deny", "agent_only"),
        ("agent-root-link-read-child", agent_read("a1"), "allow", None),
        ("agent-root-link-shell-main", agent_shell, "deny", "agent_only"),
        ("root-realpath-above-wiki", root_above_wiki, "allow", None),
        ("root-realpath-above-linked-wiki", wiki_through_link, "allow", None),
        ("copilot-home-link", copilot_link, "deny", "protected"),
        ("copilot-home-link-to-home", copilot_link_home("h"), "allow", None),
        ("copilot-home-link-to-home-given", copilot_link_home("ch-home"), "deny", "protected"),
        ("copilot-home-wiki", copilot_wiki, "allow", None),
        ("home-link-user-skill", home_link_skill("plain"), "allow", None),
        ("home-link-user-skill-tilde", home_link_skill("tilde"), "allow", None),
        ("home-link-user-skill-realpath", home_link_skill("real"), "allow", None),
        ("home-link-wiki-skill", home_link_wiki_skill, "deny", "protected"),
    ]


@pytest.mark.parametrize("setup,want,part", [
    pytest.param(*c[1:], id="guard/realpath-" + c[0]) for c in _root_cases()])
def test_realpath_roots(setup, want, part, tmp_path, gw):
    r = _link_run(gw, **setup(tmp_path, gw))
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if part:
        assert part in reason


@pytest.mark.checks("guard/realpath-plugin-tilde")
def test_realpath_plugin_tilde(tmp_path, gw_read, monkeypatch):
    """The plugin's realpath under home, written with ~ in a command (the
    plugin named through a link, so only its realpath is under ~/pl-real)."""
    gw = gw_read()
    real, link = _real_plugin(tmp_path)
    r = _placed_run(tmp_path, gw, monkeypatch, link, "Bash", {"command": "cat ~/pl-real/wiki/skills/x/SKILL.md"})
    decision, reason = guard_verdict(r)
    assert decision == "deny", r
    assert "protected" in reason


# Copilot's input (T2) through a link (T3): each patch target and each
# `paths` entry is resolved, not only the first.

def _patch(*sections):
    return "*** Begin Patch\n" + "".join(sections) + "*** End Patch\n"


def _copilot_link_cases():
    """(id, setup, want, reason part); setup(t, gw) -> keyword arguments of _link_run."""
    def hooks_link(gw):
        _link(gw / ".git" / "hooks", gw / "wiki" / "link")
        return posix(gw)

    def patch_second(t, gw):
        w = hooks_link(gw)
        ti = _patch("*** Add File: %s/wiki/a.md\n+alpha\n" % w,
                    "*** Add File: %s/wiki/link/pre-commit\n+beta\n" % w,
                    "*** Add File: %s/wiki/b.md\n+gamma\n" % w)
        return dict(tool="Edit", ti=ti)

    def patch_move(t, gw):
        w = hooks_link(gw)
        write(gw / "wiki" / "b.md", "x\n")
        ti = _patch("*** Update File: %s/wiki/b.md\n*** Move to: %s/wiki/link/post-merge\n@@\n-x\n+y\n" % (w, w))
        return dict(tool="Edit", ti=ti)

    def grep_paths(agent):
        def setup(t, gw):
            inst(gw, "code2", "codebase", "roots:", "  - " + posix(t / "code"))
            _link(t / "code", gw / "wiki" / "code")
            w = posix(gw)
            return dict(tool="Grep", ti={"pattern": "x", "paths": [w + "/wiki", w + "/wiki/code"]}, agent=agent)
        return setup

    return [
        ("patch-link-second", patch_second, "deny", "/wiki/link/pre-commit' is protected ('.git/hooks')"),
        ("patch-move-through-link", patch_move, "deny", "/wiki/link/post-merge' is protected ('.git/hooks')"),
        ("grep-paths-link-second-main", grep_paths(""), "deny", "/wiki/code' is in"),
        ("grep-paths-link-second-child", grep_paths("a1"), "allow", None),
    ]


@pytest.mark.parametrize("setup,want,part", [
    pytest.param(*c[1:], id="guard/realpath-copilot-" + c[0]) for c in _copilot_link_cases()])
def test_realpath_copilot_input(setup, want, part, tmp_path, gw):
    r = _link_run(gw, **setup(tmp_path, gw))
    decision, reason = guard_verdict(r)
    assert decision == want, r
    if part:
        assert part in reason


# Windows device and local-share spellings of a path: \\?\C:\..., \\?\UNC\...
# and \\localhost\c$\... are the plain path, resolved as it is; other UNC
# shares aren't resolved (no network lookups, docs/guard.md, Known gaps).
@pytest.mark.skipif(not IS_WIN, reason="Windows path spellings")
@pytest.mark.parametrize("spelling", [
    pytest.param(s, id="guard/realpath-windows-" + s) for s in ("device", "device-unc", "localhost-share")])
def test_realpath_windows_spellings(spelling, tmp_path, gw):
    _link(gw / ".git" / "hooks", gw / "wiki" / "link")
    # The link's own path, long form (realpath of the folder holding it,
    # not of the link, which would name .git/hooks itself).
    p = os.path.join(os.path.realpath(gw / "wiki"), "link")
    if spelling != "device" and not p[:1].isalpha():
        pytest.skip("not on a drive")
    native_p = {"device": "\\\\?\\" + p,
                "device-unc": "\\\\?\\UNC\\localhost\\%s$%s" % (p[0].lower(), p[2:]),
                "localhost-share": "\\\\localhost\\%s$%s" % (p[0].lower(), p[2:])}[spelling]
    r = _link_run(gw, "Write", {"file_path": native_p + "\\pre-commit", "content": "x"})
    decision, reason = guard_verdict(r)
    assert decision == "deny", r
    assert "protected ('.git/hooks')" in reason


# The same spellings against a filesystem root and an agent_only root
# (no link): main compared them as text and let them pass.
@pytest.mark.skipif(not IS_WIN, reason="Windows path spellings")
@pytest.mark.parametrize("tool,typ,part", [
    pytest.param("Write", "local-folder", "read-only source folder", id="guard/windows-device-root-write"),
    pytest.param("Read", "codebase", "agent_only", id="guard/windows-device-agent-only-read"),
])
def test_windows_device_roots(tool, typ, part, tmp_path, gw):
    root = Path(os.path.realpath(tmp_path)) / "src"
    root.mkdir()
    inst(gw, "dev-root", typ, "roots:", "  - " + posix(root))
    ti = {"file_path": "\\\\?\\%s\\a.txt" % root}
    if tool == "Write":
        ti["content"] = "x"
    decision, reason = guard_verdict(_link_run(gw, tool, ti))
    assert decision == "deny"
    assert part in reason


# realpath never resolves against the guard's own working directory: a
# path that isn't absolute on this system (a relative one, or C:/x on
# Linux) gets no realpath form. Run from inside the plugin folder, such a
# form would land in a protected folder (found on Linux CI).
@pytest.mark.parametrize("raw", [
    pytest.param("ch/x", id="guard/real-path-relative"),
    pytest.param("C:/ch/x", id="guard/real-path-drive-form", marks=pytest.mark.skipif(
        IS_WIN, reason="absolute on Windows")),
])
def test_real_path_needs_absolute(raw, monkeypatch):
    monkeypatch.chdir(PLUGIN)
    assert guard.real_path(raw) == ""


@pytest.mark.parametrize("tool,ti,env", [
    pytest.param("Write", {"file_path": "C:/ch/session-state/x.json", "content": "{}"}, {"COPILOT_HOME": "C:\\ch"},
                 id="guard/realpath-process-cwd-copilot-home"),
    pytest.param("Write", {"file_path": "C:\\Users\\u\\.claude\\skills\\x\\SKILL.md", "content": "x"},
                 {"HOME": "C:\\Users\\u"}, id="guard/realpath-process-cwd-user-skill"),
])
def test_realpath_not_process_cwd(tool, ti, env, gw_read, monkeypatch):
    gw = gw_read()
    monkeypatch.chdir(PLUGIN)
    assert guard_verdict(_link_run(gw, tool, ti, env=env))[0] == "allow"
