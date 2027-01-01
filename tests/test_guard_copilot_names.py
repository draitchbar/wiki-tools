"""Copilot MCP names in the guard, the exact-name rule
(docs/dev/guard-internals.md): a Copilot
<server>-<tool> that equals the Copilot name of a bound mcp: item is that
item's MCP tool, judged as Claude's call; every other dashed name stays
unknown and refused.

The parity matrix: each case under Claude's local name, its cloud name
where the server is paired (sources/connectors.md) and Copilot's name,
each through guard.main in-process from a hook payload of its client
(Copilot's shape from tests/live/results.md, S1 and S2, rewritten with
made-up values), and for a refusal the deciding check. Made-up servers
only (docs/adr.md, 6)."""

import json
import shutil
from pathlib import Path

import pytest
from wikiplugin.guard import guard, hookjson

from conftest import TESTS, call_main, copytree, guard_verdict, write

INST = Path(".claude/sources/instances")
CLOUD_ID = "00000000-0000-4000-8000-000000000001"

# One jira instance: a bound plain tool, a dispatcher limited to one
# operation, a paired server's tool, an @copilot item, two denied write
# tools; and an old instance holding a GitHub server (validation refuses
# a new one).
TRACKER = """---
key: tracker
type: jira
site: example.atlassian.net
state:
  - last_checked
reader:
  - search: mcp:atlassian/searchJiraIssuesUsingJql
  - read issue: mcp:atlassian/executeRead name=getJiraIssue
  - list comments: mcp:claude_ai_Atlassian_MCP/listJiraIssueComments
  - find project: mcp:cp_only/listProjects @copilot
reader_deny:
  - mcp:atlassian/executeWrite
  - mcp:claude_ai_Atlassian_MCP/executeWrite
---
"""
LEGACY = """---
key: legacy
type: jira
site: example.atlassian.net
state:
  - last_checked
reader:
  - search: mcp:ex_GitHub/search_code
---
"""

# A reader plugin bound through its MCP server (made-up server rdr): Claude's
# literals of the plugin's server, Copilot's item; and a filesystem
# instance whose roots reader_inputs keeps out of every bound tool's inputs.
NOTES = """---
key: notes
type: jira
site: example.atlassian.net
state:
  - last_checked
reader:
  - read issue: mcp__plugin_rdr_rdr__page
  - search: mcp__plugin_rdr_rdr__status
  - read issue: mcp:rdr/page @copilot
---
"""
ARCHIVE = """---
key: archive
type: local-folder
roots:
  - /home/u/Archive
  - ~/Ledger
state:
  - last_checked
---
"""


def _wiki(d, files):
    w = copytree(TESTS / "guard-wiki", d / "cw")
    shutil.rmtree(w / INST)
    for k, text in files.items():
        write(w / INST / (k + ".md"), text)
    return w


@pytest.fixture(scope="module")
def cw(tmp_path_factory):
    """The matrix's wiki, read only (one copy per module)."""
    return _wiki(tmp_path_factory.mktemp("cw"), {"tracker": TRACKER, "legacy": LEGACY, "notes": NOTES,
                                                  "archive": ARCHIVE})


def claude(tool, ti):
    return json.dumps({"session_id": "t", "cwd": "/home/u/wikis/mywiki", "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_input": ti, "tool_use_id": "x"})


def copilot(tool, ti):
    """Copilot CLI's PreToolUse payload (S2): tool_input is the MCP
    arguments verbatim, a dispatcher's name top-level."""
    return json.dumps({"hook_event_name": "PreToolUse", "session_id": "00000000-0000-4000-8000-000000000002",
                       "timestamp": "2026-01-01T00:00:00.000Z", "cwd": "/home/u/wikis/mywiki",
                       "tool_use_id": "toolu_0000000000000000000001", "tool_name": tool, "tool_input": ti})


def deciding(data, wiki):
    """The name of the check that refuses data in wiki ("" if none),
    in-process through hookjson.parse and guard.decide."""
    got = []

    def run():
        call = hookjson.parse(data.encode("utf-8"))
        assert call is not None
        check = guard.decide(call)[0]
        got.append(check.__name__ if check else "")
    call_main(run, None, env={"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": str(wiki)})
    return got[0]


def outcome(guard_run, data, wiki):
    """"allow" (main gives no reply) or the deciding check's name, main's
    verdict and decide's agreeing."""
    verdict = guard_verdict(guard_run(data, str(wiki)))[0]
    check = deciding(data, wiki)
    assert (verdict == "allow") == (check == ""), (verdict, check)
    return check or "allow"


