"""The guard's source denies (guard.source_denies, Sources) in a wiki
built for them, and the rules about git's configuration (git_config).

The deny wiki is a copy of tests/guard-wiki plus the instances and the
local type in tests/fixtures/guard-denies/: notes, an access: tools
instance with a made-up CLI reader whose reader_deny has Bash(...),
PowerShell(...) and MCP items; onenote, a reader run through bash whose
reader_deny items have a * inside (issue 187); tasks, of the local type tasker, whose
contract's forbidden_tools has a PowerShell(...), a Bash(...) and an MCP
item. guard-wiki itself (its codebase, proton-files and MCP instances) is
the JSON fixtures' (tests/fixtures/guard/*-deny-*): the cases here need
another wiki. Every case runs in-process (docs/adr.md, 6).
"""

import json
import shutil
from pathlib import Path

import pytest
from wikiplugin.guard import guard, hookjson

from conftest import TESTS, call_main, copytree, git, guard_verdict, posix, write

GUARD_WIKI = TESTS / "guard-wiki"
DENIES = TESTS / "fixtures" / "guard-denies"
INST = Path(".claude/sources/instances")


def _deny_wiki(d):
    w = copytree(GUARD_WIKI, d / "dw")
    for f in sorted((DENIES / "instances").glob("*.md")):
        shutil.copy(f, w / INST / f.name)
    copytree(DENIES / "types" / "tasker", w / ".claude/sources/types/tasker")
    return w


@pytest.fixture
def dw(tmp_path):
    """The deny wiki, for a test that changes it."""
    return _deny_wiki(tmp_path)


@pytest.fixture(scope="module")
def dw_read(tmp_path_factory):
    """The deny wiki for the cases that only read it (the guard never
    writes): one copy per module. A copy per case cost a copy and the
    guard's first reads of new files (slow on Windows), for nothing a case
    changes."""
    return _deny_wiki(tmp_path_factory.mktemp("dw-read"))


@pytest.fixture(scope="module")
def dw_git(tmp_path_factory):
    """dw_read as a git repository, for calls in the call form, which run
    only in the wiki's git work tree."""
    w = _deny_wiki(tmp_path_factory.mktemp("dw-git"))
    git(w, "init", "-q")
    return w


def claude(tool, ti, cwd="/home/u/wikis/mywiki", agent=""):
    d = {"session_id": "t", "cwd": cwd, "hook_event_name": "PreToolUse", "tool_name": tool,
         "tool_input": ti, "tool_use_id": "x"}
    if agent:
        d["agent_id"] = agent
    return json.dumps(d, ensure_ascii=False)


def copilot(tool, ti, cwd="/home/u/wikis/mywiki", agent=""):
    d = {"hook_event_name": "PreToolUse", "session_id": "00000000-0000-4000-8000-000000000001",
         "timestamp": "2026-01-01T00:00:00.000Z", "cwd": cwd,
         "tool_use_id": "toolu_0000000000000000000001", "tool_name": tool, "tool_input": ti}
    if agent:
        d["agent_id"] = agent
    return json.dumps(d, ensure_ascii=False)


# The three shapes a shell call comes in: Claude's Bash, Claude's
# PowerShell, Copilot's Bash tool (its shell on every platform) carrying
# PowerShell text. agent: a subagent's call ("" the main session).
SHAPES = {
    "claude-bash": lambda c, agent="": claude("Bash", {"command": c, "description": "x"}, agent=agent),
    "claude-powershell": lambda c, agent="": claude("PowerShell", {"command": c, "description": "x"},
                                                    agent=agent),
    "copilot-bash": lambda c, agent="": copilot("Bash", {"command": c, "description": "<description>"},
                                                agent=agent),
}


def bash(c, **kw):
    return claude("Bash", {"command": c, "description": "x"}, **kw)


def mcp(tool, **ti):
    return claude(tool, ti)


def decide(data, wiki):
    """(the deciding check's name or "", its reason) for hook input data,
    in-process, with HOME=/home/u as the fixtures."""
    got = []

    def run():
        call = hookjson.parse(data.encode("utf-8"))
        assert call is not None
        check, reason = guard.decide(call)
        got.append((check.__name__ if check else "", reason))
    call_main(run, None, env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": wiki})
    return got[0]


def verdict(guard_run, data, wiki):
    return guard_verdict(guard_run(data, str(wiki)))[0]


def check_case(guard_run, data, wiki, want):
    """The guard's whole decision (main), and for a refusal the check that
    gives it: want is "allow" (no output), or the deciding check's name."""
    got = verdict(guard_run, data, wiki)
    check, reason = decide(data, str(wiki))
    if want == "allow":
        assert (got, check) == ("allow", ""), reason
    else:
        assert (got, check) == ("deny", want), reason


# --- shell items, per shape ----------------------------------------------

# Each shape: a Bash(...) deny and a PowerShell(...) deny each refuse the
# reader's write command, and a read from the same reader passes. Native
# commands are written alike in bash and PowerShell.
@pytest.mark.parametrize("shape", list(SHAPES))
@pytest.mark.parametrize("cmd,want", [
    pytest.param("notes-cli delete page-1", "source_denies", id="bash-deny-write"),
    pytest.param("Remove-NotesPage -Id page-1", "source_denies", id="powershell-deny-write"),
    pytest.param("notes-cli read page-1", "allow", id="bash-reader-read"),
    pytest.param("Get-NotesPage -Section Plans", "allow", id="powershell-reader-read"),
])
def test_shell_shapes(shape, cmd, want, dw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), dw_read, want)


# Matched by prefix, never by first word, at a boundary on each side.
@pytest.mark.parametrize("cmd,want", [
    pytest.param("x=1; notes-cli   delete page-1", "source_denies", id="after-chain-and-spaces"),
    pytest.param("notes-cli\tdelete page-1", "source_denies", id="tab"),
    pytest.param("true\nnotes-cli delete page-1", "source_denies", id="newline"),
    pytest.param("/opt/notes/bin/notes-cli delete page-1", "source_denies", id="path"),
    pytest.param('bash -c "notes-cli delete page-1"', "source_denies", id="quoted"),
    pytest.param("NOTES-CLI DELETE page-1", "source_denies", id="case"),
    pytest.param("& 'notes-cli' delete x; Remove-NotesPage", "source_denies", id="prefix-at-end"),
    pytest.param("notes-cli move page-1 Archive", "source_denies", id="colon-star-rule"),
    pytest.param("echo notes-cli delete is refused", "source_denies", id="text-false-positive"),
    pytest.param("notes-cli deleted-pages", "allow", id="right-boundary"),
    pytest.param("my-notes-cli delete page-1", "allow", id="left-boundary"),
    pytest.param("notes-cli mover", "allow", id="colon-star-boundary"),
    pytest.param("notes-cli sections Plans", "allow", id="other-read"),
])
def test_shell_prefix(cmd, want, dw_read, guard_run):
    check_case(guard_run, bash(cmd), dw_read, want)


@pytest.mark.parametrize("data,want", [
    # A local type's forbidden_tools: PowerShell(...) and Bash(...) items,
    # in every shell.
    pytest.param(SHAPES["claude-powershell"]("Set-TaskState -Id 7 -State Done"), "source_denies",
                 id="forbidden-powershell-item"),
    pytest.param(SHAPES["copilot-bash"]("Set-TaskState -Id 7 -State Done"), "source_denies",
                 id="forbidden-powershell-item-copilot"),
    pytest.param(bash("tasker close 7"), "source_denies", id="forbidden-bash-item"),
    pytest.param(bash("tasker list"), "allow", id="forbidden-other-command"),
    # The arguments of a plain call of an allowed script are data: exempt
    # from the text match; not when chained, continued, nor when
    # PowerShell would run or expand something in them (Copilot's shell
    # tool).
    pytest.param(bash("bash .claude/sources/types/tasker/fetch.sh tasks list"), "allow", id="script-call"),
    pytest.param(bash('bash .claude/sources/types/tasker/fetch.sh tasks "tasker close 7"'), "allow",
                 id="script-call-args-exempt"),
    pytest.param(bash("bash .claude/sources/types/tasker/fetch.sh tasks x; tasker close 7"), "source_denies",
                 id="script-call-chained"),
    pytest.param(SHAPES["copilot-bash"]("bash .claude/sources/types/tasker/fetch.sh tasks (tasker close 7)"),
                 "source_denies", id="script-call-powershell-subexpression"),
    pytest.param(SHAPES["copilot-bash"]('bash .claude/sources/types/tasker/fetch.sh tasks "(tasker close 7)"'),
                 "allow", id="script-call-powershell-quoted"),
    pytest.param(bash("bash .claude/sources/types/tasker/fetch.sh tasks x \\\ntasker close 7"), "source_denies",
                 id="script-call-continued"),
    # Non-Markdown content: forbidden_tools prefixes at a boundary (not
    # reader_deny's); Markdown passes.
    pytest.param(claude("Write", {"file_path": "/home/u/wikis/mywiki/close.txt", "content": "tasker close 7\n"}),
                 "guard_words_write", id="forbidden-in-txt"),
    pytest.param(claude("Write", {"file_path": "/home/u/wikis/mywiki/close.ps1",
                                  "content": "Set-TaskState -Id 7\n"}), "guard_words_write", id="forbidden-in-ps1"),
    pytest.param(claude("Write", {"file_path": "/home/u/wikis/mywiki/close.md", "content": "tasker close 7\n"}),
                 "allow", id="forbidden-in-md"),
    pytest.param(claude("Write", {"file_path": "/home/u/wikis/mywiki/n.txt", "content": "The tasker closed it.\n"}),
                 "allow", id="forbidden-boundary-in-txt"),
    pytest.param(claude("Write", {"file_path": "/home/u/wikis/mywiki/n.txt", "content": "notes-cli delete x\n"}),
                 "allow", id="reader-deny-not-in-content"),
])
def test_forbidden_tools(data, want, dw_read, guard_run):
    check_case(guard_run, data, dw_read, want)


# --- MCP items, every name -------------------------------------------------

