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

import guard
import hookjson
import pytest

from conftest import TESTS, call_main, copytree, guard_verdict, write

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


def claude(tool, ti, cwd="/home/u/wikis/mywiki", agent=""):
    d = {"session_id": "t", "cwd": cwd, "hook_event_name": "PreToolUse", "tool_name": tool,
         "tool_input": ti, "tool_use_id": "x"}
    if agent:
        d["agent_id"] = agent
    return json.dumps(d, ensure_ascii=False)


def copilot(tool, ti, cwd="/home/u/wikis/mywiki"):
    return json.dumps({"hook_event_name": "PreToolUse", "session_id": "00000000-0000-4000-8000-000000000001",
                       "timestamp": "2026-01-01T00:00:00.000Z", "cwd": cwd,
                       "tool_use_id": "toolu_0000000000000000000001", "tool_name": tool, "tool_input": ti},
                      ensure_ascii=False)


# The three shapes a shell call comes in: Claude's Bash, Claude's
# PowerShell, Copilot's Bash tool (its shell on every platform) carrying
# PowerShell text.
SHAPES = {
    "claude-bash": lambda c: claude("Bash", {"command": c, "description": "x"}),
    "claude-powershell": lambda c: claude("PowerShell", {"command": c, "description": "x"}),
    "copilot-bash": lambda c: copilot("Bash", {"command": c, "description": "<description>"}),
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
    # A contract's forbidden_tools MCP item.
    pytest.param("mcp__tasker__close_task", "source_denies", id="forbidden-local"),
    pytest.param("tasker-close_task", "source_denies", id="forbidden-copilot"),
    # The reader's bound tool passes; its Copilot name stays unknown
    # (phase 3), refused by known_tool.
    pytest.param("mcp__notes_server__scope", "allow", id="bound-tool"),
    pytest.param("notes_server-scope", "known_tool", id="bound-tool-copilot-unknown"),
    pytest.param("mcp__notes_server__delete_pages", "allow", id="exact-tool-name"),
    pytest.param("mcp__notes_administer__x", "allow", id="server-rule-exact-server"),
])
def test_mcp_names(tool, want, dw_read, guard_run):
    check_case(guard_run, mcp(tool, id="x"), dw_read, want)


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
    # No * but at the end: today's prefix (Bash(bash * *) every bash call).
    pytest.param("Bash(notes-cli delete *)", ("notes-cli delete",), id="trailing-star"),
    pytest.param("Bash(notes-cli move:*)", ("notes-cli move",), id="colon-star"),
    pytest.param("Bash(Gh  Auth)", ("gh auth",), id="no-star"),
    pytest.param("Bash(*)", ("",), id="star"),
    pytest.param("Bash(bash *)", ("bash",), id="shell-prefix"),
    pytest.param("Bash(bash * *)", ("bash",), id="only-blank-between"),
    pytest.param("Bash(/opt/x/notes-cli wipe *)", ("/opt/x/notes-cli wipe",), id="prefix-path-kept"),
    # Inner stars: every literal part, spaces kept but before a final *; a
    # lone shell name first dropped, a path from its last segment on.
    pytest.param("Bash(bash */plugins/onenote/scripts/onenote.sh signin*)", ("", "onenote.sh signin"),
                 id="onenote"),
    pytest.param("Bash(bash */x.sh signin:*)", ("", "x.sh signin"), id="inner-and-colon-star"),
    pytest.param("Bash(pwsh*/x.ps1 -Wipe*)", ("", "x.ps1 -wipe"), id="shell-without-space"),
    pytest.param("Bash(python3 * -m tool wipe)", ("", " -m tool wipe"), id="interpreter"),
    pytest.param("Bash(/bin/bash */x/onenote.sh signin*)", ("", "onenote.sh signin"), id="shell-as-path"),    pytest.param("Bash(bashful */x.sh go)", ("bashful ", "x.sh go"), id="not-a-shell-name"),
    pytest.param("Bash(tasker * --dir /a/b purge)", ("tasker ", " --dir /a/b purge"), id="path-not-first-word"),
    pytest.param("Bash(tasker */bin/ *)", ("tasker ", "/bin/"), id="path-ends-in-slash"),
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
    pytest.param("sh onenote.sh signin", True, id="other-shell"),
    pytest.param("bash /home/u/x/plugins/onenote/scripts/onenote.sh page --id 1", False, id="read"),
    pytest.param("bash --version", False, id="bash-alone"),
    pytest.param("bash /home/u/x/plugins/onenote/scripts/onenote.sh signins", False, id="right-boundary"),
    pytest.param("bash /home/u/x/myonenote.sh signin", False, id="left-boundary"),
    # Accepted: a script of the same name elsewhere.
    pytest.param("bash /home/u/other/onenote.sh signin", True, id="same-name-elsewhere"),
    pytest.param("tasker -b\nMain purge", True, id="star-newline"),
    pytest.param("tasker -c 'cd /a b && x' purge", True, id="star-any-text"),
    pytest.param("purge; tasker list", False, id="order"),
    pytest.param("/opt/remove-notes -force", True, id="after-leading-star"),
    pytest.param("myremove-notes -force", False, id="word-boundary-after-star"),
])
def test_whole_pattern_hit(cmd, hit):
    """Every literal part, in order, any text for a * (slashes, spaces,
    line breaks); a part after a * that starts with a word character at a
    boundary; never the bash before the first *."""
    pats = {guard.deny_pattern("Bash(bash */plugins/onenote/scripts/onenote.sh signin*)"): "a",
            guard.deny_pattern("Bash(tasker * purge*)"): "b",
            guard.deny_pattern("PowerShell(*Remove-Notes -Force*)"): "c"}
    assert (guard.Sources.shell_hit(cmd, pats) is not None) == hit


