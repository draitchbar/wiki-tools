"""The Jira contract's reader selection and probe (J3, docs/adr.md, 11, 12;
plugins/wiki/sources/jira/SOURCE.md): `probe: site access, search`
validates; the existing literal-only Claude binding and the tracker shape
keep working; a both-client instance (the connector's literals plus Rovo
v2's `mcp:` items and denies) selects the right names in each client.
In-process (docs/adr.md, 6); made-up sites and server keys."""

import pytest
from wikiplugin.guard import contract
from wikiplugin.sources import reader_checks, readers

from conftest import PLUGIN, TESTS, copytree, git, posix, write
from test_guard_copilot_names import INST, copilot, deciding

JIRA = posix(PLUGIN / "sources" / "jira" / "SOURCE.md")
LIT = "mcp__claude_ai_Atlassian_MCP__"
TOOLS = {"site access": "getAccessibleAtlassianResources", "search": "searchJiraIssuesUsingJql",
         "read issue": "getJiraIssue", "list comments": "listJiraIssueComments"}
V2_DENY = ("executeWrite", "executeDestructive", "addGraphContext", "addOrEditJiraIssueComment",
           "createConfluenceContent", "createJiraIssue", "editJiraIssue", "transitionJiraIssue",
           "updateConfluenceContent")