@pytest.mark.parametrize("tool,want", [
    # reader_deny: Claude's local name, Copilot's <server>-<tool>.
    pytest.param("mcp__notes_server__delete_page", "source_denies", id="reader-deny-local"),
    pytest.param("notes_server-delete_page", "source_denies", id="reader-deny-copilot"),
    # A rule naming a server alone: its every tool, in both names.
    pytest.param("mcp__notes_admin__purge", "source_denies", id="server-rule-local"),
    pytest.param("notes_admin-purge", "source_denies", id="server-rule-copilot"),
    # The cloud name of a paired connector (sources/connectors.md):
    # guard-wiki's teams instance denies a Microsoft 365 tool.
    pytest.param("mcp__Microsoft_365__teams_send_chat_message", "source_denies", id="reader-deny-cloud"),
    pytest.param("mcp__claude_ai_Microsoft_365__teams_send_chat_message", "source_denies",
                 id="reader-deny-local-paired"),
    pytest.param("claude_ai_Microsoft_365-teams_send_chat_message", "source_denies", id="reader-deny-copilot-paired"),
    # Every cloud name of a connector with several (Microsoft 365's and
    # Atlassian's hyphen spellings), each exact.
    pytest.param("mcp__Microsoft-365__teams_send_chat_message", "source_denies", id="reader-deny-cloud-hyphen"),
    pytest.param("mcp__Atlassian_MCP__executeWrite", "source_denies", id="reader-deny-cloud-atlassian"),
    pytest.param("mcp__Atlassian-MCP__executeWrite", "source_denies", id="reader-deny-cloud-atlassian-hyphen"),
    pytest.param("mcp__Atlassian-MCP__executeDestructive", "source_denies", id="reader-deny-cloud-atlassian-hyphen-2"),
    # A contract's forbidden_tools MCP item.
    pytest.param("mcp__tasker__close_task", "source_denies", id="forbidden-local"),
    pytest.param("tasker-close_task", "source_denies", id="forbidden-copilot"),
    # The reader's bound tool passes; a literal item opens no Copilot
    # name (only an mcp: item does, J2), so it stays unknown, refused by
    # known_tool.
    pytest.param("mcp__notes_server__scope", "allow", id="bound-tool"),
    pytest.param("notes_server-scope", "known_tool", id="bound-tool-copilot-unknown"),
    pytest.param("mcp__notes_server__delete_pages", "allow", id="exact-tool-name"),
    pytest.param("mcp__notes_administer__x", "allow", id="server-rule-exact-server"),
])
def test_mcp_names(tool, want, dw_read, guard_run):
    check_case(guard_run, mcp(tool, id="x"), dw_read, want)


# --- mcp:<server>/<tool> deny items, every name ------------------------------

def _deny_item(dw, item):
    write(dw / INST / "d.md", "---\nkey: d\ntype: onenote\nreader_deny:\n  - %s\n---\n" % item)


@pytest.mark.parametrize("item,tools", [
    pytest.param("mcp:notes_srv/purge", ["mcp__notes_srv__purge", "notes_srv-purge"], id="mcp-item"),
    # A paired server: its cloud name too (sources/connectors.md).
    pytest.param("mcp:claude_ai_Microsoft_365/teams_delete",
                 ["mcp__claude_ai_Microsoft_365__teams_delete", "mcp__Microsoft_365__teams_delete",
                  "claude_ai_Microsoft_365-teams_delete"], id="mcp-item-paired"),
    # @copilot gives no Claude rule, but the guard refuses it under every name.
    pytest.param("mcp:only_cp/create @copilot", ["mcp__only_cp__create", "only_cp-create"], id="mcp-item-copilot"),
    # A server ending in '_' is no mcp: item: the wiki is broken (below);
    # the name the text gives is denied all the same, as the item still
    # reads as an mcp:<server>/<tool> name (mcp:srv/* doesn't, and denies
    # nothing: test_new_deny_form_broken).
    pytest.param("mcp:trail_/t", ["mcp__trail___t"], id="mcp-item-trailing-underscore"),
])
def test_mcp_item_names(item, tools, dw, guard_run):
    """A reader_deny mcp: item is refused under each of its names; the
    wiki stays usable for a valid item."""
    _deny_item(dw, item)
    for t in tools:
        check_case(guard_run, mcp(t, id="x"), dw, "source_denies")
    broken = decide(bash("ls"), str(dw))[0] == "broken_sources"
    assert broken == item.startswith("mcp:trail_")


@pytest.mark.parametrize("item", [
    pytest.param("future:x", id="newer-form"),
    pytest.param("'future:x'", id="newer-form-quoted"),
    pytest.param("mcp:a__b/t", id="mcp-double-underscore"),
    pytest.param("mcp:notes_srv/purge @future", id="newer-marker"),
    pytest.param("mcp:srv/*", id="mcp-unreadable"),
])
def test_new_deny_form_broken(item, dw, guard_run):
    """A reader_deny item of a form this copy can't read makes the wiki
    broken (fail closed), with a message naming it."""
    _deny_item(dw, item)
    data = bash("ls")
    assert decide(data, str(dw))[0] == "broken_sources"
    assert "is a form this copy of the wiki plugin can't read" in decide(data, str(dw))[1]
    assert verdict(guard_run, data, dw) == "deny"


def test_forbidden_tools_mcp_item(dw, guard_run):
    """An mcp: item in a contract's forbidden_tools is refused under its
    local and Copilot names."""
    c = dw / ".claude/sources/types/tasker/SOURCE.md"
    text = c.read_text(encoding="utf-8")
    assert "  - mcp__tasker__close_task\n" in text
    write(c, text.replace("  - mcp__tasker__close_task\n", "  - mcp__tasker__close_task\n  - mcp:tasker_srv/archive\n"))
    check_case(guard_run, mcp("mcp__tasker_srv__archive", id="x"), dw, "source_denies")
    check_case(guard_run, mcp("tasker_srv-archive", id="x"), dw, "source_denies")
    check_case(guard_run, bash("ls"), dw, "allow")


# --- fail closed -----------------------------------------------------------

@pytest.mark.parametrize("name,text", [
    pytest.param("x.md", "---\nkey: x\ntype: nosuch\nreader_deny:\n  - mcp__wipe_server__wipe\n---\n",
                 id="unknown-type"),
    pytest.param("X_Y.md", "---\nkey: X_Y\ntype: onenote\nreader_deny:\n  - mcp__wipe_server__wipe\n---\n",
                 id="not-kebab-case"),
    pytest.param("x.md", "---\nkey: x\ntype: onenote\nreader:\n  - read mcp__wipe_server__read\n"
                 "reader_deny:\n  - mcp__wipe_server__wipe\n---\n", id="reader-item-broken"),
])
def test_broken_instance_denies(name, text, dw, guard_run):
    """A broken instance's reader_deny MCP tools are denied before
    anything can skip the file; the wiki is broken too."""
    write(dw / INST / name, text)
    check_case(guard_run, mcp("mcp__wipe_server__wipe"), dw, "source_denies")
    check_case(guard_run, mcp("wipe_server-wipe"), dw, "source_denies")
    assert decide(bash("ls"), str(dw))[0] == "broken_sources"


def test_quoted_item_denied(dw, guard_run):
    """A quoted reader_deny item (which the settings skip and validation
    reports) is denied: fail closed."""
    write(dw / INST / "q.md", '---\nkey: q\ntype: onenote\nreader_deny:\n  - "Bash(notes-cli purge *)"\n'
                              "  - 'mcp__q_server__wipe'\n---\n")
    check_case(guard_run, bash("notes-cli purge all"), dw, "source_denies")
    check_case(guard_run, mcp("mcp__q_server__wipe"), dw, "source_denies")


def test_empty_prefix_refuses_every_shell_call(dw, guard_run):
    """Bash(*) refuses every shell call, whatever its tool; other calls
    and non-Markdown content are not affected."""
    write(dw / INST / "all.md", "---\nkey: all\ntype: onenote\nreader_deny:\n  - Bash(*)\n---\n")
    for shape in SHAPES.values():
        check_case(guard_run, shape("ls"), dw, "source_denies")
    check_case(guard_run, bash("git status"), dw, "source_denies")
    check_case(guard_run, mcp("mcp__notes_server__scope"), dw, "allow")
    check_case(guard_run, claude("Write", {"file_path": "/home/u/wikis/mywiki/n.txt", "content": "ls\n"}), dw, "allow")


# --- whole patterns: a * inside a shell item (issue 187) ---------------------

@pytest.mark.parametrize("rule,want", [
    # No * but at the end: today's prefix.
    pytest.param("Bash(notes-cli delete *)", ("notes-cli delete",), id="trailing-star"),
    pytest.param("Bash(notes-cli move:*)", ("notes-cli move",), id="colon-star"),
    pytest.param("Bash(Gh  Auth)", ("gh auth",), id="no-star"),
    pytest.param("Bash(*)", ("",), id="star"),
    pytest.param("Bash(bash * *)", ("bash",), id="only-blank-between"),
    # Inner stars: every literal part, spaces kept but before a final *.
    pytest.param("Bash(bash */plugins/onenote/scripts/onenote.sh signin*)",
                 ("bash ", "/plugins/onenote/scripts/onenote.sh signin", ""), id="onenote"),
    pytest.param("Bash(notes-cli wipe*)", ("notes-cli wipe", ""), id="glued-star"),
    pytest.param("Bash(*api.example.com*)", ("", "api.example.com", ""), id="glued-star-both-ends"),
    pytest.param("Bash(notes-cli wipe\t*)", ("notes-cli wipe",), id="star-after-tab"),
    pytest.param("Bash(bash */x.sh signin:*)", ("bash ", "/x.sh signin"), id="inner-and-colon-star"),
    pytest.param("PowerShell(*Remove-Notes  -Force)", ("", "remove-notes -force"), id="leading-star"),
    pytest.param("Bash(* --help *)", ("", " --help"), id="both-ends"),
    pytest.param("Bash(git ** push)", ("git ", " push"), id="double-star"),
])
def test_deny_pattern(rule, want):
    assert guard.deny_pattern(rule) == want


