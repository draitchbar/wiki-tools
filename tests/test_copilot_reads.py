"""Copilot's ad hoc read tools (plugins/wiki/sources/copilot-reads.md;
docs/guard.md): the data file's rows, read by the guard (copilot_reads,
copilot_read) and by sourcelib for wiki-check, fail closed per row; a
listed tool passes unbound in Copilot, checked as Claude's
mcp__<server>__<tool> (source denies, reader inputs, the GitHub
refusal); every other tool of a listed server stays refused. The Google
rows against the servers' public tools/list (tests/fixtures/google-mcp/
tools.json: names and readOnlyHint only, no account data). Work IQ, its
connector names and Copilot Browser: test_guard_copilot_names.py's
test_copilot_reads, unchanged."""

import json

import contract
import guard
import pytest
import sourcelib
from test_guard_copilot_names import ARCHIVE, _inst, _wiki, claude, copilot, outcome

from conftest import PLUGIN, TESTS, copytree, posix, write

FIXTURE = TESTS / "fixtures" / "google-mcp" / "tools.json"
READS = "sources/copilot-reads.md"
# Read tools left out (copilot-reads.md, "Rows": people's addresses,
# drafts, filters, others' free/busy, listings no source needs): never in a row.
LEFT_OUT = {
    "google_drive": {"get_file_permissions", "list_recent_files", "list_shared_drives", "get_shared_drive_metadata"},
    "google_gmail": {"list_drafts", "get_draft", "list_filters"},
    "google_calendar": {"search_events", "suggest_time"},
    "google_tasks": set(),
}
WORKIQ = ("ask", "fetch", "fetch_blob", "get_schema", "list_agents", "retrieve", "search_paths")


def _rows(plugin):
    """The guard's rows of plugin as {server: (sorted tools, connector)}."""
    contract._cache.clear()
    return {s: (sorted(t), c) for s, t, c in guard.copilot_reads(posix(plugin))}


def _sourcelib(plugin):
    contract._cache.clear()
    rows, bad = sourcelib.copilot_reads(posix(plugin))
    return {s: (sorted(t), c) for s, (t, c) in rows.items()}, bad


def _plugin(tmp_path, items):
    """A copy of the plugin's sources whose copilot-reads.md has items
    (None: no file)."""
    p = copytree(PLUGIN / "sources", tmp_path / "plugin" / "sources").parent
    f = p / READS
    if items is None:
        f.unlink()
    else:
        write(f, "---\nservers:\n%s---\n\n# Rows\n" % "".join("  - %s\n" % i for i in items))
    return p


def test_file_rows():
    """The shipped file: Work IQ with its connector prefix, Copilot
    Browser, the four Google servers; no row is broken."""
    rows = _rows(PLUGIN)
    assert rows["workiq"] == (sorted(WORKIQ), "github-copilot-connector-")
    assert rows["browser-use"] == (["list_browser", "list_tabs"], "")
    assert sorted(rows) == sorted(["workiq", "browser-use", *LEFT_OUT])
    assert _sourcelib(PLUGIN) == (rows, [])


def test_google_rows_equal_fixture():
    """Each Google row is its server's readOnlyHint-true tools minus the
    left-out ones; no row holds a tool whose hint is false or absent."""
    tools = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert sorted(tools) == sorted(LEFT_OUT)
    rows = _rows(PLUGIN)
    for server, hints in tools.items():
        reads = {t for t, ro in hints.items() if ro is True}
        assert LEFT_OUT[server] <= reads, server
        assert set(rows[server][0]) == reads - LEFT_OUT[server], server
        assert rows[server][1] == ""


