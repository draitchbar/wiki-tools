"""A contract's limited_tools (docs/adr.md, 33): contract.limited_entry
and limited_pairs, their validation (validation.py) and the guard's refusal
(guard.reader_tools, Sources.limited).

The wiki is a copy of tests/guard-wiki plus a made-up local type, depot,
whose contract limits the made-up tool mcp__depot-host__attach to the
repository its instance names, access read. Every case runs in-process
(docs/adr.md, 6).
"""

import pytest
from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib, validation

from conftest import PLUGIN_P, TESTS, copytree, posix, write
from test_guard_denies import bash, check_case, decide, mcp

TOOL = "mcp__depot-host__attach"
ITEM = TOOL + " owner/repo={repo} access=read"
TYPE = ".claude/sources/types/depot/SOURCE.md"
INST = ".claude/sources/instances/%s.md"
TRACKER = "mcp__claude_ai_Atlassian_MCP__executeRead"

CONTRACT = """---
type: depot
title: Depot (local test type)
access: mcp
platforms:
  - linux
  - windows
parameters:
  - repo (required): owner/name
state:
  - last_checked: date
cite_prefix: Depot
read_tools:
bookkeeping_tools:
forbidden_tools:
limited_tools:
%sguard_words:
scripts:
---

# Source type: Depot

## Check
## List new
## Fetch
## Mark ingested
## Cite
## Resolve citation
## Caveats
"""

ONLY = ("%s may be called here only with %%s (the limited_tools in the contract of %%s). Give each of these "
        "inputs that value; the guard refuses any other call of it." % TOOL)


def _instance(key, repo="acme/notes"):
    """repo: a value, None for no line, or a list for `- item` lines."""
    line = "" if repo is None else "repo: %s\n" % repo if isinstance(repo, str) else "repo:\n" + "".join(
        "  - %s\n" % r for r in repo)
    return "---\nkey: %s\ntype: depot\n%sstate:\n  - last_checked\n---\n" % (key, line)


def _wiki(tmp_path, instances=(("shelf", "acme/notes"),), items=(ITEM,), contract_text=None):
    w = copytree(TESTS / "guard-wiki", tmp_path / "lw")
    write(w / TYPE, contract_text or CONTRACT % "".join("  - %s\n" % i for i in items))
    for key, repo in instances:
        write(w / (INST % key), _instance(key, repo))
    return w


@pytest.fixture(scope="module")
def lw(tmp_path_factory):
    """One instance, shelf, of acme/notes: for the cases that only read it."""
    return _wiki(tmp_path_factory.mktemp("lw"))


def attach(**ti):
    return mcp(TOOL, **ti)


@pytest.mark.parametrize("ti,shown", [
    pytest.param(dict(owner="acme", repo="notes", access="read"), None, id="limited/right-values"),
    pytest.param(dict(owner="Acme", repo="NOTES", access="read"), None, id="limited/mixed-case"),
    pytest.param(dict(owner="acme", repo="notes", access="read", note=".claude/settings.json"), None,
                 id="limited/input-not-named"),
    pytest.param(dict(owner="acme", repo="other", access="read"), True, id="limited/other-repository"),
    pytest.param(dict(owner="other", repo="notes", access="read"), True, id="limited/other-owner"),
    pytest.param(dict(owner="acme", repo="notes", access="push"), True, id="limited/other-access"),
    pytest.param(dict(owner="acme", repo="notes", access="READ"), True, id="limited/literal-is-exact"),
    pytest.param(dict(owner="acme", repo="notes"), True, id="limited/missing-access"),
    pytest.param(dict(owner="acme", access="read"), True, id="limited/missing-repository"),
    pytest.param(dict(owner="acme", repo="notes", access=["read"]), True, id="limited/non-string-access"),
    pytest.param(dict(owner="acme", repo=["notes"], access="read"), True, id="limited/non-string-repository"),
    pytest.param(dict(owner="acme/notes", access="read"), True, id="limited/unsplit-value"),
    pytest.param({}, True, id="limited/no-inputs"),
])
def test_values(ti, shown, lw, guard_run):
    """Every pair of the entry must match: a parameter's value without
    regard to case, a literal exactly; a missing or non-string input and
    any other value are refused. An input the entry doesn't name is not
    checked, and not read as a path (the tool is not a bound reader tool)."""
    check_case(guard_run, attach(**ti), lw, "reader_tools" if shown else "allow")
    if shown:
        assert decide(attach(**ti), str(lw))[1] == ONLY % ("owner=acme repo=notes access=read", "shelf")