@pytest.mark.parametrize("cmd,hit", [
    pytest.param("bash /home/u/x/plugins/onenote/scripts/onenote.sh signin", True, id="match"),
    pytest.param("bash C:\\src\\x\\plugins\\onenote\\scripts\\onenote.sh signin --browser", True, id="backslashes"),
    pytest.param("BASH /home/u/x/plugins/onenote/scripts/onenote.sh --verbose signin", True, id="option-gap"),
    pytest.param("bash x\n/home/u/x/plugins/onenote/scripts/onenote.sh signin", True, id="star-newline"),
    pytest.param("bash -c 'cd /a b && /home/u/x/plugins/onenote/scripts/onenote.sh signin'", True,
                 id="star-any-text"),
    pytest.param("bash /home/u/x/plugins/onenote/scripts/onenote.sh page --id 1", False, id="read"),
    pytest.param("bash --version", False, id="bash-alone"),
    pytest.param("bash /home/u/x/plugins/onenote/scripts/onenote.sh signins", True, id="glued-no-right-boundary"),
    pytest.param("/opt/remove-notes -forced", True, id="glued-no-right-boundary-leading-star"),
    pytest.param("mybash /home/u/x/plugins/onenote/scripts/onenote.sh signin", False, id="left-boundary"),
    pytest.param("/home/u/x/plugins/onenote/scripts/onenote.sh signin; bash", False, id="order"),
    pytest.param("/opt/remove-notes -force", True, id="after-leading-star"),
    pytest.param("myremove-notes -force", False, id="word-boundary-after-star"),
])
def test_whole_pattern_hit(cmd, hit):
    """Every literal part, in order, any text for a * (slashes, spaces,
    line breaks); a part after a * that starts with a word character at a
    boundary; never the bash before the first *."""
    pats = {guard.deny_pattern("Bash(bash */plugins/onenote/scripts/onenote.sh signin*)"): "a",
            guard.deny_pattern("PowerShell(*Remove-Notes -Force*)"): "b"}
    assert (guard.Sources.shell_hit(cmd, pats) is not None) == hit


ONENOTE = "C:/src/x/plugins/onenote/scripts/onenote.sh"
# The local test type's wrapper, a plain script call.
FETCH = ".claude/sources/types/tasker/fetch.sh tasks"


# The onenote instance binds a reader run through bash, signin and signout
# in reader_deny (issue 187): those are refused in every shape; the
# reader's reads and bash alone pass.
@pytest.mark.parametrize("shape", list(SHAPES))
@pytest.mark.parametrize("cmd,want", [
    pytest.param("bash %s signin --browser" % ONENOTE, "source_denies", id="signin"),
    pytest.param("& bash '%s' signout | Out-Null" % ONENOTE, "source_denies", id="signout-powershell-text"),
    pytest.param('bash %s page --id 0-abc --out-dir "~/.cache/wiki-sources/mywiki/onenote/Plans/"' % ONENOTE,
                 "allow", id="page"),
    pytest.param("& bash '%s' pages 'Team notebook > Plans' | Out-Null" % ONENOTE, "allow",
                 id="pages-powershell-text"),
    pytest.param("bash --version", "allow", id="bash-alone"),
    pytest.param("bash /home/u/src/x/plugins/onenote/scripts/onenote.sh status; bash --version", "allow",
                 id="chained-reads"),
])
def test_onenote_reader_deny(shape, cmd, want, dw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), dw_read, want)


# The false positive research runs hit (copilot-readers step K1): a
# subagent's grep of the codebase instance (code) with an alternative in a
# quoted regex, beside onenote, whose reader_deny holds a
# Bash(bash */....sh signin*) item. It is refused by the call form's text
# rule (the '|' and the form to use), not by onenote's deny; the same
# alternatives as -e options pass. In the main session agent_only would
# refuse igrep.
_IGREP = "python3 -I -S -X utf8 '%s/scripts/wiki.py' run codebase git.py code igrep ref "


@pytest.mark.parametrize("shape", ["claude-bash", "copilot-bash"])
def test_igrep_pipe_beside_signin_deny(shape, dw_read, guard_run):
    make = claude if shape == "claude-bash" else copilot
    data = make("Bash", {"command": _IGREP % guard.C.PLUGIN + "'foo|bar'", "description": "x"},
                cwd=posix(dw_read), agent="a1")
    check_case(guard_run, data, dw_read, "wiki_form")
    check, reason = decide(data, str(dw_read))
    assert "holds '|'" in reason, reason
    assert ("one -e per alternative for a | or a group, the source's case-insensitive flag for (?i) "
            "or its path filter for a regex on the path (no leading /) if it has them, else (an end "
            "anchor $, anything else) a pattern file, as codebase's SOURCE.md says") in reason, reason
    assert "signin" not in reason, reason


@pytest.mark.parametrize("shape", ["claude-bash", "copilot-bash"])
def test_igrep_dash_e_pass_beside_signin_deny(shape, dw_git, guard_run):
    make = claude if shape == "claude-bash" else copilot
    data = make("Bash", {"command": _IGREP % guard.C.PLUGIN + "-e 'foo' -e 'bar'", "description": "x"},
                cwd=posix(dw_git), agent="a1")
    check_case(guard_run, data, dw_git, "allow")


# A core helper in its old form (a .sh script, gone) is refused with the
# call form to use (old_script), from any shell tool.
@pytest.mark.parametrize("shape", list(SHAPES))
def test_onenote_helper_old_form(shape, dw_read, guard_run):
    cmd = ('bash %s/scripts/decode-download.sh onenote "/home/u/.claude/projects/x/tool-results/a.json" '
           '"Plans/Kickoff/plan.pdf"' % guard.C.PLUGIN)
    check_case(guard_run, SHAPES[shape](cmd), dw_read, "lookalike_script")


def test_onenote_message(dw_read):
    check, reason = decide(bash("bash %s signin" % ONENOTE), str(dw_read))
    assert reason == (
        "command matches 'bash */plugins/onenote/scripts/onenote.sh signin*', denied by "
        "'Bash(bash */plugins/onenote/scripts/onenote.sh signin*)' in the reader_deny of instance onenote. "
        "The guard matches the command's text whatever the shell, so a commit message naming it is refused "
        "too: leave it out (to search for it, write the pattern without it, e.g. "
        "'bash.*/plugins/onenote/scripts/onenote.sh.signin'). Sources are read only as their SOURCE.md says "
        "(a wrapper script, MCP tools or a reader); other commands the user runs in a terminal.")


def test_whole_pattern_forbidden_tools(dw, guard_run):
    """A forbidden_tools item with an inner * is matched whole, in shell
    calls and in non-Markdown content; its first word alone is not."""
    src = dw / ".claude/sources/types/tasker/SOURCE.md"
    write(src, src.read_text(encoding="utf-8").replace(
        "  - Bash(tasker close *)\n", "  - Bash(tasker close *)\n  - Bash(tasker * purge*)\n"))
    check_case(guard_run, bash("tasker --board Main purge"), dw, "source_denies")
    check_case(guard_run, bash("tasker list; tasker sync"), dw, "allow")
    check_case(guard_run, bash("purge; tasker list"), dw, "allow")
    txt = "/home/u/wikis/mywiki/n.txt"
    check_case(guard_run, claude("Write", {"file_path": txt, "content": "tasker -b Main purge\n"}), dw,
               "guard_words_write")
    check_case(guard_run, claude("Write", {"file_path": txt, "content": "tasker list\n"}), dw, "allow")
    check, reason = decide(bash("tasker x purge"), str(dw))
    assert reason.startswith("command matches 'tasker * purge*', denied by 'Bash(tasker * purge*)' in the "
                             "forbidden_tools of type tasker."), reason
    assert "e.g. 'tasker.*.purge'" in reason, reason


def test_message(dw):
    check, reason = decide(bash("notes-cli delete page-1"), str(dw))
    assert reason == (
        "command matches 'notes-cli delete', denied by 'Bash(notes-cli delete *)' in the reader_deny of "
        "instance notes. The guard matches the command's text whatever the shell, so a commit message "
        "naming it is refused too: leave it out (to search for it, write the pattern without it, e.g. "
        "'notes-cli.delete'). Sources are read only as their SOURCE.md says (a wrapper script, MCP tools "
        "or a reader); other commands the user runs in a terminal.")
    check, reason = decide(mcp("notes_admin-purge"), str(dw))
    assert reason == (
        "notes_admin-purge is denied by 'mcp__notes_admin' in the reader_deny of instance notes, under "
        "each of its names. Sources are read only as their SOURCE.md says; a source's write tools are "
        "never called.")


def _sources():
    s = object.__new__(guard.Sources)
    s.broken = ""
    s.deny_tools, s.deny_servers = {}, {}
    s.unread = set()
    s.servers = set()
    return s


@pytest.mark.parametrize("text,pairs,broken", [
    pytest.param(None, {}, True, id="missing"),
    pytest.param("# no frontmatter\n", {}, True, id="no-frontmatter"),
    pytest.param("---\nservers:\n---\n", {}, True, id="empty"),
    pytest.param("---\nservers:\n  - local=a_b cloud=B\n  - a=b\n---\n", {}, True, id="bad-item"),
    pytest.param("---\nservers:\n  - local=a_b cloud=B\n---\n", {"a_b": ("B",)}, False, id="ok"),
    pytest.param("---\nservers:\n  - local=a_b cloud=B_C,B-C\n---\n", {"a_b": ("B_C", "B-C")}, False, id="list"),
    pytest.param("---\nservers:\n  - local=a_b cloud=B,\n---\n", {}, True, id="bad-list"),
])
def test_connector_pairs(text, pairs, broken, tmp_path):
    """The guard reads sources/connectors.md as connectors.py does; a table it
    can't read makes the wiki broken, and the local and Copilot names of
    a denied tool still hold. A denied tool is refused under every cloud
    name of its connector (a tool rule and a server rule); the Copilot
    name comes from the local server only."""
    if text is not None:
        write(tmp_path / "sources" / "connectors.md", text)
    s = _sources()
    plugin = str(tmp_path).replace("\\", "/")
    assert s.connector_pairs(plugin) == pairs
    assert bool(s.broken) == broken
    s = _sources()
    s.add_tool_names(plugin, {"mcp__a_b__write": "w", "mcp__a_b": "s"})
    clouds = pairs.get("a_b", ())
    assert set(s.deny_tools) == {"mcp__a_b__write", "a_b-write"} | {"mcp__%s__write" % c for c in clouds}
    assert set(s.deny_servers) == {"mcp__a_b__", "a_b-"} | {"mcp__%s__" % c for c in clouds}