# (items, the guard's rows, sourcelib's problems as substrings)
BROKEN = [
    pytest.param(["server=a tools=x,y", "server=b tools=Bad-Name", "server=c tools=z"],
                 {"a": (["x", "y"], ""), "c": (["z"], "")}, ["servers item 'server=b tools=Bad-Name' must be"],
                 id="bad-tool"),
    pytest.param(["server=a tools=x", "server=b", "tools=y", "server=c tools=z extra=1"],
                 {"a": (["x"], "")}, ["'server=b'", "'tools=y'", "'server=c tools=z extra=1'"], id="bad-shape"),
    pytest.param(["server=a tools=x", "server=a tools=y"], {"a": (["x"], "")},
                 ["server 'a' is listed again in 'server=a tools=y'"], id="server-twice"),
    pytest.param(["server=a tools=x connector=pre-<hex>-", "server=b tools=y connector=pre-<id>-",
                  "server=c tools=z connector=<hex>-"],
                 {"a": (["x"], "pre-")}, ["'server=b tools=y connector=pre-<id>-'", "'server=c tools=z connector=<hex>-'"],
                 id="bad-connector"),
    pytest.param(["server=A tools=x", "server=a_ tools=x", "server=a tools=x,", "server=a tools="],
                 {}, ["'server=A tools=x'", "'server=a_ tools=x'", "'server=a tools=x,'", "'server=a tools='"],
                 id="bad-names"),
    pytest.param([], {}, ["has no 'servers' list"], id="empty-list"),
    pytest.param(None, {}, ["has no 'servers' list"], id="no-file"),
]


@pytest.mark.parametrize("items,rows,problems", BROKEN)
def test_broken_rows(items, rows, problems, tmp_path):
    """A row that doesn't parse, or names a server again, opens nothing;
    the others still do. The guard and sourcelib read the file alike, and
    sourcelib names each broken row."""
    p = _plugin(tmp_path, items)
    assert _rows(p) == rows
    got, bad = _sourcelib(p)
    assert got == rows
    assert len(bad) == len(problems), bad
    for want, b in zip(problems, bad, strict=True):
        assert want in b and b.startswith("the plugin's sources/copilot-reads.md"), (want, b)


@pytest.fixture
def gw(tmp_path):
    """A wiki: one jira instance denying a listed Gmail tool, a filesystem
    instance (/home/u/Archive)."""
    return _wiki(tmp_path, {"a": _inst("a", deny=["mcp:google_gmail/get_message"]), "archive": ARCHIVE})


@pytest.mark.parametrize("cp,want", [
    pytest.param("google_gmail-get_thread", "allow", id="gmail-read"),
    pytest.param("google_drive-search_files", "allow", id="drive-read"),
    pytest.param("google_calendar-list_events", "allow", id="calendar-read"),
    pytest.param("google_tasks-get_task", "allow", id="tasks-read"),
    # A write tool, a left-out read tool, an unknown server of the same family.
    pytest.param("google_gmail-send_message", "known_tool", id="gmail-write"),
    pytest.param("google_gmail-list_drafts", "known_tool", id="gmail-left-out"),
    pytest.param("google_drive-get_file_permissions", "known_tool", id="drive-left-out"),
    pytest.param("google_drive-share_file", "known_tool", id="drive-write"),
    # O1 (#311): a server no source and no row names, in a wiki bound for
    # Copilot (this one binds no MCP tool), goes to Copilot's own policy.
    pytest.param("google_x-get_thread", "allow", id="unknown-server"),
    pytest.param("google_gmail-get_thread-x", "known_tool", id="longer-name"),
    # A bound instance's reader_deny holds on a listed tool.
    pytest.param("google_gmail-get_message", "source_denies", id="denied"),
    # Work IQ's connector prefix is Work IQ's alone.
    pytest.param("github-copilot-connector-0a1b2c3d-get_thread", "known_tool", id="connector-not-gmail"),
])
def test_google_reads(cp, want, gw, guard_run):
    assert outcome(guard_run, copilot(cp, {}), gw) == want


def test_google_reads_outside_wiki(tmp_path, guard_run):
    """Outside a wiki, as Work IQ's, a listed tool still passes."""
    assert outcome(guard_run, copilot("google_gmail-get_thread", {}), tmp_path) == "allow"


def test_claude_denies_listed_tool(gw, guard_run):
    """In Claude the listed tool is Claude's own name; the deny holds there."""
    assert outcome(guard_run, claude("mcp__google_gmail__get_message", {}), gw) == "source_denies"
    assert outcome(guard_run, claude("mcp__google_gmail__get_thread", {}), gw) == "allow"