DISPATCH = {"cloudId": CLOUD_ID, "inputs": {"issueIdOrKey": "ABC-1"}}

# (Claude's local name, its cloud name or None, Copilot's name, tool
# input, the decision in every name).
PARITY = [
    pytest.param("mcp__atlassian__searchJiraIssuesUsingJql", None, "atlassian-searchJiraIssuesUsingJql",
                 {"cloudId": CLOUD_ID, "jql": "project = ABC"}, "allow", id="bound-tool"),
    pytest.param("mcp__atlassian__executeRead", None, "atlassian-executeRead",
                 dict(DISPATCH, name="getJiraIssue"), "allow", id="dispatcher-in-limit"),
    pytest.param("mcp__atlassian__executeRead", None, "atlassian-executeRead",
                 dict(DISPATCH, name="createJiraIssue"), "reader_tools", id="dispatcher-out-of-limit"),
    pytest.param("mcp__atlassian__executeRead", None, "atlassian-executeRead",
                 DISPATCH, "reader_tools", id="dispatcher-no-name"),
    pytest.param("mcp__atlassian__executeRead", None, "atlassian-executeRead",
                 dict(DISPATCH, name=["getJiraIssue"]), "reader_tools", id="dispatcher-name-not-string"),
    pytest.param("mcp__claude_ai_Atlassian_MCP__listJiraIssueComments", "mcp__Atlassian_MCP__listJiraIssueComments",
                 "claude_ai_Atlassian_MCP-listJiraIssueComments", {"issueIdOrKey": "ABC-1"}, "allow",
                 id="bound-tool-paired"),
    pytest.param("mcp__cp_only__listProjects", None, "cp_only-listProjects", {}, "allow", id="bound-copilot-item"),
    pytest.param("mcp__atlassian__executeWrite", None, "atlassian-executeWrite", dict(DISPATCH, name="createJiraIssue"),
                 "source_denies", id="denied-write"),
    pytest.param("mcp__claude_ai_Atlassian_MCP__executeWrite", "mcp__Atlassian_MCP__executeWrite",
                 "claude_ai_Atlassian_MCP-executeWrite", dict(DISPATCH, name="createJiraIssue"), "source_denies",
                 id="denied-write-paired"),
    # reader_inputs: a bound tool's top-level string inputs name no
    # protected path and no source root; its output folder is the cache's.
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page",
                 {"id": "1-a", "out_dir": "~/.cache/wiki-sources/notes"}, "allow", id="inputs-cache"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page",
                 {"id": "1-a", "out_dir": "/home/u/.cache/wiki-sources/notes", "walk": "/home/u/.cache/wiki-sources"},
                 "allow", id="inputs-cache-absolute"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page", {"id": "1-a", "out_dir": ".claude/settings.json"},
                 "reader_inputs", id="inputs-claude-settings"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page",
                 {"id": "1-a", "out_dir": "/home/u/wikis/mywiki/.git/config"}, "reader_inputs", id="inputs-git-config"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page", {"id": "1-a", "out_dir": "~/.claude/plugins/cache/x"},
                 "reader_inputs", id="inputs-claude-plugins"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page",
                 {"id": "1-a", "out_dir": "~/.copilot/installed-plugins/x"}, "reader_inputs", id="inputs-copilot-plugins"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page", {"id": "1-a", "out_dir": "/home/u/Archive/x"},
                 "reader_inputs", id="inputs-root"),
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page",
                 {"id": "1-a", "walk": "/home/u/wikis/mywiki/.claude/sources/x"}, "reader_inputs",
                 id="inputs-walk-sources"),
    # A relative .mcp.json has no "/": matched without the realpath forms.
    pytest.param("mcp__plugin_rdr_rdr__page", None, "rdr-page", {"id": "1-a", "out_dir": ".mcp.json"},
                 "reader_inputs", id="inputs-no-slash"),
    # The stated false positive: search text naming a root is refused too.
    pytest.param("mcp__atlassian__searchJiraIssuesUsingJql", None, "atlassian-searchJiraIssuesUsingJql",
                 {"cloudId": CLOUD_ID, "jql": 'text ~ "/home/u/Archive/2026"'}, "reader_inputs",
                 id="inputs-jql-root"),
    # A paired tool's cloud name is bound too (Sources.bound).
    pytest.param("mcp__claude_ai_Atlassian_MCP__listJiraIssueComments", "mcp__Atlassian_MCP__listJiraIssueComments",
                 "claude_ai_Atlassian_MCP-listJiraIssueComments", {"issueIdOrKey": "/home/u/Archive/x"},
                 "reader_inputs", id="inputs-root-paired"),
    # Top-level strings only: a dispatcher's nested inputs aren't read
    # (the named gap).
    pytest.param("mcp__atlassian__executeRead", None, "atlassian-executeRead",
                 {"cloudId": CLOUD_ID, "name": "getJiraIssue", "inputs": {"issueIdOrKey": "/home/u/Archive/x"}},
                 "allow", id="inputs-nested-unread"),
]