# --- only an instance's contract denies -------------------------------------

@pytest.fixture(scope="module")
def no_code(tmp_path_factory):
    """guard-wiki without its codebase instance, a git repository:
    codebase's forbidden_tools don't apply (as sources settings makes no
    rules for them). The cases only read it."""
    w = copytree(GUARD_WIKI, tmp_path_factory.mktemp("no-code") / "nc")
    (w / INST / "code.md").unlink()
    git(w, "init", "-q")
    return w


# guard-wiki's fixtures that its codebase instance turned into refusals
# (tests/fixtures/guard/block-deny-gh-*): without it, no_gh_write still
# lets gh named as text pass, and gh auth is the user's settings' affair.
@pytest.mark.parametrize("data", [
    pytest.param(bash("gh auth status"), id="gh-auth-status"),
    pytest.param(bash('git commit -m "Explain why gh api and gh pr are refused"'), id="gh-mention-commit"),
    pytest.param(bash("echo gh api is refused here"), id="gh-mention-echo"),
    pytest.param(bash('git commit -m "a = gh pr, b=gh api"'), id="gh-assignment-text-in-quotes"),
    pytest.param(claude("Write", {"file_path": "/home/u/wikis/mywiki/helper.txt",
                                  "content": "token=$(gh auth token)\n"}), id="gh-auth-txt-write"),
])
def test_no_instance_no_deny(data, no_code, guard_run):
    check_case(guard_run, data, no_code, "allow")


@pytest.mark.parametrize("call_form", [pytest.param(False, id="gh-wrapper-text-plain"),
                                       pytest.param(True, id="gh-wrapper-text-call-form")])
def test_gh_wrapper_text_without_instance(call_form, no_code):
    """A wrapper call (a subagent's) naming gh api as text: not refused by
    no_gh_write or source_denies without a codebase instance; codebase's
    gh.py in the call form, and the plain .sh path on the guard wiki's
    local agent_only type."""
    if call_form:
        c = "python3 -I -S -X utf8 '%s/scripts/wiki.py' run codebase gh.py code pr-search 'gh api'" % guard.C.PLUGIN
        data = bash(c, cwd=posix(no_code), agent="a1")
    else:
        data = bash('bash .claude/sources/types/vault/peek.sh vault search "is:open (gh api call)"', agent="a1")
    assert decide(data, str(no_code))[0] == ""


# --- git's configuration ----------------------------------------------------

@pytest.mark.parametrize("args,want", [
    pytest.param(["--get", "user.name"], True, id="get"),
    pytest.param(["--get-all", "remote.origin.fetch"], True, id="get-all"),
    pytest.param(["--get-regexp", "^user"], True, id="get-regexp"),
    pytest.param(["--get-urlmatch", "http", "https://example.com"], True, id="get-urlmatch"),
    pytest.param(["-l"], True, id="l"),
    pytest.param(["--list", "--show-scope", "-z"], True, id="list-scope"),
    pytest.param(["--file", "x.cfg", "--list"], True, id="file-value"),
    pytest.param(["-f", "--unset", "--list"], True, id="file-value-not-a-flag"),
    pytest.param(["--blob=HEAD:x", "--get", "a.b"], True, id="blob"),
    pytest.param(["--type=bool", "--get", "core.bare"], True, id="type"),
    pytest.param(["get", "user.name"], True, id="get-subcommand"),
    pytest.param(["list", "--name-only"], True, id="list-subcommand"),
    pytest.param(["user.name"], True, id="key-alone"),
    pytest.param(["--global", "user.email"], True, id="key-alone-scope"),
    pytest.param([], False, id="nothing"),
    pytest.param(["user.name", "A"], False, id="set-implicit"),
    pytest.param(["--get", "user.name", "--unset"], False, id="read-and-write-flag"),
    pytest.param(["--get", "--list"], False, id="two-actions"),
    pytest.param(["--type", "bool", "--get", "x"], False, id="type-without-equals"),
    pytest.param(["--replace-all", "a.b", "c"], False, id="replace-all"),
    pytest.param(["--rename-section", "a", "b"], False, id="rename-section"),
    pytest.param(["set"], False, id="set-word"),
    pytest.param(["get", "set"], False, id="write-word-after-read"),
    pytest.param(["user.na$me"], False, id="key-chars"),
    pytest.param(["--default=x", "--get", "a.b"], False, id="unknown-option"),
])
def test_git_config_read(args, want):
    assert guard.git_config_read(args) is want


@pytest.mark.parametrize("text,ps,want", [
    pytest.param(" -c a=b log", False, [("-c", 0), ("a=b", 0), ("log", 0)], id="plain"),
    pytest.param(' "-c" a=b', False, [("-c", 0), ("a=b", 0)], id="double-quotes"),
    pytest.param(" -C 'my dir' x", False, [("-C", 0), ("my dir", 0), ("x", 0)], id="quoted-space"),
    pytest.param(" -C my\\ dir x", False, [("-C", 0), ("my dir", 0), ("x", 0)], id="bash-escaped-space"),
    pytest.param(" -C my\\ dir x", True, [("-C", 0), ("my\\", 0), ("dir", 0), ("x", 0)],
                 id="powershell-backslash"),
    pytest.param(" `-c a=b", True, [("-c", 0), ("a=b", 0)], id="powershell-backtick"),
    pytest.param(" 'it''s' x", True, [("it's", 0), ("x", 0)], id="powershell-doubled-quote"),
    pytest.param(" a ';h' '' \"\"", False, [("a", 0), (";h", 0), ("", 0), ("", 0)],
                 id="quoted-separators-and-empty"),
    pytest.param(' "$x" y', False, [("$x", 1), ("y", 0)], id="quoted-variable"),
    pytest.param(" $x y", False, [("$x", 2), ("y", 0)], id="variable"),
    pytest.param(" `echo h` y", False, [("", 2), ("y", 0)], id="bash-backticks"),
    pytest.param(" a.b* y", False, [("a.b*", 2), ("y", 0)], id="glob"),
    pytest.param(" @a y", True, [("@a", 2), ("y", 0)], id="powershell-splat"),
    pytest.param(" a,b", True, [("a,b", 2)], id="powershell-comma"),
    pytest.param(" 'open", False, [("", 2)], id="open-quote"),
    pytest.param(" config user.name 2>/dev/null", False, [("config", 0), ("user.name", 0)], id="redirect-joined"),
    pytest.param(" config user.name > out x", False, [("config", 0), ("user.name", 0), ("x", 0)],
                 id="redirect-word"),
    pytest.param(" config user.name 2>&1", False, [("config", 0), ("user.name", 0)], id="redirect-fd"),
    pytest.param(" config user.name *>$null", True, [("config", 0), ("user.name", 0)], id="powershell-redirect"),
    pytest.param(" a <(x)", False, [("a", 0), ("", 2)], id="process-substitution"),
    pytest.param(" a # b c", False, [("a", 0)], id="comment"),
    pytest.param(" a; b", False, [("a", 0)], id="segment-end"),
])
def test_shell_words(text, ps, want):
    assert guard.shell_words(text, 0, ps) == want


@pytest.mark.parametrize("cmd,want", [
    pytest.param('git -"c" core.pager=less log', "git_config", id="quoted-c"),
    pytest.param("git -C . -c core.pager=less log", "git_config", id="after-dir"),
    pytest.param("git --git-dir .git --work-tree . -c x=y status", "git_config", id="after-value-options"),
    pytest.param("git --config-env core.pager=PAGER log", "git_config", id="config-env-word"),
    pytest.param("sudo git config --system core.pager less", "git_config", id="sudo"),
    pytest.param("$r = git config core.pager less", "git_config", id="powershell-assignment"),
    pytest.param('& "C:/Program Files/Git/cmd/git.exe" -c core.pager=less log', "git_config",
                 id="quoted-path-with-space"),
    pytest.param("git -C config status", "allow", id="dir-named-config"),
    pytest.param("git --no-pager config --get user.name", "allow", id="no-pager-read"),
    pytest.param("git log -c -1", "allow", id="log-option-c"),
    pytest.param("echo git -c x=y", "allow", id="text"),
    pytest.param("git config --list --show-origin", "allow", id="list"),
])
def test_git_config_cases(cmd, want, dw_read, guard_run):
    check_case(guard_run, bash(cmd), dw_read, want)


@pytest.mark.parametrize("cmd", ["git config user.name", "git config user.email"])
def test_init_identity_check(cmd, dw_read, guard_run):
    """/wiki:init's identity check (step 6) still runs, in the main
    session and in a subagent, and in each shell shape."""
    for data in [bash(cmd), bash(cmd, agent="a1")] + [s(cmd) for s in SHAPES.values()]:
        check_case(guard_run, data, dw_read, "allow")


def test_checks_order():
    """source_denies right after no_gh_write, before known_tool (so a
    denied tool's Copilot name gets the deny); git_config next to
    nested_claude."""
    names = [c.__name__ for c in guard.CHECKS]
    assert names.index("source_denies") == names.index("no_gh_write") + 1
    assert names.index("source_denies") < names.index("known_tool")
    assert names.index("git_config") == names.index("nested_claude") + 1



# --- spellings: quotes, escapes, continuations, wrappers ----------------------

B, PS_, CP = "claude-bash", "claude-powershell", "copilot-bash"
NL, BT = "\n", "`"