@pytest.mark.parametrize("ti,want", [
    pytest.param({"threadId": "made-up-thread"}, "allow", id="plain"),
    pytest.param({"query": "in:inbox", "pageToken": ".claude/sources/instances/a.md"}, "reader_inputs",
                 id="claude-sources"),
    pytest.param({"query": "/home/u/wikis/mywiki/.claude/sources/x"}, "reader_inputs", id="claude-sources-abs"),
    pytest.param({"query": "/home/u/Archive/2026"}, "reader_inputs", id="source-root"),
])
@pytest.mark.parametrize("name", [
    pytest.param("copilot", id="copilot"),
    pytest.param("claude", id="claude"),
])
def test_reader_inputs_listed(name, ti, want, gw, guard_run):
    """reader_inputs checks the data file's tools as it checks bound ones,
    under Copilot's name and Claude's (a tightening in Claude, where an
    unbound tool's inputs went unchecked)."""
    data = copilot("google_gmail-search_threads", ti) if name == "copilot" else \
        claude("mcp__google_gmail__search_threads", ti)
    assert outcome(guard_run, data, gw) == want


def test_reader_inputs_workiq(gw, guard_run):
    """Work IQ's listed tools too, also under the connector's name."""
    ti = {"query": ".claude/sources"}
    assert outcome(guard_run, copilot("workiq-search_paths", ti), gw) == "reader_inputs"
    assert outcome(guard_run, copilot("github-copilot-connector-0a1b2c3d-search_paths", ti), gw) == "reader_inputs"


def test_reader_inputs_unlisted_claude(gw, guard_run):
    """A tool no row lists and no item binds is still not checked in
    Claude (its prompt stands)."""
    ti = {"query": ".claude/sources"}
    assert outcome(guard_run, claude("mcp__google_gmail__list_drafts", ti), gw) == "allow"


@pytest.mark.parametrize("cp,want", [
    # The broken Gmail row opens nothing; the other rows still pass.
    pytest.param("google_gmail-get_thread", "known_tool", id="broken-row-refused"),
    pytest.param("google_drive-search_files", "allow", id="other-row-passes"),
    pytest.param("workiq-fetch", "allow", id="workiq-passes"),
    pytest.param("github-copilot-connector-0a1b2c3d-fetch", "allow", id="connector-passes"),
    # A server listed again: the first row stands, the second opens nothing.
    pytest.param("google_tasks-get_task", "allow", id="first-row-stands"),
    pytest.param("google_tasks-create_task", "known_tool", id="second-row-refused"),
    # A row whose server holds "github": the GitHub refusal stays the guard's.
    pytest.param("my_github-list_repos", "no_push", id="github-row"),
    # A connector prefix of another row, checked as that row's server.
    pytest.param("acme-connector-ff00-get_page", "allow", id="other-connector"),
    pytest.param("acme-connector-FF00-get_page", "known_tool", id="other-connector-not-hex"),
])
def test_placed_rows(cp, want, tmp_path, gw, guard_run, monkeypatch):
    """The guard with a plugin whose data file has a broken row: only that
    row's reads are refused, and the wiki isn't broken (a page write and
    a shell call still pass)."""
    items = ["server=workiq tools=%s connector=github-copilot-connector-<hex>-" % ",".join(WORKIQ),
             "server=google_drive tools=search_files", "server=google_gmail tools=get_thread,",
             "server=google_tasks tools=get_task", "server=google_tasks tools=create_task",
             "server=my_github tools=list_repos", "server=acme tools=get_page connector=acme-connector-<hex>-"]
    monkeypatch.setattr(contract, "PLUGIN", posix(_plugin(tmp_path, items)))
    assert outcome(guard_run, copilot(cp, {}), gw) == want
    assert outcome(guard_run, claude("Write", {"file_path": posix(gw / "wiki/x.md"), "content": "x"}), gw) == "allow"
    assert outcome(guard_run, claude("Bash", {"command": "git status"}), gw) == "allow"


def test_no_file(tmp_path, gw, guard_run, monkeypatch):
    """Without the data file no Copilot read tool is opened; the wiki works.
    A tool of a server a source still names (google_gmail, denied here) is
    refused; the others are other servers' now, which go to Copilot's own
    policy in a wiki bound for Copilot (O1, #311)."""
    monkeypatch.setattr(contract, "PLUGIN", posix(_plugin(tmp_path, None)))
    assert outcome(guard_run, copilot("google_gmail-get_thread", {}), gw) == "known_tool"
    for cp in ("workiq-fetch", "browser-use-list_tabs"):
        assert outcome(guard_run, copilot(cp, {}), gw) == "allow", cp
    assert outcome(guard_run, claude("Bash", {"command": "git status"}), gw) == "allow"