@pytest.mark.parametrize("local,cloud,cp,ti,want", PARITY)
def test_parity(local, cloud, cp, ti, want, cw, guard_run):
    """A bound or denied tool: the same decision under every name."""
    got = [outcome(guard_run, claude(local, ti), cw), outcome(guard_run, copilot(cp, ti), cw)]
    if cloud:
        got.append(outcome(guard_run, claude(cloud, ti), cw))
    assert got == [want] * len(got)


@pytest.mark.parametrize("local,cp,in_claude", [
    # Claude's guard lets an unbound tool through (its settings prompt);
    # Copilot has no settings layer, so the guard refuses it.
    pytest.param("mcp__atlassian__getJiraIssue", "atlassian-getJiraIssue", "allow", id="unbound-tool-bound-server"),
    pytest.param("mcp__other_srv__find", "other_srv-find", "allow", id="unbound-server"),
    # A literal item opens no Copilot name (the surface: not usable there).
    pytest.param("mcp__claude_ai_Atlassian_MCP__getJiraIssue", "claude_ai_Atlassian_MCP-getJiraIssue", "allow",
                 id="literal-only"),
    # A GitHub server, bound in an old instance: refused in both clients.
    pytest.param("mcp__ex_GitHub__search_code", "ex_GitHub-search_code", "no_push", id="github-server"),
    # Copilot's own connector names: no mcp: item renders them (only
    # Microsoft 365's read tools pass, test_copilot_reads).
    pytest.param(None, "github-copilot-connector-0a1b2c3d-getJiraIssue", None, id="github-copilot-connector"),
])
def test_unbound_refused_in_copilot(local, cp, in_claude, cw, guard_run):
    if local:
        assert outcome(guard_run, claude(local, {}), cw) == in_claude
    assert outcome(guard_run, copilot(cp, {}), cw) == "known_tool"


@pytest.mark.parametrize("cp,want", [
    pytest.param("workiq-fetch", "allow", id="workiq-read"),
    pytest.param("github-copilot-connector-0a1b2c3d-search_paths", "allow", id="connector-read"),
    pytest.param("browser-use-list_tabs", "allow", id="browser-read"),
    pytest.param("workiq-do_action", "known_tool", id="workiq-write"),
    pytest.param("github-copilot-connector-0a1b2c3d-create_entity", "known_tool", id="connector-write"),
    pytest.param("browser-use-run_javascript", "known_tool", id="browser-acts"),
    pytest.param("github-copilot-connector-x-fetch", "known_tool", id="connector-not-hex"),
    # A deny of workiq's tool holds for the connector too.
    pytest.param("github-copilot-connector-0a1b2c3d-retrieve", "source_denies", id="connector-denied"),
])
def test_copilot_reads(cp, want, tmp_path, guard_run):
    """Copilot's read tools of workiq, its connector and browser-use pass
    unbound, checked as Claude's call (a deny holds); their other tools
    stay refused."""
    w = _wiki(tmp_path, {"a": _inst("a", deny=["mcp:workiq/retrieve"])})
    assert outcome(guard_run, copilot(cp, {}), w) == want


@pytest.mark.parametrize("out_dir", [
    pytest.param("~/Ledger/x", id="tilde-root"),
    pytest.param("$HOME/Ledger/x", id="home-root"),
])
def test_reader_inputs_root_forms(out_dir, cw, guard_run):
    """A root written with ~ is found in an input as written and in the
    shell's spellings of home (Claude's names only: Copilot's are the
    matrix's)."""
    assert outcome(guard_run, claude("mcp__plugin_rdr_rdr__page", {"out_dir": out_dir}), cw) == "reader_inputs"


def test_reader_inputs_unbound(cw, guard_run):
    """An unbound tool of the reader's server isn't checked in Claude (its
    settings prompt); in Copilot its name is refused, as every unbound one."""
    ti = {"out_dir": "/home/u/wikis/mywiki/.claude/settings.json"}
    assert outcome(guard_run, claude("mcp__plugin_rdr_rdr__signin", ti), cw) == "allow"
    assert outcome(guard_run, copilot("rdr-signin", ti), cw) == "known_tool"