def test_two_instances(tmp_path, guard_run):
    """Each instance gives its own entry; any one entry may match, whole."""
    w = _wiki(tmp_path, instances=(("shelf", "acme/notes"), ("attic", "Beta/tools")))
    for owner, repo in (("acme", "notes"), ("beta", "tools")):
        check_case(guard_run, attach(owner=owner, repo=repo, access="read"), w, "allow")
    mixed = attach(owner="acme", repo="tools", access="read")
    check_case(guard_run, mixed, w, "reader_tools")
    assert decide(mixed, str(w))[1] == ONLY % (
        "owner=Beta repo=tools access=read or owner=acme repo=notes access=read", "attic, shelf")


def test_no_instance(tmp_path, guard_run):
    """A wiki with the type but no instance of it: the tool is not limited."""
    w = _wiki(tmp_path, instances=())
    check_case(guard_run, attach(owner="x", repo="y", access="push"), w, "allow")


@pytest.mark.parametrize("repo,reason", [
    pytest.param(None, "limited_tools needs the parameter 'repo' with exactly one value; it has 0",
                 id="limited/missing-parameter"),
    pytest.param(["acme/notes", "beta/tools"], "limited_tools needs the parameter 'repo' with exactly one value; "
                 "it has 2", id="limited/parameter-two-values"),
    pytest.param("acme", "limited_tools needs the parameter 'repo' as <owner>/<repo>, with one '/': 'acme' isn't",
                 id="limited/parameter-without-slash"),
    pytest.param("acme/notes/x", "with one '/': 'acme/notes/x' isn't", id="limited/parameter-two-slashes"),
    pytest.param("acme/", "with one '/': 'acme/' isn't", id="limited/parameter-empty-part"),
])
def test_bad_parameter(repo, reason, tmp_path, guard_run):
    """A parameter that is missing or doesn't split breaks the instance
    file: the tool is refused with any input, and the wiki is broken."""
    w = _wiki(tmp_path, instances=(("shelf", repo), ("attic", "beta/tools")))
    for ti in (dict(owner="acme", repo="notes", access="read"), dict(owner="beta", repo="tools", access="read")):
        check_case(guard_run, attach(**ti), w, "reader_tools")
    got = decide(attach(owner="acme", repo="notes", access="read"), str(w))[1]
    assert "instances/shelf.md' can't be used: limited_tools needs the parameter 'repo' " in got
    assert reason in got, got
    check_case(guard_run, bash("ls"), w, "broken_sources")
    assert sourcelib.quietly(validation.validate_instance, posix(w), "shelf", PLUGIN_P)[0] is False


BAD_ITEMS = [
    TOOL,
    TOOL + " owner",
    TOOL + " owner=",
    TOOL + " owner/repo=acme/notes",
    TOOL + " owner/repo/x={repo}",
    TOOL + " owner={repo} owner=x",
    TOOL + " owner/repo={repo} repo=x",
    TOOL + " owner={Repo}",
    TOOL + " access='read'",
    TOOL + "  access=read",
    "mcp__depot-host owner=x",
    "depot-host-attach owner=x",
    "mcp:depot-host/attach owner=x",
]


@pytest.mark.parametrize("item", BAD_ITEMS)
def test_bad_item_parse(item):
    got = contract.limited_entry(item)
    assert isinstance(got, str) and got.startswith("limited_tools item '%s' must be " % item)


def test_entry_parse(tmp_path):
    tool, pairs = contract.limited_entry(TOOL + " owner/repo={repo} access=read site={site} v=a.b:c-d_e")
    assert tool == TOOL
    assert pairs == [("owner", "repo", "repo", ""), ("access", "", "", "read"), ("site", "", "site", ""),
                     ("v", "", "", "a.b:c-d_e")]
    f = posix(write(tmp_path / "i.md", "---\nrepo: Acme/Notes\nsite: a/b\n---\n"))
    assert contract.limited_pairs(pairs, f) == [
        ("owner", "Acme", True), ("repo", "Notes", True), ("access", "read", False), ("site", "a/b", True),
        ("v", "a.b:c-d_e", False)]
    g = posix(write(tmp_path / "j.md", "---\nrepo: acme/notes\n---\n"))
    assert contract.limited_pairs(pairs, g) == "limited_tools needs the parameter 'site' with exactly one value; it has 0"


