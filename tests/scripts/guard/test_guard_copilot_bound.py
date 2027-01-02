"""O1 (#311, docs/adr.md, 3 and 11): Copilot MCP names of other servers in
a wiki bound for Copilot.

An unopened Copilot MCP name <server>-<tool> is refused while a source
file can't be used, when its server is a known one (a Copilot-supplied
server of a binding, a denied server, a sources/copilot-reads.md row's)
and while the wiki isn't bound for Copilot (Sources.copilot_bound: in
every access: tools instance each operation bound with an MCP tool, but
for one its contract lists as optional, has an
@copilot item or a plain mcp: item of a server its copilot_names marker
lists). Any other passes to Copilot's own policy, as an unbound mcp__
tool goes to Claude's. The cases named in the plan's section 4 are the
ids below (pass-copilot-other-server, block-copilot-unknown-broken, the
prefix case); block-copilot-github-mcp-server is a JSON fixture
(tests/fixtures/guard), whose guard wiki isn't bound for Copilot, so the
bound cases need a wiki of their own. Made-up servers only (docs/adr.md,
6); in-process."""

import pytest
from wikiplugin.guard import copilot as guard_copilot

from conftest import guard_verdict, posix, write
from test_guard_copilot_names import _inst, _wiki, claude, copilot, deciding, outcome

# Bound for Copilot: search by an @copilot item, read issue by a plain item
# of a listed server (copilot_names), find project by a Claude literal and
# a plain item of that listed server; list comments by a shell rule (no
# MCP tool, so it needs no Copilot item); a denied write tool of a third
# server.
BOUND = """---
key: tracker
type: jira
site: example.atlassian.net
copilot_names: atl
state:
  - last_checked
reader:
  - search: mcp:google/search_issues @copilot
  - read issue: mcp:atl/getIssue
  - find project: mcp__claude_ai_Atl__listProjects
  - find project: mcp:atl/listProjects
  - list comments: Bash(ex-jira comments *)
reader_deny:
  - mcp:deny_srv/write_issue
  - mcp:atl/deleteIssue
---
"""


@pytest.fixture(scope="module")
def bw(tmp_path_factory):
    """The wiki bound for Copilot, read only."""
    return _wiki(tmp_path_factory.mktemp("bw"), {"tracker": BOUND})


@pytest.mark.parametrize("cp,want", [
    # O1: a server no source and no row names goes to Copilot's policy.
    pytest.param("acme-get_page", "allow", id="pass-copilot-other-server"),
    pytest.param("acme-delete_page", "allow", id="other-server-write"),
    # A Claude literal's server is Claude's key, never a Copilot name:
    # it makes no server known.
    pytest.param("claude_ai_Atl-listProjects", "allow", id="literal-server"),
    # The bound tools still pass, checked as Claude's call.
    pytest.param("google-search_issues", "allow", id="bound-copilot-item"),
    pytest.param("atl-getIssue", "allow", id="bound-marked-item"),
    # A known server's unbound tools stay refused: an @copilot item's
    # server, a marked plain item's, a denied server's.
    pytest.param("google-delete_issue", "known_tool", id="copilot-server-unbound"),
    pytest.param("atl-editIssue", "known_tool", id="marked-server-unbound"),
    pytest.param("deny_srv-read_issue", "known_tool", id="denied-server"),
    pytest.param("atl-deleteIssue", "source_denies", id="denied-tool"),
    # A copilot-reads.md row's server and its connector prefix.
    pytest.param("workiq-do_action", "known_tool", id="row-server"),
    pytest.param("google_gmail-send_message", "known_tool", id="row-server-google"),
    # The prefix case: server google also covers google-x-... (server
    # google-x, or google's x-get_thread): refused, fails closed. An
    # underscore is no such prefix.
    pytest.param("google-x-get_thread", "known_tool", id="prefix-google"),
    pytest.param("google_x-get_thread", "allow", id="prefix-not-underscore"),
    # A name holding github: the GitHub refusal, bound for Copilot or not.
    pytest.param("github-create_pull_request", "known_tool", id="github-server"),
    pytest.param("acme_github-list", "known_tool", id="github-in-name"),
])
def test_bound_wiki(cp, want, bw, guard_run):
    assert outcome(guard_run, copilot(cp, {}), bw) == want


def test_known_server_message(bw, guard_run):
    """A known server's refusal names the server."""
    reason = guard_verdict(guard_run(copilot("atl-editIssue", {}), str(bw)))[1]
    assert reason.endswith("names it exactly; a source, that file or the wiki's settings name its server, atl."), reason