def test_reader_inputs_cloud_name_no_deny(tmp_path, guard_run):
    """With no MCP deny in the wiki the connector table is still read for
    the bound tools' cloud names."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: mcp:claude_ai_Atlassian_MCP/listJiraIssueComments"]),
                         "archive": ARCHIVE})
    data = claude("mcp__Atlassian_MCP__listJiraIssueComments", {"issueIdOrKey": "/home/u/Archive/x"})
    assert outcome(guard_run, data, w) == "reader_inputs"


def test_reader_inputs_message(cw, guard_run):
    """The refusal names the tool, the input field and what it hit."""
    r = guard_run(copilot("rdr-page", {"id": "1-a", "out_dir": "/home/u/Archive/x"}), str(cw))
    msg = guard_verdict(r)[1]
    for part in ("mcp__rdr__page's input 'out_dir'", "'/home/u/Archive'", "under the cache", "rdr-page"):
        assert part in msg, msg


def test_literal_item_opens_no_name(tmp_path, guard_run):
    """Bound as a literal, the tool's Copilot name stays unknown; as an mcp:
    item, the same name passes."""
    lit = TRACKER.replace("mcp:atlassian/searchJiraIssuesUsingJql", "mcp__atlassian__searchJiraIssuesUsingJql")
    w = _wiki(tmp_path, {"tracker": lit})
    data = copilot("atlassian-searchJiraIssuesUsingJql", {"jql": "x"})
    assert outcome(guard_run, data, w) == "known_tool"
    assert outcome(guard_run, claude("mcp__atlassian__searchJiraIssuesUsingJql", {"jql": "x"}), w) == "allow"


def test_outside_wiki(tmp_path, guard_run):
    """Outside a wiki no binding applies: a Copilot MCP name passes to
    Copilot's own policy, as source denies don't hold there either (O1,
    #311; it was refused)."""
    data = copilot("atlassian-searchJiraIssuesUsingJql", {"jql": "x"})
    assert outcome(guard_run, data, tmp_path) == "allow"


def test_broken_wiki(tmp_path, guard_run):
    """While a source file can't be used, a bound tool is refused in both
    clients (its limits are unknown), with the broken file's message."""
    w = _wiki(tmp_path, {"tracker": TRACKER})
    write(w / INST / "x.md", "key: x\n")
    data = copilot("atlassian-searchJiraIssuesUsingJql", {"jql": "x"})
    assert outcome(guard_run, data, w) == "reader_tools"
    assert outcome(guard_run, claude("mcp__atlassian__searchJiraIssuesUsingJql", {"jql": "x"}), w) == "reader_tools"
    r = guard_run(data, str(w))
    assert "/instances/x.md' can't be used" in guard_verdict(r)[1]


@pytest.mark.parametrize("item,cp", [
    # Copilot's name is also tool list of server my-github, a GitHub server.
    pytest.param("mcp:my/github-list", "my-github-list", id="github-in-tool"),
    pytest.param("mcp:acme/github-enterprise-x", "acme-github-enterprise-x", id="github-in-tool-longer"),
])
def test_github_by_another_split(item, cp, tmp_path, guard_run):
    """A Copilot name one of whose server splits holds "github" opens no
    name, even when bound."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: " + item])})
    assert outcome(guard_run, copilot(cp, {}), w) == "known_tool"


def test_message_names_the_call(tmp_path, guard_run):
    """A refusal of a reclassified call names the tool as Copilot called it."""
    w = _wiki(tmp_path, {"tracker": TRACKER})
    r = guard_run(copilot("atlassian-executeRead", dict(DISPATCH, name="createJiraIssue")), str(w))
    msg = guard_verdict(r)[1]
    assert "mcp__atlassian__executeRead" in msg and "atlassian-executeRead" in msg, msg


@pytest.mark.parametrize("bound", [
    pytest.param(False, id="unread-only"),
    # A bound item renders the same Copilot name: still refused.
    pytest.param(True, id="unread-and-bound"),
])
def test_unread_item_name_refused(bound, tmp_path, guard_run):
    """The Copilot name of an mcp: tool in an item of a newer form is
    refused (fail closed), as the tool is in Claude."""
    insts = {"a": _inst("a", ["search: mcp:a-b/c @future"])}
    if bound:
        insts["b"] = _inst("b", ["read issue: mcp:a/b-c"])
    w = _wiki(tmp_path, insts)
    r = guard_run(copilot("a-b-c", {}), str(w))
    assert guard_verdict(r)[0] == "deny"
    assert "a form this copy of the wiki plugin can't read" in guard_verdict(r)[1]
    assert outcome(guard_run, claude("mcp__a-b__c", {}), w) == "reader_tools"


@pytest.mark.parametrize("split", [
    pytest.param(False, id="one-instance"),
    pytest.param(True, id="two-instances"),
])
def test_unread_freed_by_binding(split, tmp_path, guard_run):
    """A newer item's tool that another item binds: Claude lets it through
    (reader_tools), so Copilot does too."""
    items = ["search: mcp:atl/find @future", "read issue: mcp:atl/find"]
    insts = {"a": _inst("a", items[:1]), "b": _inst("b", items[1:])} if split else {"a": _inst("a", items)}
    w = _wiki(tmp_path, insts)
    assert outcome(guard_run, claude("mcp__atl__find", {}), w) == "allow"
    assert outcome(guard_run, copilot("atl-find", {}), w) == "allow"


@pytest.mark.parametrize("name,want", [
    pytest.param("ok", "allow", id="in-limit"),
    pytest.param("bad", "reader_tools", id="out-of-limit"),
])
def test_opened_name_checks_literal_too(name, want, tmp_path, guard_run):
    """A name an mcp: item opens is checked as every tool the bindings name
    under it, a limited literal included (mcp__a-b__c and mcp__a__b-c are
    both a-b-c in Copilot)."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: mcp__a-b__c name=ok", "read issue: mcp:a/b-c"])})
    assert outcome(guard_run, claude("mcp__a-b__c", {"name": name}), w) == want
    assert outcome(guard_run, copilot("a-b-c", {"name": name}), w) == want