@pytest.mark.parametrize("item", [TOOL + " owner/repo=acme/notes", TOOL + " access", "mcp__depot-host__ x=1"])
def test_malformed_item(item, tmp_path, guard_run):
    """An item that doesn't parse breaks the contract of a type in use: the
    tool is refused with any input; a good item beside it doesn't open it."""
    w = _wiki(tmp_path, items=(ITEM, item))
    call = attach(owner="acme", repo="notes", access="read")
    check_case(guard_run, call, w, "reader_tools")
    got = decide(call, str(w))[1]
    assert "types/depot/SOURCE.md' can't be used: limited_tools item '%s' must be " % item in got, got
    msgs = sourcelib.quietly(validation.validate_contract, posix(w / TYPE))
    assert msgs[0] is False and any("limited_tools item '%s' must be " % item in m for m in msgs[1])


def test_validation(tmp_path):
    """A good contract and instance are valid; a parameter the contract
    doesn't have, and an instance value that doesn't split, are reported."""
    w = _wiki(tmp_path, instances=(("shelf", "acme/notes"), ("attic", "acme")))
    assert sourcelib.quietly(validation.validate_contract, posix(w / TYPE)) == (True, [])
    assert sourcelib.quietly(validation.validate_instance, posix(w), "shelf", PLUGIN_P) == (True, [])
    ok, msgs = sourcelib.quietly(validation.validate_instance, posix(w), "attic", PLUGIN_P)
    assert not ok and msgs[-1].endswith(
        "attic.md: limited_tools needs the parameter 'repo' as <owner>/<repo>, with one '/': 'acme' isn't")
    contract._cache.clear()
    write(w / TYPE, CONTRACT % ("  - %s owner={site}\n" % TOOL))
    ok, msgs = sourcelib.quietly(validation.validate_contract, posix(w / TYPE))
    assert not ok and msgs[-1].endswith("limited_tools names '{site}', which isn't a parameter of the contract")


def test_parameter_as_one_item_list(tmp_path, guard_run):
    """A parameter written as a one-item list is its one value, as the
    instance validation reads it (contract.values)."""
    w = _wiki(tmp_path, instances=(("shelf", ["acme/notes"]),))
    check_case(guard_run, attach(owner="acme", repo="notes", access="read"), w, "allow")
    check_case(guard_run, attach(owner="acme", repo="other", access="read"), w, "reader_tools")
    check_case(guard_run, bash("ls"), w, "allow")
    assert sourcelib.quietly(validation.validate_instance, posix(w), "shelf", PLUGIN_P) == (True, [])


@pytest.mark.parametrize("item,want", [(ITEM, "allow"), (TOOL + " owner/repo", "reader_tools")],
                         ids=["limited/scalar-item", "limited/scalar-item-malformed"])
def test_item_on_the_key_line(item, want, tmp_path, guard_run):
    """`limited_tools: <item>` on one line is an item, as in the list: it
    limits, and a malformed one breaks the contract; a list item beside
    it counts too."""
    text = (CONTRACT % "").replace("limited_tools:\n", "limited_tools: %s\n  - %s owner/repo={repo} access=push\n"
                                   % (item, TOOL))
    w = _wiki(tmp_path, contract_text=text)
    assert contract.limited_items(posix(w / TYPE)) == [item, TOOL + " owner/repo={repo} access=push"]
    check_case(guard_run, attach(owner="acme", repo="notes", access="read"), w, want)
    check_case(guard_run, attach(owner="acme", repo="other", access="read"), w, "reader_tools")
    ok, msgs = sourcelib.quietly(validation.validate_contract, posix(w / TYPE))
    assert ok == (want == "allow") and (ok or "limited_tools item '%s' must be " % item in msgs[-1])
    if ok:
        check_case(guard_run, attach(owner="acme", repo="notes", access="push"), w, "allow")