LOCAL = readers.Session("claude-local", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")


def lst(key, items):
    return "%s:\n%s" % (key, "".join("  - %s\n" % i for i in items))


def instance(key, reader, deny):
    return ("---\nkey: %s\ntype: jira\nsite: example.atlassian.net\nscopes:\n  - s | project = ABC\nstate:\n"
            "  - last_checked\n  - cursor\n  - scopes\n%s%s---\n" % (key, lst("reader", reader), lst("reader_deny", deny)))


def literals(ops):
    return ["%s: %s%s" % (op, LIT, TOOLS[op]) for op in ops]


def mcp(server, ops, mark=" @copilot"):
    return ["%s: mcp:%s/%s%s" % (op, server, TOOLS[op], mark) for op in ops]


def dispatch(server, mark=" @copilot"):
    return ["find project: mcp:%s/executeRead name=listJiraProjects%s" % (server, mark),
            "list remote links: mcp:%s/executeRead name=listJiraIssueRemoteIssueLinks%s" % (server, mark)]


@pytest.fixture
def wiki(tmp_path):
    """mk({key: text}): a git wiki with these Jira instances."""
    def mk(files):
        w = tmp_path / "jw"
        git(tmp_path, "init", "-q", "jw")
        write(w / "CLAUDE.md", "# W\n")
        for k, text in files.items():
            write(w / ".claude/sources/instances" / (k + ".md"), text)
        return posix(w)
    return mk


def select(w, key, sess, present):
    contract._cache.clear()
    f = "%s/%s.md" % (contract.instance_dir(w), key)
    c = contract.contract(w, "jira", posix(PLUGIN))
    return readers.select(w, posix(PLUGIN), f, c, sess, set(present))


def errors(w, key):
    contract._cache.clear()
    return reader_checks.instance_errors(w, key, posix(PLUGIN))


def test_probe_validates():
    assert reader_checks.contract_errors(JIRA) == []
    assert readers.probe_ops(JIRA) == ["site access", "search"]


def test_literal_only_claude_shape(wiki):
    """An existing instance binding only the required operations stays
    valid and probes with search (no migration)."""
    req = ["search", "read issue", "list comments"]
    w = wiki({"tracker": instance("tracker", literals(req), [LIT + "executeWrite", LIT + "executeDestructive"])})
    assert errors(w, "tracker") == []
    sel = select(w, "tracker", LOCAL, [LIT + TOOLS[o] for o in req])
    assert sel.out is None and sel.probe == ("search", LIT + "searchJiraIssuesUsingJql")
    assert readers.select_lines(sel)[-1] == "Probe: search: " + LIT + "searchJiraIssuesUsingJql"


def test_tracker_shape_probes_site_access(wiki):
    """All operations bound (the guard-wiki shape): the probe is site access."""
    reader = [*literals(TOOLS), "find project: %sexecuteRead name=listJiraProjects" % LIT]
    w = wiki({"tracker": instance("tracker", reader, [LIT + "executeWrite"])})
    sel = select(w, "tracker", LOCAL, [LIT + t for t in (*TOOLS.values(), "executeRead")])
    assert sel.probe == ("site access", LIT + "getAccessibleAtlassianResources")
    assert ("find project", LIT + "executeRead name=listJiraProjects") in sel.picked


def both_client(server="atlassian-rovo"):
    reader = [*literals(TOOLS), "find project: %sexecuteRead name=listJiraProjects" % LIT,
              *mcp(server, TOOLS), *dispatch(server)]
    deny = [LIT + "executeWrite", LIT + "executeDestructive", LIT + "showConfluenceEditor",
            *("mcp:%s/%s @copilot" % (server, t) for t in V2_DENY)]
    return instance("tracker", reader, deny)


def test_both_client_instance(wiki):
    """Literals plus Rovo v2 alternatives: valid, no collision; Copilot
    picks the dashed names (the limit carried), Claude the literals."""
    w = wiki({"tracker": both_client()})
    assert errors(w, "tracker") == []
    names = ["atlassian-rovo-" + t for t in (*TOOLS.values(), "executeRead")]
    sel = select(w, "tracker", COPILOT, names)
    assert sel.out is None and sel.probe == ("site access", "atlassian-rovo-getAccessibleAtlassianResources")
    assert ("find project", "atlassian-rovo-executeRead name=listJiraProjects") in sel.picked
    assert ("search", "atlassian-rovo-searchJiraIssuesUsingJql") in sel.picked
    sel = select(w, "tracker", LOCAL, [LIT + t for t in TOOLS.values()])
    assert sel.out is None and sel.probe == ("site access", LIT + "getAccessibleAtlassianResources")
    # Copilot with only the connector's names: the literals are not usable there.
    assert select(w, "tracker", COPILOT, [LIT + t for t in TOOLS.values()]).out is not None


def test_same_server_both_clients(wiki):
    """The same server in both clients: `mcp:` items with no marker and
    the v2 denies are valid, with no collision."""
    deny = ["mcp:atlassian/%s" % t for t in V2_DENY]
    w = wiki({"tracker": instance("tracker", [*mcp("atlassian", TOOLS, ""), *dispatch("atlassian", "")], deny)})
    assert errors(w, "tracker") == []
    assert select(w, "tracker", COPILOT, ["atlassian-" + t for t in TOOLS.values()]).probe == (
        "site access", "atlassian-getAccessibleAtlassianResources")
    assert select(w, "tracker", LOCAL, ["mcp__atlassian__" + t for t in TOOLS.values()]).probe == (
        "site access", "mcp__atlassian__getAccessibleAtlassianResources")


def test_bind_names_per_client():
    text = (PLUGIN / "sources" / "jira" / "SOURCE.md").read_text(encoding="utf-8")
    bind = text.split("\n## Bind\n")[1].split("\n## Check\n")[0]
    check = text.split("\n## Check\n")[1].split("\n## ")[0]
    for need in ("/v2/mcp", "mcp:<server>/<tool> @copilot", "showConfluenceEditor", "createJiraIssue", "view: full",
                 "mcp__claude_ai_Atlassian_MCP__executeRead name=listJiraProjects",
                 "mcp:<server>/executeRead name=listJiraProjects @copilot", "no trailing `_`", "`discover`"):
        assert need in bind, need
    v2 = next(ln for ln in bind.splitlines() if ln.startswith("Writes, for `reader_deny`")).split("v2's, written")[1]
    v2 = v2.split("**Copilot deny call**")[0]
    for tool in V2_DENY:
        assert "`%s`" % tool in v2, tool
    assert check.startswith("1. **Reader.** If the instance has no `reader` list")
    assert "{wiki} sources select <key>" in check
    assert "{plugin}/skills/ingest/reader-selection.md" in text
    fetch = text.split("\n## Fetch\n")[1].split("\n## ")[0]
    assert "`fields seen" in bind and "`fields seen`" in fetch  # Bind records them, Fetch reads them


def test_guard_refuses_copilot_deny_call(tmp_path):
    """The Copilot deny call of bind-reader: the guard refuses the denied
    v2 write under its Copilot name, with empty arguments."""
    w = wiki_dir(tmp_path)
    write(w / ".claude/sources/instances/tracker.md", both_client())
    data = copilot("atlassian-rovo-executeWrite", {})
    assert deciding(data, w) == "source_denies"


def wiki_dir(tmp_path):
    """The guard-wiki with no instances, a copy."""
    import shutil
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    shutil.rmtree(w / INST)
    return w