@pytest.mark.parametrize("cmd,hit", [
    pytest.param("/bin/bash /home/u/x/onenote.sh signin", True, id="as-written"),
    pytest.param("sh onenote.sh signin", True, id="other-shell"),
    pytest.param("bash<&0 onenote.sh signin", True, id="no-space-after-bash"),
    pytest.param("/bin/bash /home/u/x/onenote.sh page 1", False, id="read"),
    pytest.param("/bin/bash --version", False, id="shell-alone"),
])
def test_shell_as_path_dropped(cmd, hit):
    """A first part that is a shell given as a path (/bin/bash) is dropped
    as bash is."""
    pats = {guard.deny_pattern("Bash(/bin/bash */x/onenote.sh signin*)"): "a"}
    assert (guard.Sources.shell_hit(cmd, pats) is not None) == hit


def test_whole_pattern_long_text():
    """A long text with the first part repeated and no match is read once
    per part, not once per repeat: this returns at once."""
    pats = {guard.deny_pattern("Bash(tasker * purge*)"): "b"}
    text = "purge " + "tasker -x y " * 17000
    assert len(text) > 200_000
    assert guard.Sources.shell_hit(text, pats) is None
    assert guard.Sources.shell_hit(text + "purge", pats) == ("tasker * purge", "b")


ONENOTE = "C:/src/x/plugins/onenote/scripts/onenote.sh"


# The onenote instance binds a reader run through bash, signin and signout
# in reader_deny (issue 187): those are refused in every shape and
# spelling; the reader's reads, bash alone and the core helpers' old form
# pass.
@pytest.mark.parametrize("shape", list(SHAPES))
@pytest.mark.parametrize("cmd,want", [
    pytest.param("bash %s signin --browser" % ONENOTE, "source_denies", id="signin"),
    pytest.param("& bash '%s' signout | Out-Null" % ONENOTE, "source_denies", id="signout-powershell-text"),
    pytest.param("cd C:/src/x/plugins/onenote/scripts && bash onenote.sh signin", "source_denies", id="cd-then-name"),
    pytest.param("bash ./onenote.sh signin", "source_denies", id="dot-slash"),
    pytest.param("bash plugins/onenote/scripts/onenote.sh signin", "source_denies", id="relative"),
    pytest.param("bash C:/src/x/plugins/onenote/scripts/./onenote.sh signin", "source_denies", id="dot-segment"),
    pytest.param("bash C:/src/x/plugins/onenote//scripts/onenote.sh signout", "source_denies", id="double-slash"),
    pytest.param("bash<&0 %s signin" % ONENOTE, "source_denies", id="no-space-after-bash"),
    pytest.param('bash %s page --id 0-abc --out-dir "~/.cache/wiki-sources/mywiki/onenote/Plans/"' % ONENOTE,
                 "allow", id="page"),
    pytest.param("& bash '%s' pages 'Team notebook > Plans' | Out-Null" % ONENOTE, "allow",
                 id="pages-powershell-text"),
    pytest.param("bash %s status" % ONENOTE, "allow", id="status"),
    pytest.param("bash --version", "allow", id="bash-alone"),
    pytest.param("bash /home/u/src/x/plugins/onenote/scripts/onenote.sh status; bash --version", "allow",
                 id="chained-reads"),
    # A known gap (docs/guard.md): a backslash path with the word quoted.
    pytest.param("bash C:\\src\\x\\plugins\\onenote\\scripts\\onenote.sh 'signin'", "allow",
                 id="gap-backslash-path-quoted-word"),
])
def test_onenote_reader_deny(shape, cmd, want, dw_read, guard_run):
    check_case(guard_run, SHAPES[shape](cmd), dw_read, want)


# A core helper in its old form runs only through a Bash tool.
@pytest.mark.parametrize("shape", ["claude-bash", "copilot-bash"])
def test_onenote_helper_old_form(shape, dw_read, guard_run):
    cmd = ('bash %s/scripts/decode-download.sh onenote "/home/u/.claude/projects/x/tool-results/a.json" '
           '"Plans/Kickoff/plan.pdf"' % guard.C.PLUGIN)
    check_case(guard_run, SHAPES[shape](cmd), dw_read, "allow")