def test_github_message(bw, guard_run):
    reason = guard_verdict(guard_run(copilot("github-create_pull_request", {}), str(bw)))[1]
    assert "is a GitHub tool" in reason, reason


def test_claude_names_unchanged(bw, guard_run):
    """Claude's names are untouched: an unbound tool of any server passes
    to Claude's settings, a denied one is refused."""
    assert outcome(guard_run, claude("mcp__acme__get_page", {}), bw) == "allow"
    assert outcome(guard_run, claude("mcp__google__delete_issue", {}), bw) == "allow"
    assert outcome(guard_run, claude("mcp__deny_srv__write_issue", {}), bw) == "source_denies"


def test_unknown_broken(tmp_path, guard_run):
    """block-copilot-unknown-broken: in a wiki bound for Copilot, a broken
    source file refuses every unopened dashed name, with the file named;
    an undashed unknown tool still passes."""
    w = _wiki(tmp_path, {"tracker": BOUND})
    write(w / ".claude/sources/instances/x.md", "key: x\n")
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "known_tool"
    reason = guard_verdict(guard_run(copilot("acme-get_page", {}), str(w)))[1]
    assert "tool 'acme-get_page' is refused (fail closed): source file '" in reason, reason
    assert "/instances/x.md' can't be used" in reason, reason
    assert outcome(guard_run, copilot("web_fetch", {"url": "https://example.com"}), w) == "allow"


def test_outside_wiki_root(tmp_path, monkeypatch):
    """Outside a wiki root (no project folder, the cwd no git repo), a
    dashed name passes; one holding github is still refused."""
    from wikiplugin.guard import guard, hookjson

    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    for tool, want in (("acme-get_page", None), ("github-list", "known_tool")):
        data = copilot(tool, {}).replace("/home/u/wikis/mywiki", posix(tmp_path))
        call = hookjson.parse(data.encode("utf-8"))
        ctx = guard.Context(call)
        assert ctx.wiki_root == ""
        check = guard.decide(call, ctx)[0]
        assert (check.__name__ if check else None) == want, tool


# Not bound for Copilot: the instance and the operation that leave it so.
UNBOUND = [
    pytest.param(["search: mcp:atl/search"], "", id="plain-unlisted"),
    pytest.param(["search: mcp__claude_ai_Atl__search"], "", id="literal-only"),
    pytest.param(["search: mcp:atl/search @future"], "", id="newer-form-only"),
    # Per operation: one operation bound for Copilot isn't enough.
    pytest.param(["search: mcp:cp/search @copilot", "read issue: mcp:atl/getIssue"], "", id="one-op-unbound"),
    # The marker lists another server than the item's.
    pytest.param(["search: mcp:cp/search @copilot", "read issue: mcp:atl/getIssue"], "cp", id="marker-other"),
    # Added, not yet bound (no reader, no reader_deny): its server's write
    # tools must not reach Copilot's prompt before bind-reader installs the
    # binding (ADR 11, install first).
    pytest.param([], "", id="not-bound-yet"),
]


@pytest.mark.parametrize("reader,marker", UNBOUND)
def test_not_bound(reader, marker, tmp_path, guard_run):
    """While an access: tools instance isn't bound for Copilot, every
    unopened dashed name is refused, as before O1, naming the instance."""
    text = _inst("a", reader)
    if marker:
        text = text.replace("type: jira\n", "type: jira\ncopilot_names: %s\n" % marker)
    w = _wiki(tmp_path, {"a": text})
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "known_tool"
    reason = guard_verdict(guard_run(copilot("acme-get_page", {}), str(w)))[1]
    assert reason.endswith("other servers' tools too, until every source is bound for Copilot: a isn't "
                           "(/wiki:bind-reader a, in Copilot)."), reason


@pytest.mark.parametrize("reader,deny,marker", [
    pytest.param(["search: mcp:cp/search @copilot"], [], "", id="copilot-item"),
    pytest.param(["search: mcp:atl/search"], [], "atl", id="marked-plain"),
    pytest.param(["search: mcp__claude_ai_Atl__search", "search: mcp:atl/search"], [], "atl",
                 id="literal-and-marked"),
    # No MCP tool bound: the shell items need no Copilot item; MCP items
    # only in reader_deny don't make an instance MCP-bound.
    pytest.param(["search: Bash(ex-jira search *)"], ["mcp__claude_ai_Atl__write"], "", id="shell-only"),
    pytest.param([], ["mcp:atl/write"], "", id="deny-only"),
    # An optional operation bound in Claude only (ms-teams' show scope,
    # which Work IQ lacks) needs no Copilot item.
    pytest.param(["search: mcp:cp/search @copilot", "count: mcp__claude_ai_Atl__count"], [], "",
                 id="optional-claude-only"),
])
def test_bound(reader, deny, marker, tmp_path, guard_run):
    """A wiki bound for Copilot: another server's tool passes."""
    text = _inst("a", reader, deny)
    if marker:
        text = text.replace("type: jira\n", "type: jira\ncopilot_names: %s\n" % marker)
    w = _wiki(tmp_path, {"a": text, "b": BOUND.replace("key: tracker", "key: b")})
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "allow"