NO_FM = {
    "limited/contract-bom": lambda t: "\ufeff" + t,
    "limited/contract-blank-first-line": lambda t: "\n" + t,
    "limited/contract-no-closing-fence": lambda t: t.replace("\n---\n\n# Source type", "\n\n# Source type"),
    "limited/contract-no-closing-fence-malformed": lambda t: t.replace(
        "\n---\n\n# Source type", "\n\n# Source type").replace(" access=read\n", " access\n"),
}


@pytest.mark.parametrize("instances", [(("shelf", "acme/notes"),), ()], ids=["instance", "no-instance"])
@pytest.mark.parametrize("spoil", list(NO_FM.values()), ids=list(NO_FM))
def test_contract_without_frontmatter(spoil, instances, tmp_path, guard_run):
    """A contract whose frontmatter can't be read breaks the wiki, and
    every MCP tool its text names is refused: its limits are unknown."""
    text = spoil(CONTRACT % ("  - %s\n" % ITEM))
    assert text != CONTRACT % ("  - %s\n" % ITEM)
    w = _wiki(tmp_path, instances=instances, contract_text=text)
    assert not contract.has_fm(posix(w / TYPE))
    call = attach(owner="acme", repo="notes", access="read")
    check_case(guard_run, call, w, "reader_tools")
    assert "types/depot/SOURCE.md' can't be used: no frontmatter block" in decide(call, str(w))[1]
    check_case(guard_run, mcp("mcp__depot-host__other", owner="x"), w, "allow")


def _bind(w, item):
    """tracker, an access: tools instance of the guard wiki, also binds item."""
    f = w / (INST % "tracker")
    text = f.read_text(encoding="utf-8")
    assert "reader:\n" in text
    write(f, text.replace("reader:\n", "reader:\n  - search: %s\n" % item))


@pytest.mark.parametrize("item", [TOOL, TOOL + " access=push", "mcp:depot-host/attach"])
def test_reader_binding_frees_nothing(item, tmp_path, guard_run):
    """A reader binding of the same tool, free or with its own limit, never
    frees a contract's limit: the contract's entry must still match."""
    w = _wiki(tmp_path)
    _bind(w, item)
    check_case(guard_run, attach(owner="acme", repo="other", access="read"), w, "reader_tools")
    check_case(guard_run, attach(owner="acme", repo="notes", access="push"), w, "reader_tools")
    assert decide(attach(owner="acme", repo="notes", access="push"), str(w))[1] == ONLY % (
        "owner=acme repo=notes access=read", "shelf")
    limited = item.endswith("access=push")
    check_case(guard_run, attach(owner="acme", repo="notes", access="read"), w, "reader_tools" if limited else "allow")


def test_not_a_bound_tool(tmp_path, guard_run):
    """Limited alone, the tool's inputs are not read as paths (reader_inputs);
    a free reader binding of it makes it a bound reader tool, as any."""
    w = _wiki(tmp_path)
    call = attach(owner="acme", repo="notes", access="read", note=".claude/settings.json")
    check_case(guard_run, call, w, "allow")
    _bind(w, TOOL)
    contract._cache.clear()
    check_case(guard_run, call, w, "reader_inputs")


@pytest.mark.parametrize("instances", [(("shelf", "acme/notes"),), ()], ids=["limited/broken-other-file",
                                                                             "limited/broken-no-instance"])
def test_broken_source_file(instances, tmp_path, guard_run):
    """While any source file can't be used, every contract's limited tools
    are refused: the broken file may be the one that would limit them."""
    w = _wiki(tmp_path, instances=instances)
    write(w / (INST % "odd"), "no frontmatter\n")
    call = attach(owner="acme", repo="notes", access="read")
    check_case(guard_run, call, w, "reader_tools")
    assert "instances/odd.md' can't be used" in decide(call, str(w))[1]
    check_case(guard_run, mcp("mcp__depot-host__other", owner="x"), w, "allow")


def test_reader_limits_unchanged(lw, guard_run):
    """A reader binding's limits as before: one pair, any of them matching,
    compared exactly (the JSON fixtures pin the message)."""
    check_case(guard_run, mcp(TRACKER, name="listJiraProjects"), lw, "allow")
    check_case(guard_run, mcp(TRACKER, name="listjiraprojects"), lw, "reader_tools")
    check_case(guard_run, mcp(TRACKER, name="deleteProject"), lw, "reader_tools")