# --- One Copilot name, two canonical names -------------------------------

def _inst(key, reader=(), deny=()):
    lines = "".join("  - %s\n" % i for i in reader)
    dl = "".join("  - %s\n" % i for i in deny)
    return ("---\nkey: %s\ntype: jira\nsite: example.atlassian.net\nstate:\n  - last_checked\n%s%s---\n"
            % (key, "reader:\n" + lines if reader else "", "reader_deny:\n" + dl if deny else ""))


def test_collision_both_bound(tmp_path, guard_run):
    """atlassian-rovo-probe is server atlassian's rovo-probe and server
    atlassian-rovo's probe: decide runs for each, any refusal refuses."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: mcp:atlassian/rovo-probe name=ok"]),
                         "b": _inst("b", ["read issue: mcp:atlassian-rovo/probe"])})
    assert outcome(guard_run, copilot("atlassian-rovo-probe", {"name": "ok"}), w) == "allow"
    assert outcome(guard_run, copilot("atlassian-rovo-probe", {"name": "other"}), w) == "reader_tools"
    assert outcome(guard_run, claude("mcp__atlassian-rovo__probe", {"name": "other"}), w) == "allow"


@pytest.mark.parametrize("deny", [
    pytest.param("mcp:atlassian/rovo-probe", id="mcp-item"),
    pytest.param("mcp__atlassian__rovo-probe", id="literal"),
    # A server rule: today's dashed prefix (atlassian-) still holds for
    # the Copilot name, stricter than Claude's exact server.
    pytest.param("mcp__atlassian", id="server-rule"),
])
def test_collision_bound_and_denied(deny, tmp_path, guard_run):
    """A bound item whose Copilot name a deny also has: the dashed name's
    denies hold first, so it is refused in Copilot for good (validation
    says to rename one server); Claude's own name still passes."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: mcp:atlassian-rovo/probe"], [deny])})
    assert outcome(guard_run, copilot("atlassian-rovo-probe", {}), w) == "source_denies"
    assert outcome(guard_run, claude("mcp__atlassian-rovo__probe", {}), w) == "allow"


@pytest.mark.e2e_only("a Copilot MCP name through hooks.json's guard line")
@pytest.mark.parametrize("ti,want", [
    pytest.param({"name": "getJiraIssue"}, "allow", id="in-limit"),
    pytest.param({"name": "createJiraIssue"}, "deny", id="out-of-limit"),
])
def test_launcher(ti, want, cw, guard_run):
    r = guard_run(copilot("atlassian-executeRead", dict(DISPATCH, **ti)), str(cw), launcher=True)
    assert guard_verdict(r)[0] == want