def test_no_tools_instance(tmp_path, guard_run):
    """A wiki whose sources bind no MCP tool is bound for Copilot."""
    w = _wiki(tmp_path, {})
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "allow"


def test_two_instances_one_unbound(tmp_path, guard_run):
    """One instance not bound for Copilot keeps the whole wiki closed."""
    w = _wiki(tmp_path, {"b": BOUND.replace("key: tracker", "key: b"),
                         "c": _inst("c", ["search: mcp__claude_ai_Atl__search"])})
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "known_tool"


@pytest.mark.parametrize("reader,marker,want", [
    # Not bound yet: its server's tools stay closed in Copilot (ADR 11, install first).
    pytest.param([], "", (False, set()), id="no-reader"),
    pytest.param(["search: mcp:cp/s @copilot", "read issue: mcp:atl/r", "read issue: mcp:atl/q"], "atl",
                 (True, {"cp", "atl"}), id="both-forms"),
    # An unlisted plain item supplies nothing, but its server is known:
    # its Copilot name is opened, so its other tools must stay closed (M1).
    pytest.param(["search: mcp:cp/s @copilot", "read issue: mcp:atl/r"], "", (False, {"cp", "atl"}), id="unlisted"),
    pytest.param(["search: mcp:cp/s @copilot", "read issue: mcp:atl/r"], "atl,cp", (True, {"cp", "atl"}),
                 id="listed-twice-over"),
    pytest.param(["search: mcp:cp/s @copilot", "search: mcp__x__s"], "", (True, {"cp"}), id="alternative"),
    pytest.param(["search: mcp:cp/s @copilot", "search: Bash(x *)", "read issue: Bash(y *)"], "", (True, {"cp"}),
                 id="shell-op"),
    pytest.param(["search: mcp:cp/s @copilot", "read issue: mcp:fut/r @future"], "", (False, {"cp"}),
                 id="newer"),
    pytest.param(["search: mcp:cp/s @copilot", "read issue: 'mcp:atl/r'"], "atl", (True, {"cp"}),
                 id="unparsed-skipped"),
    # An optional operation (jira's count) Copilot's reader lacks needs no
    # Copilot item; a recommended or required one does.
    pytest.param(["search: mcp:cp/s @copilot", "count: mcp__claude_ai_Atl__count"], "", (True, {"cp"}),
                 id="optional-claude-only"),
    pytest.param(["search: mcp:cp/s @copilot", "find project: mcp__claude_ai_Atl__listProjects"], "",
                 (False, {"cp"}), id="recommended-claude-only"),
])
def test_instance_servers(reader, marker, want, tmp_path):
    """guard_copilot.instance_servers, the per-operation rule and the
    servers it supplies; wiki-check calls it too."""
    from wikiplugin.guard import contract

    contract._cache.clear()
    text = _inst("a", reader)
    if marker:
        text = text.replace("type: jira\n", "type: jira\ncopilot_names: %s\n" % marker)
    f = tmp_path / "a.md"
    write(f, text)
    assert guard_copilot.instance_servers(posix(f), contract.contract(posix(tmp_path), "jira")) == want


@pytest.mark.parametrize("levels", [("optional", "required"), ("required", "optional")])
def test_instance_servers_operation_twice(levels, tmp_path):
    """An operation the contract lists twice needs no Copilot item when
    either item says optional, whatever their order."""
    f, c = tmp_path / "a.md", tmp_path / "SOURCE.md"
    write(f, _inst("a", ["search: mcp:cp/s @copilot", "count: mcp__claude_ai_Atl__count"]))
    write(c, "---\noperations:\n  - search (required)\n%s---\n" % "".join("  - count (%s)\n" % v for v in levels))
    assert guard_copilot.instance_servers(posix(f), posix(c)) == (True, {"cp"})


def test_deciding_matches_main(bw):
    """decide and main agree on a pass (outcome checks it per case); a
    sanity check that the bound wiki has no broken file."""
    assert deciding(copilot("acme-get_page", {}), bw) == ""


# --- review fixes: each only closes ------------------------------------------