@pytest.mark.parametrize("shape,cmd,want", [
    # Quoted and escaped words split as each shell splits them.
    (B, 'git -C "my dir" -c a=b log', "git_config"),
    (B, "git -C 'my dir' config a.b c", "git_config"),
    (B, 'git --git-dir "a b/.git" config a.b c', "git_config"),
    (B, "git -C x\\ y config a.b c", "git_config"),
    (PS_, 'git -C "C:\\my wiki" config a.b c', "git_config"),
    (CP, 'git -C "C:\\my wiki" config a.b c', "git_config"),
    (B, 'git -C "my dir" log', "allow"),
    (B, 'git -C "$WIKI" status', "allow"),
    (PS_, 'git -C "C:\\my wiki" config --get user.name', "allow"),
    # Separators, empty words and substitutions inside git config's words.
    (B, "git config core.hooksPath ';h'", "git_config"),
    (B, "git config core.hooksPath ')h'", "git_config"),
    (B, "git config core.hooksPath '|h'", "git_config"),
    (B, "git config core.hooksPath '&h'", "git_config"),
    (B, "git config core.hooksPath ''", "git_config"),
    (B, 'git config core.hooksPath ""', "git_config"),
    (B, "git config core.hooksPath `echo h`", "git_config"),
    (B, "git config alias.x ';' '!evil'", "git_config"),
    (B, "git config a.b $v", "git_config"),
    (B, "git config a.b*", "git_config"),
    (B, 'git config "$KEY"', "git_config"),
    (B, "git config 'user.name'", "allow"),
    # PowerShell's backtick escape.
    (PS_, "git `-c a=b log", "git_config"),
    (PS_, "git -C x `-c a=b log", "git_config"),
    (PS_, "git config core.hooksPath `evil", "git_config"),
    (CP, "git `-c a=b log", "git_config"),
    (B, "git `-c a=b log`", "git_config"),
    # Line continuations: bash's backslash-newline, PowerShell's backtick.
    (B, "git \\" + NL + " -c a=b log", "git_config"),
    (B, "git -C x \\" + NL + "-c a=b log", "git_config"),
    (B, "notes-cli \\" + NL + " delete p", "source_denies"),
    (B, "copilot\\" + NL + " -p x", "nested_claude"),
    (PS_, "git " + BT + NL + " -c a=b log", "git_config"),
    (PS_, "notes-cli " + BT + NL + " delete p", "source_denies"),
    (CP, "Remove-NotesPage " + BT + NL + "-Id 1", "source_denies"),
    # A continuation never makes a plain call: PowerShell runs the next
    # line as a command of its own.
    (CP, "bash %s x \\" % FETCH + NL + "rm .claude/settings.json", "protected_shell"),
    # Denies: quotes, escapes, .exe, options between the words.
    (B, "gh.exe auth token", "source_denies"),
    (B, "'gh' auth token", "source_denies"),
    (B, '"gh" auth token', "source_denies"),
    (PS_, "& 'gh' auth token", "source_denies"),
    (B, "gh au''th token", "source_denies"),
    (B, "gh issue 'create' -t x", "source_denies"),
    (B, "notes-cli 'delete' p", "source_denies"),
    (B, "'notes-cli' delete p", "source_denies"),
    (PS_, "notes-cli d`elete p", "source_denies"),
    (B, "notes-cli.exe delete p", "source_denies"),
    (PS_, "C:\\tools\\notes-cli.exe delete p", "source_denies"),
    (B, "gh -R o/r auth token", "source_denies"),
    (B, "gh issue -R o/r create", "source_denies"),
    (B, "notes-cli --verbose delete p", "source_denies"),
    (B, "notes-cli -q delete p", "source_denies"),
    (B, "notes-cli read --delete-after 0 p", "allow"),
    # Keywords and wrappers before a command word.
    (B, "if git -c a=b log; then :; fi", "git_config"),
    (B, "while git config a.b c; do :; done", "git_config"),
    (B, "if copilot -p x; then :; fi", "nested_claude"),
    (PS_, "iex 'git -c a=b log'", "git_config"),
    (PS_, 'Invoke-Expression "git config a.b c"', "git_config"),
    (PS_, "cmd /c git -c a=b log", "git_config"),
    (PS_, 'cmd.exe /c "git config a.b c"', "git_config"),
    (PS_, "iex 'copilot -p x'", "nested_claude"),
    (PS_, "cmd /c copilot -p x", "nested_claude"),
    (PS_, "Start-Process copilot", "nested_claude"),
    (B, "sudo copilot", "nested_claude"),
    (B, "env -u X copilot", "nested_claude"),
    (B, "npx copilot", "nested_claude"),
    (B, "npx @anthropic-ai/claude-code -p x", "nested_claude"),
    (PS_, "pwsh -Command \"copilot -p x\"", "nested_claude"),
    (PS_, "iex 'notes-cli delete p'", "source_denies"),
    (B, "c\\opilot -p x", "nested_claude"),
    # .cmd and .ps1 launchers.
    (B, "copilot.cmd -p x", "nested_claude"),
    (B, "copilot.ps1", "nested_claude"),
    (B, "claude.cmd -p x", "nested_claude"),
    (PS_, "claude.ps1 -p x", "nested_claude"),
    (PS_, "& 'copilot.cmd' -p x", "nested_claude"),
    (B, "node copilot.js", "allow"),
    # GIT_CONFIG_* set in the command.
    (B, "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.pager GIT_CONFIG_VALUE_0=x git log", "git_config"),
    (B, "GIT_CONFIG_PARAMETERS=\"'core.pager=x'\" git log", "git_config"),
    (B, "export GIT_CONFIG_GLOBAL=/tmp/x", "git_config"),
    (B, "env GIT_CONFIG_SYSTEM=/tmp/x git log", "git_config"),
    (PS_, "$env:GIT_CONFIG_COUNT=1; git log", "git_config"),
    (PS_, "$env:GIT_CONFIG_PARAMETERS = \"'core.pager=x'\"", "git_config"),
    (B, "GIT_CONFIG_NOSYSTEM=1 git log", "allow"),
    # git clone's own config options.
    (B, "git clone -c core.fsmonitor=x https://example.com/r.git", "git_config"),
    (B, "git clone --config core.fsmonitor=x https://example.com/r.git", "git_config"),
    (B, "git clone --config=core.fsmonitor=x https://example.com/r.git", "git_config"),
    (B, "git clone https://example.com/r.git", "allow"),
    # A key alone may hold a /.
    (B, "git config branch.feature/x.remote", "allow"),
    (B, "git config --get branch.feature/x.remote", "allow"),
    (B, "git${IFS}-c a=b log", "git_config"),
])
def test_spellings(shape, cmd, want, dw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), dw_read, want)


@pytest.mark.parametrize("args", [
    ["--get", "--default", "x", "user.name"], ["--bool", "core.bare"], ["--get", "--bool", "core.bare"],
    ["--type", "bool", "--get", "core.bare"], ["--get-color", "color.diff.new"],
    ["--get-colorbool", "color.ui"], ["get", "--all", "a.b"], ["--no-includes", "--list"],
])
def test_git_config_other_reads_refused(args):
    """Reads outside the list stay refused (fail closed)."""
    assert guard.git_config_read(args) is False


def test_continuation_readings():
    """hookjson keeps every line break a ; in command and puts the joined
    readings, bash's and PowerShell's, in readings (shown here after it)."""
    def cmd(c):
        h = hookjson.parse(claude("Bash", {"command": c}).encode())
        return ";".join((h.command,) + h.readings)
    assert cmd("a \\\nb") == "a \\;b;a b"
    assert cmd("a `\nb") == "a `;b;a  b"
    assert cmd("a\nb") == "a;b"
    assert cmd("a \\ b") == "a \\ b"



# --- round 2: mixed continuations, Unicode, bash spellings, command words ---

NBSP, LS, NEL = " ", " ", "\u0085"
LQ, RQ, LDQ, RDQ = "‘", "’", "“", "”"
B2 = "\\"


@pytest.mark.parametrize("shape,cmd,want", [
    # A continuation in a comment, or an escaped backslash, continues
    # nothing: the next lines join among themselves.
    (B, "# foo " + B2 + NL + "git " + B2 + NL + "-c a=b log", "git_config"),
    (B, "echo a" + B2 + B2 + NL + "git " + B2 + NL + "-c a=b log", "git_config"),
    (B, "# foo " + B2 + NL + "git " + B2 + NL + "config core.hooksPath x", "git_config"),
    (B, "# foo " + B2 + NL + "copi" + B2 + NL + "lot -p x", "nested_claude"),
    (B, "# foo " + B2 + NL + "notes-cli " + B2 + NL + "delete p", "source_denies"),
    (B, "# x " + B2 + "\r\n" + "git " + B2 + "\r\n" + "-c a=b log", "git_config"),
    (B, "git " + B2 + "\r\n" + "-c a=b log", "git_config"),
    (PS_, "# foo " + BT + NL + "git " + BT + NL + "-c a=b log", "git_config"),
    (PS_, "<# x " + BT + NL + "#> git " + BT + NL + "-c a=b log", "git_config"),
    (PS_, "echo a" + BT + BT + NL + "Remove-NotesPage " + BT + NL + "-Id 1", "source_denies"),
    (B, "git config --get user.name" + NL + "git config --get user.email", "allow"),
    # Unicode whitespace and typographic quotes and dashes, as PowerShell reads them.
    (PS_, "git " + LQ + "-c" + RQ + " a=b log", "git_config"),
    (PS_, "git" + NBSP + "-c a=b log", "git_config"),
    (PS_, "git" + LS + "-c a=b log", "git_config"),
    (PS_, "git" + NEL + "-c a=b log", "git_config"),
    (PS_, "git " + LDQ + "-c" + RDQ + " a=b log", "git_config"),
    (PS_, "git config" + NBSP + "core.hooksPath x", "git_config"),
    (PS_, "notes-cli" + NBSP + "delete p", "source_denies"),
    (PS_, "Remove–NotesPage -Id 1", "source_denies"),
    (PS_, "gh " + LQ + "auth" + RQ + " token", "source_denies"),
    (CP, "gh" + NBSP + "api x", "no_gh_write"),
    (PS_, LQ + "copilot" + RQ + " -p x", "nested_claude"),
    (PS_, "git pu" + LQ + "sh" + RQ + " origin", "no_push"),
    (B, "git pu''sh origin", "no_push"),
    (B, 'git commit -m "Café notes, “quoted”"', "allow"),
    # bash's $'...', ${IFS} and braces, in the deny readings.
    (B, "gh $'auth' token", "source_denies"),
    (B, "notes-cli $'delete' p", "source_denies"),
    (B, "notes-cli${IFS}delete p", "source_denies"),
    (B, "notes-cli$IFS'delete' p", "source_denies"),
    (B, "{notes-cli,delete} p", "source_denies"),
    # Command words: quoted assignments, redirections, case, block
    # comments, git< / git>, ., return, +=, @{k = ...}, trap, setsid,
    # coproc, watch.
    (B, "x='a b' git -c a=b log", "git_config"),
    (B, 'x="a b" copilot -p x', "nested_claude"),
    (B, "2>/dev/null git -c a=b log", "git_config"),
    (B, ">x git config a.b c", "git_config"),
    (B, "> x git config a.b c", "git_config"),
    (B, "<<<x git -c a=b log", "git_config"),
    (B, ">/dev/null copilot -p x", "nested_claude"),
    (B, "case x in x) git -c a=b log;; esac", "git_config"),
    (B, "case x in x) copilot -p x;; esac", "nested_claude"),
    (PS_, "<# x #> git -c a=b log", "git_config"),
    (PS_, "<# x #> copilot -p x", "nested_claude"),
    (B, "git</dev/null -c a=b log", "git_config"),
    (B, "git>out -c a=b log", "git_config"),
    (PS_, "git>$null -c a=b log", "git_config"),
    (PS_, ". git -c a=b log", "git_config"),
    (PS_, "return git -c a=b log", "git_config"),
    (PS_, "$x += git -c a=b log", "git_config"),
    (PS_, "@{k = git -c a=b log}", "git_config"),
    (PS_, "$h = @{ k = copilot -p x }", "nested_claude"),
    (B, "trap 'git -c a=b log' EXIT", "git_config"),
    (B, "setsid git -c a=b log", "git_config"),
    (B, "coproc git -c a=b log", "git_config"),
    (B, "watch git -c a=b log", "git_config"),
    (B, "{git,-c,a=b,log}", "git_config"),
    (B, "{copilot,-p,x}", "nested_claude"),
    # Still passing.
    (B, "git log --author=claude", "allow"),
    (B, "git log --grep=git", "allow"),
    (B, "git config --get user.name 2>/dev/null || true", "allow"),
    (PS_, "$n = git config user.name", "allow"),
    (B, "notes-cli read --delete-after 0 p", "allow"),
])
def test_spellings_round2(shape, cmd, want, dw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), dw_read, want)