def test_onenote_message(dw_read):
    check, reason = decide(bash("bash %s signin" % ONENOTE), str(dw_read))
    assert reason == (
        "command matches '*onenote.sh signin', denied by "
        "'Bash(bash */plugins/onenote/scripts/onenote.sh signin*)' in the reader_deny of instance onenote. "
        "The guard matches the command's text whatever the shell, so a commit message naming it is refused "
        "too: leave it out (to search for it, write the pattern without it, e.g. "
        "'*onenote.sh.signin'). Sources are read only as their SOURCE.md says "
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
    assert reason.startswith("command matches 'tasker * purge', denied by 'Bash(tasker * purge*)' in the "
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
    return s


@pytest.mark.parametrize("text,pairs,broken", [
    pytest.param(None, {}, True, id="missing"),
    pytest.param("# no frontmatter\n", {}, True, id="no-frontmatter"),
    pytest.param("---\nservers:\n---\n", {}, True, id="empty"),
    pytest.param("---\nservers:\n  - local=a_b cloud=B\n  - a=b\n---\n", {}, True, id="bad-item"),
    pytest.param("---\nservers:\n  - local=a_b cloud=B\n---\n", {"a_b": "B"}, False, id="ok"),
])
def test_connector_pairs(text, pairs, broken, tmp_path):
    """The guard reads sources/connectors.md as sourcelib does; a table it
    can't read makes the wiki broken, and the local and Copilot names of
    a denied tool still hold."""
    if text is not None:
        write(tmp_path / "sources" / "connectors.md", text)
    s = _sources()
    plugin = str(tmp_path).replace("\\", "/")
    assert s.connector_pairs(plugin) == pairs
    assert bool(s.broken) == broken
    s = _sources()
    s.add_tool_names(plugin, {"mcp__a_b__write": "w"})
    want = {"mcp__a_b__write", "a_b-write"} | ({"mcp__B__write"} if pairs else set())
    assert set(s.deny_tools) == want


# --- only an instance's contract denies -------------------------------------

@pytest.fixture
def no_code(tmp_path):
    """guard-wiki without its codebase instance: codebase's forbidden_tools
    don't apply (as sources.sh settings makes no rules for them)."""
    w = copytree(GUARD_WIKI, tmp_path / "nc")
    (w / INST / "code.md").unlink()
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


def test_gh_wrapper_text_without_instance(no_code):
    """The codebase wrapper call naming gh api as text: not refused by
    no_gh_write or source_denies without a codebase instance."""
    data = bash('bash %s/sources/codebase/gh.sh code pr-search "is:open (gh api call)"' % guard.C.PLUGIN)
    assert decide(data, str(no_code))[0] not in ("no_gh_write", "source_denies")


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
    (CP, "bash " + guard.C.PLUGIN + "/scripts/lint.sh \\" + NL + "rm .claude/settings.json", "protected_shell"),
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
def test_call_form_refuses_unicode_readings(arg, dw, guard_run):
    """A wiki.py call holding a character PowerShell reads as space, quote
    or dash is never allowed (hookjson appends a reading, the grammar
    refuses the character)."""
    from conftest import PLUGIN_P, git
    git(dw, "init", "-q")
    cmd = "python3 -I -S -X utf8 '%s/scripts/wiki.py' lint %s" % (PLUGIN_P, arg)
    data = claude("Bash", {"command": cmd, "description": "x"}, cwd=str(dw).replace("\\", "/"))
    assert verdict(guard_run, data, dw) == "deny"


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
    "bash %s/scripts/lint.sh x \\\nrm .claude/settings.json" % guard.C.PLUGIN,
    "bash %s/scripts/lint.sh x `\nrm .claude/settings.json" % guard.C.PLUGIN,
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
    (CP, "bash %s/scripts/sources.sh list ‘(a note)’" % guard.C.PLUGIN, "allow"),
    (CP, "bash %s/scripts/sources.sh list “(a note)”" % guard.C.PLUGIN, "allow"),
    (CP, "bash %s/scripts/sources.sh list `(a`)" % guard.C.PLUGIN, "protected_shell"),  # no backtick
    (CP, "bash %s/scripts/sources.sh list a(b)" % guard.C.PLUGIN, "lookalike_script"),
    (B, "bash %s/scripts/sources.sh list (x)" % guard.C.PLUGIN, "lookalike_script"),
    # The PowerShell reading of a Unicode argument doesn't touch the call.
    (CP, "bash %s/scripts/ocr.sh \"raw/Referat – marts.pdf\"" % guard.C.PLUGIN, "allow"),
    # ...but is read by the text checks of any other command.
    (CP, "notes-cli delete p", "source_denies"),
    # A script call's arguments are data for nested_claude and git_config.
    (B, 'bash %s/scripts/sources.sh show "x = git config a b"' % guard.C.PLUGIN, "allow"),
    (B, 'bash %s/scripts/sources.sh show "x = copilot -p y"' % guard.C.PLUGIN, "allow"),
    (B, 'bash %s/scripts/sources.sh show x; copilot -p y' % guard.C.PLUGIN, "nested_claude"),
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