def test_plain_unlisted_server_known(tmp_path, guard_run):
    """M1: a plain mcp: item of a server the marker doesn't list opens its
    Copilot name, so its server is known and its other tools stay refused,
    in a wiki bound for Copilot through another item."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: mcp:notes/search", "search: mcp:cp/search @copilot"])})
    assert outcome(guard_run, copilot("notes-search", {}), w) == "allow"
    assert outcome(guard_run, copilot("notes-delete_page", {}), w) == "known_tool"
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "allow"


@pytest.mark.parametrize("item", [
    pytest.param("read issue: mcpx:atl/r", id="other-form"),
    pytest.param("read issue: future:thing", id="no-mcp-name"),
    pytest.param("read issue: mcp:atl/r @future", id="newer-marker"),
])
def test_newer_item_not_supplied(item, tmp_path, guard_run):
    """m2: an item of a newer form makes its operation not Copilot-supplied,
    whatever its text, so the wiki isn't bound for Copilot."""
    w = _wiki(tmp_path, {"a": _inst("a", ["search: mcp:cp/search @copilot", item])})
    assert outcome(guard_run, copilot("acme-get_page", {}), w) == "known_tool"


@pytest.mark.parametrize("cp", ["CP-delete", "Cp-delete", "GOOGLE-delete_issue", "Workiq-do_action"])
def test_known_server_case(cp, tmp_path, guard_run):
    """m3: the known-server match ignores case. (A folder per case from
    tmp_path: names differing only in case collide on Windows.)"""
    w = _wiki(tmp_path, {"tracker": BOUND, "c": _inst("c", ["search: mcp:cp/search @copilot"])})
    assert outcome(guard_run, copilot(cp, {}), w) == "known_tool"


def _reads_plugin(tmp_path, monkeypatch, text):
    """The plugin with copilot-reads.md replaced by text (None: removed)."""
    from wikiplugin.guard import contract

    from test_copilot_reads import _plugin

    p = _plugin(tmp_path, [])
    f = p / "sources/copilot-reads.md"
    if text is None:
        f.unlink()
    else:
        write(f, text)
    monkeypatch.setattr(contract, "PLUGIN", posix(p))


@pytest.mark.parametrize("rows,refused,passed", [
    # A row that doesn't parse opens nothing, but its server stays known.
    pytest.param(["server=workiq tools=Fetch"], ["workiq-delete_item", "workiq-fetch"], ["acme-get_page"],
                 id="bad-tools"),
    pytest.param(["server=workiq tools=fetch extra=1", "server=google_drive tools=search_files"],
                 ["workiq-delete_item", "google_drive-share_file"], ["google_drive-search_files", "acme-get_page"],
                 id="bad-tail"),
    # The server match ignores case, so a row's key does too.
    pytest.param(["server=Workiq tools=fetch"], ["workiq-delete_item", "WORKIQ-fetch"], ["acme-get_page"],
                 id="upper-server"),
    # Not a well-formed server=<key> prefix: nothing to know.
    pytest.param(["server=Bad_ tools=x", "server=google_drive tools=search_files"],
                 ["google_drive-share_file"], ["bad_-x", "acme-get_page"], id="bad-server"),
])
def test_bad_row_server_known(rows, refused, passed, tmp_path, bw, guard_run, monkeypatch):
    """m1: a copilot-reads.md row that doesn't parse still makes its server
    known when it starts with a well-formed server=<key>."""
    _reads_plugin(tmp_path, monkeypatch, "---\nservers:\n%s---\n" % "".join("  - %s\n" % r for r in rows))
    for cp in refused:
        assert outcome(guard_run, copilot(cp, {}), bw) == "known_tool", cp
    for cp in passed:
        assert outcome(guard_run, copilot(cp, {}), bw) == "allow", cp


@pytest.mark.parametrize("text", [
    pytest.param(None, id="missing"),
    pytest.param("# no frontmatter\n", id="no-frontmatter"),
    pytest.param("---\nservers:\n---\n", id="empty-list"),
])
def test_reads_file_unreadable(text, tmp_path, bw, guard_run, monkeypatch):
    """m1: while copilot-reads.md or its list can't be read, every unopened
    dashed name is refused, naming the file; a bound name still passes."""
    _reads_plugin(tmp_path, monkeypatch, text)
    assert outcome(guard_run, copilot("acme-get_page", {}), bw) == "known_tool"
    reason = guard_verdict(guard_run(copilot("acme-get_page", {}), str(bw)))[1]
    assert "sources/copilot-reads.md has no readable 'servers' list" in reason, reason
    assert outcome(guard_run, copilot("google-search_issues", {}), bw) == "allow"