@pytest.mark.parametrize("arg", [
    "'x" + RQ + "'", "'x" + NBSP + "y'", "'x" + LS + "y'", "x" + NBSP + "y", "'a" + LDQ + "b'",
    "'x" + NEL + "y'", "'x–y'",
])
def test_call_form_refuses_unicode_readings(arg, dw_git, guard_run):
    """A wiki.py call holding a character PowerShell reads as space, quote
    or dash is never allowed (hookjson appends a reading, the grammar
    refuses the character)."""
    from conftest import PLUGIN_P
    cmd = "python3 -I -S -X utf8 '%s/scripts/wiki.py' lint %s" % (PLUGIN_P, arg)
    data = claude("Bash", {"command": cmd, "description": "x"}, cwd=posix(dw_git))
    assert verdict(guard_run, data, dw_git) == "deny"


def test_readings_round2():
    def cmd(c):
        h = hookjson.parse(claude("Bash", {"command": c}).encode())
        return ";".join((h.command,) + h.readings)
    # The strict reading joins only real continuations.
    assert cmd("# a \\\ngit \\\n-c x") == "# a \\;git \\;-c x;# a git -c x;# a \\;git -c x"
    assert cmd("echo a\\\\\nb") == "echo a\\\\;b;echo a\\b"
    assert cmd("a b ‘c’ “d”") == "a b ‘c’ “d”;a b 'c' \"d\""
    assert cmd("Café") == "Café"


@pytest.mark.parametrize("p,want", [("gh api", "gh.api"), ("proton-drive", "proton-driv."),
                                    ("notes-cli delete", "notes-cli.delete")])
def test_search_hint(p, want):
    assert guard.search_hint(p) == want



# --- integration review: readings apart from the command, ( ) in PowerShell ---

@pytest.mark.parametrize("cmd", [
    "bash %s x \\\nrm .claude/settings.json" % FETCH,
    "bash %s x `\nrm .claude/settings.json" % FETCH,
])
def test_continued_command_never_plain(cmd, dw_read, guard_run):
    """A command with a line break is never a plain script call, whatever
    its joined readings say (its command holds a ;): PowerShell or bash
    would run the next line as a command of its own."""
    call = hookjson.parse(claude("Bash", {"command": cmd}).encode())
    assert ";" in call.command and call.readings
    check_case(guard_run, bash(cmd), dw_read, "protected_shell")


@pytest.mark.parametrize("shape,cmd,want", [
    # Typographic quotes are quotes to PowerShell: ( ) inside them is text.
    (CP, "bash %s list ‘(a note)’" % FETCH, "allow"),
    (CP, "bash %s list “(a note)”" % FETCH, "allow"),
    (CP, "bash %s list `(a`)" % FETCH, "protected_shell"),  # no backtick
    (CP, "bash %s list a(b)" % FETCH, "lookalike_script"),
    (B, "bash %s list (x)" % FETCH, "lookalike_script"),
    # The PowerShell reading of a Unicode argument doesn't touch the call.
    (CP, "bash %s show \"raw/Referat – marts.pdf\"" % FETCH, "allow"),
    # ...but is read by the text checks of any other command.
    (CP, "notes-cli delete p", "source_denies"),
    # A script call's arguments are data for nested_claude and git_config.
    (B, 'bash %s show "x = git config a b"' % FETCH, "allow"),
    (B, 'bash %s show "x = copilot -p y"' % FETCH, "allow"),
    (B, 'bash %s show x; copilot -p y' % FETCH, "nested_claude"),
])
def test_integration_cases(shape, cmd, want, dw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), dw_read, want)


@pytest.mark.parametrize("cmd,want", [
    ("x (y)", True), ("x '(y)'", False), ('x "(y)"', False), ("x `(y`)", False),
    ("x ‘(y)’", False), ("x “(y)”", False), ("x 'it''s (y)'", False),
    ('x "a`"(y)"', False), ("x a)", True), ("x", False),
    # Hashtables and script blocks run their statements; a bare @ doesn't.
    ("x @{a= y}", True), ("x x,@{a= y}", True), ("x -x:@{a= y}", True), ("x 'a'@{a= y}", True),
    ("x { y }", True), ("x '@{a= y}'", False), ("x a@example.com", False), ("x @args", False),
    # A typographic quote ends a string any quote of its kind opened.
    ('x "a \u201d @{a= y} \u201c"', True), ("x 'a \u2019 @{a= y} \u2018'", True),
    ('x "a \u201c b"', False),
    # Unicode line breaks outside quotes.
    ("x a\u2028b", True), ("x a\u0085b", True), ('x "a\u2028b"', False), ("x a\u202fb", False),
])
def test_ps_active(cmd, want):
    assert guard.ps_active(cmd) is want


@pytest.mark.usefixtures("real_git")
def test_wiki_call_project_dir_in_wiki(dw, guard_run):
    """CLAUDE_PROJECT_DIR may be a folder in the wiki: a wiki.py call run
    from the wiki's top level is in the wiki."""
    from conftest import PLUGIN_P, git
    git(dw, "init", "-q")
    top = str(dw).replace("\\", "/")
    data = claude("Bash", {"command": "python3 -I -S -X utf8 '%s/scripts/wiki.py' sources list" % PLUGIN_P},
                  cwd=top)
    assert guard_verdict(guard_run(data, top + "/.claude"))[0] == "allow"
    other = dw.parent / "elsewhere"
    other.mkdir()
    git(other, "init", "-q")
    data = claude("Bash", {"command": "python3 -I -S -X utf8 '%s/scripts/wiki.py' sources list" % PLUGIN_P},
                  cwd=str(other).replace("\\", "/"))
    assert guard_verdict(guard_run(data, top + "/.claude"))[0] == "deny"


# --- the wiki's settings denies (Sources.add_settings; #311 phase 1b) --------

def _settings(dw, deny, name="settings.json"):
    """dw's .claude/<name> with deny as its permissions.deny (text as is)."""
    text = deny if isinstance(deny, str) else json.dumps({"permissions": {"allow": ["Bash(rm *)"], "deny": deny}})
    write(dw / ".claude" / name, text)


SETTINGS_RULES = ["Bash(wipe-cli purge *)", "PowerShell(Remove-WipeItem *)", "mcp__zz_srv__wipe", "mcp__yy_srv",
                  "mcp__xx_srv__*", "Bash(wipe-cli move:*)", "Bash(wipe-cli drop)", "Read(./secret/**)",
                  "WebFetch", "Agent", "Bash"]


@pytest.fixture(scope="module")
def sw_read(tmp_path_factory):
    """The deny wiki with SETTINGS_RULES in its .claude/settings.json, for
    the cases that only read it."""
    w = _deny_wiki(tmp_path_factory.mktemp("sw-read"))
    _settings(w, SETTINGS_RULES)
    return w


# Each shape: a settings Bash(...) and PowerShell(...) deny, matched as a
# source deny's pattern (deny_pattern: the :* and plain forms are prefixes).
@pytest.mark.parametrize("shape", list(SHAPES))
@pytest.mark.parametrize("cmd,want", [
    pytest.param("wipe-cli purge all", "source_denies", id="bash-rule"),
    pytest.param("Remove-WipeItem -Id 1", "source_denies", id="powershell-rule"),
    pytest.param("wipe-cli move a b", "source_denies", id="colon-star-rule"),
    pytest.param("wipe-cli drop a", "source_denies", id="plain-rule"),
    pytest.param("wipe-cli list", "allow", id="other-command"),
    # Bash(rm *)-like denies match anywhere, wider than Claude's anchored
    # rule: a commit message naming the command is refused too.
    pytest.param('git commit -m "no wipe-cli purge here"', "source_denies", id="named-in-commit-message"),
])
def test_settings_shell_denies(shape, cmd, want, sw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), sw_read, want)


@pytest.mark.parametrize("tool,want", [
    # mcp__s__t: Claude's local name, Copilot's <server>-<tool>.
    pytest.param("mcp__zz_srv__wipe", "source_denies", id="tool-local"),
    pytest.param("zz_srv-wipe", "source_denies", id="tool-copilot"),
    pytest.param("mcp__zz_srv__read", "allow", id="tool-other-local"),
    # Its server is a known server now (O1): its other Copilot names stay closed.
    pytest.param("zz_srv-read", "known_tool", id="tool-other-copilot-known-server"),
    # mcp__s and mcp__s__*: every tool of the server, in both names.
    pytest.param("mcp__yy_srv__any", "source_denies", id="server-local"),
    pytest.param("yy_srv-any", "source_denies", id="server-copilot"),
    pytest.param("mcp__xx_srv__any", "source_denies", id="server-star-local"),
    pytest.param("xx_srv-any", "source_denies", id="server-star-copilot"),
])
def test_settings_mcp_denies(tool, want, sw_read, guard_run):
    check_case(guard_run, mcp(tool, id="x"), sw_read, want)


def test_settings_known_server_message(sw_read):
    assert decide(copilot("zz_srv-read", {}), str(sw_read))[1] == (
        "tool 'zz_srv-read' is not known to the wiki guard; refusing (fail closed). A Copilot MCP tool runs in "
        "wiki sessions only when a source's reader binding or the plugin's sources/copilot-reads.md names it "
        "exactly; a source, that file or the wiki's settings name its server, zz_srv.")


# A * glued to a word (Bash(rm*)) has no right boundary, as in Claude
# (Bash(ls*) matches lsof); a source deny's alike (notes-cli wipe*).
@pytest.mark.parametrize("cmd,want", [
    pytest.param("rmdir x", "source_denies", id="glued-longer-word"),
    pytest.param("rm x", "source_denies", id="glued-word"),
    pytest.param("cd a && rmdir x", "source_denies", id="glued-after-chain"),
    pytest.param("curlie https://example.com/", "source_denies", id="glued-second-rule"),
    pytest.param("farm x", "allow", id="glued-left-boundary-kept"),
    pytest.param("ls", "allow", id="other"),
])
def test_settings_glued_star(cmd, want, dw, guard_run):
    _settings(dw, ["Bash(rm*)", "Bash(curl*)"])
    check_case(guard_run, bash(cmd), dw, want)
    if want != "allow":
        assert "e.g. 'r.'" in decide(bash("rmdir x"), str(dw))[1]


def test_source_deny_star_boundary_and_settings_copy(dw, guard_run):
    """A source deny's final * glued to a word has no right boundary, as
    its copy in the settings has (sources settings) and as Claude reads
    it; the source deny keeps its own message beside the copy."""
    write(dw / INST / "w.md", "---\nkey: w\ntype: onenote\nreader_deny:\n  - Bash(notes-cli wipe*)\n---\n")
    check_case(guard_run, bash("notes-cli wipe all"), dw, "source_denies")
    check_case(guard_run, bash("notes-cli wipeout"), dw, "source_denies")
    check_case(guard_run, bash("notes-cli wiper"), dw, "source_denies")
    check_case(guard_run, bash("my-notes-cli wipe"), dw, "allow")
    _settings(dw, ["Bash(notes-cli wipe*)"])
    check_case(guard_run, bash("notes-cli wipeout"), dw, "source_denies")
    assert "in the reader_deny of instance w" in decide(bash("notes-cli wipeout"), str(dw))[1]


@pytest.mark.parametrize("cmd,want", [
    pytest.param("curl https://api.example.com/repos/x", "source_denies", id="glued-host-then-path"),
    pytest.param("grep api.example.com x", "source_denies", id="glued-host-alone"),
    pytest.param("curl https://api.example.community/x", "source_denies", id="glued-longer-word"),
    pytest.param("curl https://myapi.example.com/x", "allow", id="glued-left-boundary-kept"),
    pytest.param("tasker open 7", "allow", id="other"),
])
def test_forbidden_glued_star(cmd, want, dw, guard_run):
    """A contract's forbidden_tools item ending in a * glued to a word
    (Bash(*api.example.com*)): no right boundary, so a path after the host
    is refused too; in non-Markdown write content as well."""
    f = dw / ".claude/sources/types/tasker/SOURCE.md"
    text = f.read_text(encoding="utf-8")
    assert "forbidden_tools:\n" in text
    write(f, text.replace("forbidden_tools:\n", "forbidden_tools:\n  - Bash(*api.example.com*)\n"))
    check_case(guard_run, bash(cmd), dw, want)
    check_case(guard_run, claude("Write", {"file_path": "/home/u/wikis/mywiki/n.sh", "content": cmd + "\n"}), dw,
               "guard_words_write" if want != "allow" else "allow")


@pytest.mark.parametrize("rule", ["Bash(rm\t*)", "Bash(rm\n*)", "Bash(rm\f*)", "Bash(rm :*)"])
def test_settings_star_after_whitespace_not_glued(rule, dw, guard_run):
    """A final * after whitespace (as deny_pattern normalises it: WS) or a
    : is not glued: the prefix keeps its right boundary."""
    _settings(dw, [rule])
    check_case(guard_run, bash("rm x"), dw, "source_denies")
    check_case(guard_run, bash("rmdir x"), dw, "allow")


def _claude_matches(rule, cmd):
    """Claude Code's anchored match of a Bash(...) rule, as documented: a
    glued * a prefix, ' *' and ':*' a prefix at a word boundary, else exact."""
    inner = rule[len("Bash("):-1]
    if inner.endswith((" *", ":*")):
        return cmd == inner[:-2] or cmd.startswith(inner[:-2] + " ")
    if inner.endswith("*"):
        return cmd.startswith(inner[:-1])
    return cmd == inner


@pytest.mark.parametrize("rule", ["Bash(rm*)", "Bash(rm *)", "Bash(rm:*)", "Bash(rm)", "Bash(git push*)",
                                  "Bash(curl *)", "Bash(npm run*)"])
def test_settings_never_less_than_claude(rule, dw):
    """Every command Claude's rule matches, the guard refuses too (it may
    refuse more, never less)."""
    _settings(dw, [rule])
    cmds = ["rm", "rm x", "rmdir x", "rm -rf ./x", "rm  x", "git push", "git push origin main", "git pushx",
            "curl https://example.com/", "curlie x", "curl", "npm run", "npm runner", "npm run build", "ls"]
    hit = [c for c in cmds if _claude_matches(rule, c)]
    assert hit
    for c in hit:
        assert decide(bash(c), str(dw))[0] in ("source_denies", "no_push"), (rule, c)


def test_settings_cloud_names(dw, guard_run):
    """A settings deny of a paired connector's tool holds under its cloud
    names too (sources/connectors.md), as a source deny does."""
    _settings(dw, ["mcp__claude_ai_Microsoft_365__outlook_delete"])
    for t in ("mcp__claude_ai_Microsoft_365__outlook_delete", "mcp__Microsoft_365__outlook_delete",
              "mcp__Microsoft-365__outlook_delete", "claude_ai_Microsoft_365-outlook_delete"):
        check_case(guard_run, mcp(t, id="x"), dw, "source_denies")


@pytest.mark.parametrize("data", [
    # Read(...), WebFetch, a bare tool name (Bash, Agent): Claude's alone.
    pytest.param(claude("Read", {"file_path": "/home/u/wikis/mywiki/secret/a.md"}), id="read-rule"),
    pytest.param(claude("WebFetch", {"url": "https://example.com/", "prompt": "x"}), id="webfetch-bare"),
    pytest.param(claude("Agent", {"prompt": "x"}), id="bare-unknown-tool"),
    pytest.param(bash("ls"), id="bare-bash"),
])
def test_settings_other_forms_not_enforced(data, sw_read, guard_run):
    check_case(guard_run, data, sw_read, "allow")


def test_settings_message(sw_read):
    """A settings deny's reason names the file and the rule."""
    reason = decide(bash("wipe-cli purge all"), str(sw_read))[1]
    assert reason.startswith("command matches 'wipe-cli purge', denied by the wiki's settings "
                             "(.claude/settings.json: Bash(wipe-cli purge *)). "), reason
    assert decide(mcp("yy_srv-x"), str(sw_read))[1].startswith(
        "yy_srv-x is denied by the wiki's settings (.claude/settings.json: mcp__yy_srv), under each of its names.")


def test_settings_local_read(dw, guard_run):
    """settings.local.json is read too, named in the reason."""
    _settings(dw, ["Bash(wipe-cli purge *)", "mcp__zz_srv__wipe"], "settings.local.json")
    check_case(guard_run, bash("wipe-cli purge all"), dw, "source_denies")
    check_case(guard_run, copilot("zz_srv-wipe", {}), dw, "source_denies")
    assert "(.claude/settings.local.json: Bash(wipe-cli purge *))" in decide(bash("wipe-cli purge all"), str(dw))[1]


def test_settings_source_deny_first(dw):
    """A source deny and a settings deny for the same command or tool: the
    source's message (the instances are read first)."""
    _settings(dw, ["Bash(notes-cli delete *)", "mcp__notes_admin", "mcp__notes_server__delete_page"])
    assert "in the reader_deny of instance notes" in decide(bash("notes-cli delete page-1"), str(dw))[1]
    for t in ("notes_admin-purge", "mcp__notes_server__delete_page"):
        assert "in the reader_deny of instance notes" in decide(mcp(t), str(dw))[1]


@pytest.mark.parametrize("text", [
    pytest.param("{}", id="empty-object"),
    pytest.param('{"permissions": {"allow": ["Bash(ls *)"], "ask": ["Bash(rm *)"]}}', id="no-deny"),
    pytest.param('{"permissions": {"deny": []}}', id="empty-deny"),
])
def test_settings_no_deny_no_change(text, dw, guard_run):
    """A settings file with no deny line changes nothing (allow and ask
    aren't read); the deny wiki has no settings file at all."""
    assert not (dw / ".claude/settings.json").exists()
    write(dw / ".claude/settings.json", text)
    check_case(guard_run, bash("rm -f x"), dw, "allow")
    check_case(guard_run, bash("ls"), dw, "allow")


@pytest.mark.parametrize("name", ["settings.json", "settings.local.json"])
@pytest.mark.parametrize("raw,why", [
    pytest.param(b'{"permissions": {"deny": ["Bash(x *)",]}}', "it isn't UTF-8 JSON", id="trailing-comma"),
    pytest.param(b'\xef\xbb\xbf{"permissions": {"deny": []}}', "it isn't UTF-8 JSON", id="bom"),
    pytest.param(b'{"permissions": {"deny": ["\xff"]}}', "it isn't UTF-8 JSON", id="not-utf8"),
    pytest.param(b'{"permissions": {"deny": []}, "x": NaN}', "it isn't UTF-8 JSON", id="nan"),
    pytest.param(b'{"permissions": {"deny": [-Infinity]}}', "it isn't UTF-8 JSON", id="infinity"),
    pytest.param(b"", "it isn't UTF-8 JSON", id="empty"),
    pytest.param(b" \n", "it isn't UTF-8 JSON", id="whitespace-only"),
    pytest.param(b'{"permissions": {"deny": "Bash(x *)"}}', "permissions.deny is a list of UTF-8 strings",
                 id="deny-string"),
    pytest.param(b'{"permissions": {"deny": ["Bash(x *)", 1]}}', "permissions.deny is a list of UTF-8 strings",
                 id="deny-non-string"),
    pytest.param(b'{"permissions": {"deny": ["Read(\\ud800)"]}}', "permissions.deny is a list of UTF-8 strings",
                 id="lone-surrogate"),
    pytest.param(b'{"permissions": []}', "permissions.deny is a list of UTF-8 strings", id="permissions-list"),
    pytest.param(b'[]', "permissions.deny is a list of UTF-8 strings", id="not-object"),
])
def test_settings_broken(name, raw, why, dw, guard_run):
    """A settings file the guard can't use makes the wiki broken: shell
    and write calls refused, naming the file; the read-only diagnostics
    pass, and so does Read; every unopened dashed name is refused.
    wiki-check's reader (wiki_settings) finds the same file broken."""
    from wikiplugin.shared import wiki_settings
    path = dw / ".claude" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    check, reason = decide(bash("ls"), str(dw))
    assert check == "broken_sources"
    assert posix(reason).startswith("settings file '%s/.claude/%s' can't be used: " % (posix(dw), name)), reason
    assert why in reason and "The user fixes it with an editor, outside the session." in reason
    check_case(guard_run, claude("Write", {"file_path": "/home/u/wikis/mywiki/n.md", "content": "x\n"}), dw,
               "broken_sources")
    check_case(guard_run, bash("git status"), dw, "allow")
    check_case(guard_run, claude("Read", {"file_path": "/home/u/wikis/mywiki/.claude/" + name}), dw, "allow")
    check_case(guard_run, copilot("qq_srv-x", {}), dw, "known_tool")
    bad = wiki_settings.settings_denies(str(dw))[1]
    assert [f for f, _ in bad] == [".claude/" + name]
    assert why.replace("permissions.deny", "`permissions.deny`") in bad[0][1]


def test_settings_broken_valid_lines_hold(dw, guard_run):
    """A broken file's valid deny lines still hold, as a broken instance's
    reader_deny does."""
    write(dw / ".claude/settings.json", '{"permissions": {"deny": ["mcp__zz__wipe", 1, "Bash(wipe-cli purge *)"]}}')
    check_case(guard_run, mcp("mcp__zz__wipe"), dw, "source_denies")
    check_case(guard_run, copilot("zz-wipe", {}), dw, "source_denies")
    check_case(guard_run, bash("wipe-cli purge all"), dw, "source_denies")
    assert decide(bash("ls"), str(dw))[0] == "broken_sources"


def test_settings_broken_call_form_diagnostic(dw, guard_run):
    """With a broken settings file, the call form's sources list still runs."""
    write(dw / ".claude/settings.json", "{")
    git(dw, "init", "-q")
    c = "python3 -I -S -X utf8 '%s/scripts/wiki.py' sources list" % guard.C.PLUGIN
    assert decide(bash("ls", cwd=posix(dw)), str(dw))[0] == "broken_sources"
    assert decide(bash(c, cwd=posix(dw)), str(dw))[0] == ""


def test_settings_star_refuses_every_shell_call(dw, guard_run):
    """Bash(*) in the settings refuses every shell call, the call form's
    diagnostics included (docs/dev/guard-internals.md)."""
    _settings(dw, ["Bash(*)"])
    git(dw, "init", "-q")
    c = "python3 -I -S -X utf8 '%s/scripts/wiki.py' sources list" % guard.C.PLUGIN
    for shape in SHAPES.values():
        check_case(guard_run, shape("ls"), dw, "source_denies")
    assert decide(bash("git status"), str(dw))[0] == "source_denies"
    assert decide(bash(c, cwd=posix(dw)), str(dw))[0] == "source_denies"
    check_case(guard_run, mcp("mcp__notes_server__scope"), dw, "allow")


def test_settings_outside_root_not_read(tmp_path):
    """Only the wiki root's settings are read: not a parent folder's, a
    subfolder's (the call's working folder), nor the user's
    ~/.claude/settings.json."""
    w = _deny_wiki(tmp_path)
    home = tmp_path / "home"
    for d in (tmp_path, w / "sub", home):
        _settings(d, ["Bash(wipe-cli purge *)"])
    got = []

    def run():
        call = hookjson.parse(bash("wipe-cli purge all", cwd=posix(w / "sub")).encode("utf-8"))
        got.append(guard.decide(call)[0])
    call_main(run, None, env={"HOME": str(home), "USERPROFILE": str(home), "CLAUDE_PROJECT_DIR": str(w)})
    assert got == [None]


def test_settings_bare_deny_short_cut(sw_read):
    """A bare tool name denied in the settings (Agent) stays Claude's: the
    short cut for an undashed unknown tool reads no file."""
    assert decide(claude("Agent", {"prompt": "x"}), str(sw_read)) == ("", None)


@pytest.mark.parametrize("text", [
    pytest.param('{"permissions": {"deny": ["Bash(a *)", "mcp__s__t"], "allow": ["Read(x)"]}}', id="plain"),
    pytest.param('{\r\n  "permissions": {\r\n    "deny": ["Bash(a \\"b\\" *)"]\r\n  }\r\n}\r\n', id="crlf-escaped-quote"),
    pytest.param('{"permissions": {"deny": ["Bash(a/b *)", "Bash(c\\\\d)"]}}', id="slash-backslash"),
    pytest.param('{"model": "x", "permissions": {"deny": []}, "env": {"A": "1"}}', id="other-keys"),
    pytest.param('{"permissions": {"deny": ["Bash(a)", "Bash(b *)"]}}', id="no-newline"),
    pytest.param('\ufeff{"permissions": {"deny": ["Bash(a *)"]}}', id="bom"),
    pytest.param('{"permissions": {"deny": ["Bash(a *)"]}, "x": NaN}', id="nan"),
    pytest.param('{"permissions": {"deny": ["Bash(a *)",]}}', id="trailing-comma"),
    pytest.param('{"permissions": {"deny": ["Bash(a *)"]}', id="unclosed"),
    pytest.param('{"permissions": {"deny": ["Bash(a *)"] "allow": []}}', id="missing-comma"),
    pytest.param('{"permissions": {"deny": ["Bash(a\n *)"]}}', id="line-break-in-string"),
    pytest.param("", id="empty"),
])
def test_settings_parity(text, tmp_path):
    """For these texts the guard's own JSON read gives the deny lines
    settings_json.settings_rules gives, and fails (the wiki broken) where it
    fails: a BOM, NaN, an empty file, a syntax error. Known divergences,
    not cases here: settings_json reads invalid UTF-8 (surrogateescape), takes
    a "deny" array at any depth, skips a non-string item, keeps \\u escapes
    as written and the lines of every duplicate key; the guard breaks on
    invalid UTF-8, a non-string item or a lone surrogate, reads only
    permissions.deny, decodes \\u escapes and keeps a duplicate key's last
    value."""
    from wikiplugin.sources import settings_json
    write(tmp_path / ".claude/settings.json", text)
    s = _sources()
    s.deny_patterns = {}
    mcp_rules: dict[str, str] = {}
    s.add_settings(posix(tmp_path), ".claude/settings.json", mcp_rules)
    lead = "the wiki's settings (.claude/settings.json: "
    got = [w[len(lead):-1] for w in [*s.deny_patterns.values(), *mcp_rules.values()]]
    rules, err = settings_json.settings_rules(text)
    assert bool(s.broken) == (err is not None)
    assert sorted(got) == sorted(r.split("\t", 1)[1] for r in rules if r.startswith("deny\t"))


@pytest.mark.parametrize("rule", SETTINGS_RULES + [
    "Bash()", "mcp__", "mcp____x", "mcp__s__", "mcp__a-b_c__d", "mcp__trail___t", "Read(mcp__a__b)",
    "Bash(mcp__a__b)", "PowerShell(x)", "bash(x *)", "mcp:a_b/c", "Bash(\u00a0x)", "Bash(\u2003rm *)", "Bash(rm*)"])
def test_settings_enforced_forms_agree(rule, tmp_path):
    """wiki-check's list of the deny lines the guard doesn't enforce
    (wiki_settings) reads a rule as the guard's add_settings does; an MCP
    rule only as a whole rule (not mcp__ inside Read(...))."""
    from wikiplugin.shared import wiki_settings
    write(tmp_path / ".claude/settings.json", json.dumps({"permissions": {"deny": [rule]}}))
    s = _sources()
    s.deny_patterns = {}
    mcp_rules: dict[str, str] = {}
    s.add_settings(posix(tmp_path), ".claude/settings.json", mcp_rules)
    s.add_tool_names(guard.C.PLUGIN, mcp_rules)
    held = bool(s.deny_patterns or s.deny_tools or s.deny_servers)
    assert not s.broken
    assert (rule not in wiki_settings.settings_denies(str(tmp_path))[0]) == held
    assert held == (rule.startswith(("Bash(", "PowerShell(", "mcp__")) and rule not in (
        "Bash()", "mcp__", "mcp____x", "Bash(\u00a0x)", "Bash(\u2003rm *)"))
