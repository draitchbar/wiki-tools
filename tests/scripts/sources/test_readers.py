"""readers.py (docs/adr.md, 11, 17, 20): the session surface, what a
session can use of each reader item and of an instance ("no reader in this
session"), cursor groups, a contract's probe, the wiki-wide Copilot name
collision and @copilot mix, the GitHub refusal at install, items that need
a newer wiki plugin (the withdrawn plugin: form among them), a reader
plugin bound through its MCP server, and what `sources show` prints of a
binding; the validation is reader_checks.py's. In-process (docs/adr.md, 6);
shell items' states use an injected `which`, so nothing here depends on
PATH. Made-up servers only (`ex_*`, paired in a test plugin's
connectors.md, and the plugin server `rdr`); the real plugin only where
today's output is pinned."""

import pytest
from wikiplugin.guard import contract
from wikiplugin.shared import sourcelib, validation, wiki_settings
from wikiplugin.sources import reader_checks, readers

from conftest import PLUGIN, TESTS, posix, write

SECTIONS = "".join("## %s\nnot supported\n" % s for s in validation.SECTIONS)
OPS = ("search (required)", "read item (required)", "list posts (optional)", "list replies (optional)")
NO_REQUIRED = ("list posts (recommended)", "list replies (optional)")


def found(_):
    return "/bin/x"


def missing(_):
    return None


def sess(name, windows=False, which=found):
    return readers.Session(name, windows, which)


LOCAL, CLOUD, COPILOT = sess("claude-local"), sess("claude-cloud"), sess("copilot")


def contract_text(ops=OPS, extra="", access="tools"):
    return ("---\ntype: notes-box\ntitle: Notes box\naccess: %s\nplatforms:\n  - linux\n  - macos\n  - windows\n"
            "cite_prefix: Notes\nstate:\n  - last_checked: date\n  - cursor: text\noperations:\n%s%s---\n\n%s"
            % (access, "".join("  - %s\n" % o for o in ops), extra, SECTIONS))


class Wiki:
    """A wiki with the local type notes-box and a plugin folder whose
    connectors.md pairs ex_local with ex_cloud."""

    def __init__(self, tmp_path, ctext=None):
        self.root = posix(tmp_path / "w")
        self.plugin = posix(tmp_path / "plug")
        write(tmp_path / "plug/sources/connectors.md",
              "---\nservers:\n  - local=ex_local cloud=ex_cloud\n---\n")
        self.c = posix(write(tmp_path / "w/.claude/sources/types/notes-box/SOURCE.md", ctext or contract_text()))

    def inst(self, k, reader=(), deny=(), extra="", body=""):
        contract._cache.clear()  # a file written again is read again
        f = write("%s/%s.md" % (contract.instance_dir(self.root), k),
                  "---\nkey: %s\ntype: notes-box\nstate:\n  - last_checked\n%s%s%s---\n%s"
                  % (k, "reader:\n" + "".join("  - %s\n" % i for i in reader) if reader else "",
                     "reader_deny:\n" + "".join("  - %s\n" % i for i in deny) if deny else "", extra, body))
        return posix(f)

    def view(self, f, s):
        return readers.view(self.root, self.plugin, f, self.c, s)


@pytest.fixture
def wiki(tmp_path):
    return Wiki(tmp_path)


def _cloud(monkeypatch, on):
    """Cloud sessions on or off for every wiki (wiki_settings.cloud): these
    wikis are no git repos, so they'd read as off."""
    c = wiki_settings.Cloud(True, "", [], []) if on else wiki_settings.Cloud(False, "no committed x", [], [])
    monkeypatch.setattr(wiki_settings, "cloud", lambda root: c)


@pytest.fixture
def on(monkeypatch):
    _cloud(monkeypatch, True)


@pytest.mark.parametrize("env,name", [
    ({}, "claude-local"),
    ({"CLAUDE_CODE_REMOTE": "true"}, "claude-cloud"),
    ({"CLAUDE_CODE_REMOTE": "TRUE"}, "claude-cloud"),
    ({"CLAUDE_CODE_REMOTE": "1"}, "claude-local"),
    ({"COPILOT_CLI": "1"}, "copilot"),
    ({"COPILOT_CLI": "yes"}, "copilot"),            # presence, not the value
    ({"COPILOT_CLI": ""}, "claude-local"),
    ({"COPILOT_CLI": "1", "CLAUDE_CODE_REMOTE": "true"}, "copilot"),
], ids=lambda x: None)
def test_session(env, name):
    s = readers.session(env, windows=True, which=missing)
    assert (s.name, s.windows, s.which("x")) == (name, True, None)
    assert readers.session({}).which is not None


def test_session_reads_environ(monkeypatch):
    monkeypatch.delenv("COPILOT_CLI", raising=False)  # run from a Copilot session too
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert readers.session().name == "claude-cloud"
    monkeypatch.setenv("COPILOT_CLI", "1")
    assert readers.session().name == "copilot"


A, C, N, X = readers.AVAILABLE, readers.CONFIGURED, readers.NOT_USABLE, readers.NEWER
PAIRS = {"ex_local": ("ex_cloud",)}


@pytest.mark.parametrize("item,local,cloud,copilot", [
    pytest.param("search: mcp__ex_local__find", C, C, N, id="literal-paired"),
    pytest.param("search: mcp__ex_local__run name=x", C, N, N, id="literal-paired-limited"),
    pytest.param("search: mcp__ex_free__run name=x", C, C, N, id="literal-paired-limited-free"),
    pytest.param("search: mcp__ex_other__run name=x", C, C, N, id="literal-unpaired-limited"),
    pytest.param("search: mcp__ex_cloud__find", C, C, N, id="literal-cloud-name"),
    pytest.param("search: mcp:ex_local/find", C, C, C, id="mcp-paired"),
    pytest.param("search: mcp:ex_local/run name=x", C, N, C, id="mcp-paired-limited"),
    pytest.param("search: mcp:ex_other/find", C, C, C, id="mcp-unpaired"),
    pytest.param("search: mcp:ex_cp/find @copilot", N, N, C, id="mcp-copilot"),
    # An old instance's GitHub server (validation refuses a new one): not
    # usable in Copilot, where the guard opens no Copilot name for it, nor
    # for a name whose other split is one (my-github-list: server my-github).
    # The Claude cells are item_state's as before (out of J2's scope).
    pytest.param("search: mcp:ex_GitHub/find", C, C, N, id="mcp-github"),
    pytest.param("search: mcp:my/github-list", C, C, N, id="mcp-github-other-split"),
    pytest.param("search: Bash(ex-reader list *)", A, N, A, id="shell"),
    pytest.param("search: PowerShell(ex-reader list *)", A, N, A, id="powershell"),
    # A reader plugin through its MCP server (docs/adr.md, 2): the Claude literal and the @copilot item, each in its own surface.
    pytest.param("search: mcp__plugin_rdr_rdr__page", C, C, N, id="plugin-mcp-literal"),
    pytest.param("search: mcp:rdr/page @copilot", N, N, C, id="plugin-mcp-copilot"),
    # The withdrawn plugin: form reads as any unknown <word>: form.
    pytest.param("search: plugin:page", X, X, X, id="plugin-withdrawn"),
    pytest.param("search: plugin:Bad name=x", X, X, X, id="plugin-withdrawn-malformed"),
    pytest.param("search: plugin:page @copilot", X, X, X, id="plugin-withdrawn-marked"),
    pytest.param("search: future:thing", X, X, X, id="newer-form"),
    pytest.param("search: mcp:ex_srv/find @future", X, X, X, id="newer-marker"),
])
def test_item_state(item, local, cloud, copilot):
    """The surface table cell by cell. ex_free's cloud name is bound free
    elsewhere in the wiki (in `free`)."""
    e = contract.reader_entry(item)
    pairs = dict(PAIRS, ex_free=("ex_freecloud",))
    got = [readers.item_state(e, s, pairs, {"mcp__ex_freecloud__run"})[0] for s in (LOCAL, CLOUD, COPILOT)]
    assert got == [local, cloud, copilot]


def test_item_state_notes():
    st = readers.item_state
    assert st(contract.reader_entry("search: mcp__ex_local__find"), CLOUD, PAIRS, set()) == (C, "as mcp__ex_cloud__find")
    assert st(contract.reader_entry("search: mcp__ex_local__run name=x"), CLOUD, PAIRS, set()) == (
        N, "mcp__ex_cloud__run is denied: the limit holds only under the bound name")
    assert st(contract.reader_entry("search: mcp__ex_local__find"), LOCAL, PAIRS, set()) == (C, "")
    # A connector with several cloud names: each of them.
    two = {"ex_local": ("ex_cloud", "ex-cloud")}
    assert st(contract.reader_entry("search: mcp__ex_local__find"), CLOUD, two, set()) == (
        C, "as mcp__ex_cloud__find, mcp__ex-cloud__find")
    assert st(contract.reader_entry("search: mcp__ex_local__run name=x"), CLOUD, two, set()) == (
        N, "mcp__ex_cloud__run, mcp__ex-cloud__run is denied: the limit holds only under the bound name")


@pytest.mark.parametrize("rule,windows,which,want", [
    pytest.param("Bash(ex-reader list *)", False, found, (A, ""), id="on-path"),
    pytest.param("Bash(ex-reader list *)", False, missing, (C, "ex-reader not found on PATH"), id="not-on-path"),
    pytest.param("Bash(bash ~/x/r.sh *)", True, found, (N, "a bash script; Copilot on Windows runs PowerShell"),
                 id="bash-script-windows"),
    pytest.param("Bash(bash ~/x/r.sh *)", False, found, (A, ""), id="bash-script-linux"),
    pytest.param("Bash(bash\t~/x/r.sh)", True, found, (N, "a bash script; Copilot on Windows runs PowerShell"),
                 id="bash-tab-windows"),
    pytest.param("Bash(bash:*)", True, found, (N, "a bash script; Copilot on Windows runs PowerShell"),
                 id="bash-colon-windows"),
    pytest.param("Bash(bash)", True, found, (N, "a bash script; Copilot on Windows runs PowerShell"),
                 id="bash-bare-windows"),
    pytest.param("Bash(bashful x)", True, found, (A, ""), id="bash-prefix-windows"),
    pytest.param("PowerShell(ex-reader *)", True, missing, (C, "ex-reader not found on PATH"), id="powershell-windows"),
])
def test_item_state_shell(rule, windows, which, want):
    """A shell item: the command word looked up with the session's which;
    never "not usable" locally; in Copilot on Windows a bash script is."""
    asked = []

    def spy(w):
        asked.append(w)
        return which(w)
    e = contract.reader_entry("search: " + rule)
    assert readers.item_state(e, sess("copilot", windows, spy), {}, set()) == want
    if want[0] != N:
        assert asked == [rule[rule.index("(") + 1:].split()[0]]
        assert readers.item_state(e, sess("claude-local", windows, which), {}, set()) == want
    assert readers.item_state(e, sess("claude-cloud", windows, which), {}, set())[0] == N


def out(view):
    return view.out


NO = "no reader in this session (%s): "


def test_view_all_shell_cloud(wiki):
    """Today's local_reader case, word for word."""
    f = wiki.inst("k", ["search: Bash(ex-reader s *)", "read item: PowerShell(ex-reader r *)"])
    assert out(wiki.view(f, CLOUD)) == readers.LOCAL_READER
    assert out(wiki.view(f, LOCAL)) is None
    assert out(wiki.view(f, sess("claude-local", which=missing))) is None   # configured: still usable


def test_view_mixread_cloud(wiki):
    """A required operation bound only by a shell item: out in the cloud."""
    f = wiki.inst("k", ["search: mcp__ex_other__s", "read item: Bash(ex-reader r *)"])
    assert out(wiki.view(f, CLOUD)) == NO % "claude-cloud" + "'read item' (required) has no reader item usable here"
    assert out(wiki.view(f, LOCAL)) is None


def test_view_none_usable_without_required(tmp_path):
    w = Wiki(tmp_path, contract_text(ops=("list posts (optional)",)))
    f = w.inst("k", ["list posts: future:posts"])
    assert out(w.view(f, LOCAL)) == NO % "claude-local" + "none of its reader items can be used here"
    assert out(w.view(f, CLOUD)) == NO % "claude-cloud" + "none of its reader items can be used here"


def test_view_required_only_copilot_marker(wiki):
    f = wiki.inst("k", ["search: mcp__ex_local__s", "read item: mcp:ex_cp/read @copilot"])
    assert out(wiki.view(f, LOCAL)) == NO % "claude-local" + "'read item' (required) has no reader item usable here"


def test_view_literals_in_copilot(wiki):
    f = wiki.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"])
    v = wiki.view(f, COPILOT)
    assert out(v) == NO % "copilot" + "none of its reader items can be used here"
    assert [i.state for i in v.items] == [N, N]


def test_view_literal_with_copilot_alternative(wiki):
    """A literal and an @copilot alternative: usable in Claude and, through
    the mcp: items (J2), in Copilot."""
    f = wiki.inst("k", ["search: mcp__ex_local__s", "search: mcp:ex_cp/s @copilot",
                        "read item: mcp__ex_local__r", "read item: mcp:ex_cp/r @copilot"])
    assert out(wiki.view(f, LOCAL)) is None
    assert out(wiki.view(f, CLOUD)) is None
    v = wiki.view(f, COPILOT)
    assert out(v) is None
    assert [i.state for i in v.items] == [N, C, N, C]
    assert v.newer == []


RDR = "mcp__plugin_rdr_rdr__"
RDR_ITEMS = ["search: %ssearch" % RDR, "search: mcp:rdr/search @copilot",
             "read item: %spage" % RDR, "read item: mcp:rdr/page @copilot"]


def test_plugin_mcp_binding(wiki):
    """A reader plugin bound through the MCP server it ships (made-up rdr):
    a Claude literal and an @copilot item per operation. Valid; each
    surface has a reader, claude-cloud too (so `due` doesn't skip it), and
    select picks the literal in Claude and the @copilot item in Copilot."""
    f = wiki.inst("k", RDR_ITEMS)
    assert errors(wiki, "k") == []
    states = {s.name: [i.state for i in wiki.view(f, s).items] for s in (LOCAL, CLOUD, COPILOT)}
    assert states == {"claude-local": [C, N, C, N], "claude-cloud": [C, N, C, N], "copilot": [N, C, N, C]}
    assert all(out(wiki.view(f, s)) is None for s in (LOCAL, CLOUD, COPILOT))
    assert [i.note for i in wiki.view(f, COPILOT).items][::2] == ["a Claude tool name"] * 2

    def sel(s, present):
        return readers.select_lines(readers.select(wiki.root, wiki.plugin, f, wiki.c, s, set(present)))
    claude = [RDR + "search", RDR + "page"]
    copilot = ["rdr-search", "rdr-page"]
    for s in (LOCAL, CLOUD):
        assert sel(s, claude + copilot) == ["search: %ssearch" % RDR, "read item: %spage" % RDR, "Probe: none"]
    assert sel(COPILOT, claude + copilot) == ["search: rdr-search", "read item: rdr-page", "Probe: none"]
    assert sel(COPILOT, claude)[-1] == NO % "copilot" + "none of its reader items is in this session's tool list"


def test_view_paired_limited_only_cloud(wiki):
    """Review fix 4(a): a required operation bound only with a limit on a
    paired server is out in the cloud; bound free elsewhere, it isn't."""
    f = wiki.inst("k", ["search: mcp__ex_local__run name=search", "read item: mcp__ex_local__r"])
    assert out(wiki.view(f, CLOUD)) == NO % "claude-cloud" + "'search' (required) has no reader item usable here"
    assert out(wiki.view(f, LOCAL)) is None
    wiki.inst("j", ["search: mcp__ex_local__run", "read item: mcp__ex_local__r"])
    assert out(wiki.view(f, CLOUD)) is None


def test_view_required_unbound(wiki):
    """A required operation the instance doesn't bind (or binds only by an
    item that doesn't parse) is a validation error, not a session reason."""
    assert out(wiki.view(wiki.inst("k", ["search: mcp__ex_local__s"]), LOCAL)) is None
    f = wiki.inst("q", ["search: mcp__ex_local__s", "'read item: mcp__ex_local__r'"])
    assert out(wiki.view(f, LOCAL)) is None


def test_view_none_usable_after_groups_out(tmp_path):
    """A group that is out uses none of its operations, so they don't count
    as usable; the reason names the group (or groups) holding them."""
    w = Wiki(tmp_path, contract_text(ops=("aa (optional)", "bb (optional)", "cc (optional)", "dd (optional)"),
                                     extra="cursor_groups:\n  - g: aa, bb (cursor)\n  - h: cc, dd (cursor)\n"))
    f = w.inst("k", ["aa: Bash(ex list)", "bb: Bash(bash x.sh)"])
    v = w.view(f, sess("copilot", windows=True))
    assert v.out == NO % "copilot" + ("the cursor group 'g' is out ('bb' has no usable reader item) and holds "
                                      "every usable operation")
    assert [g.name for g in v.groups_out] == ["g"]
    assert out(w.view(f, sess("copilot", windows=False))) is None
    f = w.inst("k", ["aa: Bash(ex list)", "bb: Bash(bash x.sh)", "cc: Bash(ex list)", "dd: Bash(bash y.sh)"])
    assert out(w.view(f, sess("copilot", windows=True))) == (
        NO % "copilot" + "the cursor groups 'g', 'h' are out and hold every usable operation")
    f = w.inst("k", ["aa: Bash(bash x.sh)", "cc: Bash(bash y.sh)"])
    assert out(w.view(f, sess("copilot", windows=True))) == NO % "copilot" + "none of its reader items can be used here"


def test_view_unbound_invalid_and_other_access(tmp_path, wiki):
    """Review fix 6: never raises; unbound or nothing that parses: None."""
    assert wiki.view(wiki.inst("a"), CLOUD) == readers.View([], None, [], [])
    assert out(wiki.view(wiki.inst("b", ["search mcp__x"]), COPILOT)) is None
    f = wiki.inst("c", ["search: mcp__ex_local__s", "bad item", "read item: Bash(ex-reader r *)"])
    assert [i.item for i in wiki.view(f, LOCAL).items] == ["search: mcp__ex_local__s", "read item: Bash(ex-reader r *)"]
    s = Wiki(tmp_path / "s", contract_text(access="script"))
    assert s.view(s.inst("d", ["search: Bash(ex-reader s *)"]), CLOUD).out is None


GROUPS = "cursor_groups:\n  - posts: list posts, list replies (cursor)\n"


def test_cursor_group_out(tmp_path):
    """A group with a bound operation that has no usable item uses none of
    its operations; optional operations only: the instance stays in."""
    w = Wiki(tmp_path, contract_text(extra=GROUPS))
    f = w.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r",
                     "list posts: mcp__ex_local__p", "list replies: Bash(ex-reader r *)"])
    v = w.view(f, CLOUD)
    assert v.out is None
    assert v.groups_out == [readers.GroupOut("posts", "list replies", "cursor", ["list posts", "list replies"])]
    assert w.view(f, LOCAL).groups_out == []
    lines = readers.show_lines(w.root, w.plugin, f, w.c, CLOUD)
    assert ("Cursor group 'posts' isn't used in this session: 'list replies' has no usable reader item; its "
            "state field cursor stays untouched.") in lines
    g = w.inst("g", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r", "list posts: mcp__ex_local__p"])
    assert w.view(g, CLOUD).groups_out == []          # an unbound operation doesn't take a group out


def test_cursor_group_out_holds_required(tmp_path):
    w = Wiki(tmp_path, contract_text(extra="cursor_groups:\n  - items: read item, list replies (cursor)\n"))
    f = w.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r",
                     "list replies: Bash(ex-reader r *)"])
    assert w.view(f, CLOUD).out == (NO % "claude-cloud" + "the cursor group 'items' is out ('list replies' has no "
                                    "usable reader item) and holds 'read item' (required)")
    assert w.view(f, LOCAL).out is None


@pytest.mark.parametrize("extra,ops,access,want", [
    pytest.param("probe: search\n", OPS, "tools", [], id="probe-ok"),
    pytest.param("probe: list posts, search\n", OPS, "tools", [], id="probe-list-ok"),
    pytest.param("probe: list posts\n", OPS, "tools",
                 ["probe must end in a required operation (its last, 'list posts', is optional)"], id="probe-last"),
    pytest.param("probe: list posts\n", NO_REQUIRED, "tools", [], id="probe-no-required"),
    pytest.param("probe: nope\n", NO_REQUIRED, "tools", ["probe 'nope' isn't an operation of the contract"],
                 id="probe-no-required-unknown"),
    pytest.param("probe: nope, search\n", OPS, "tools", ["probe 'nope' isn't an operation of the contract"],
                 id="probe-unknown"),
    pytest.param("probe: search, search\n", OPS, "tools", ["probe lists 'search' twice"], id="probe-twice"),
    pytest.param("probe:\n  - search\n", OPS, "tools", ["probe is one line: 'probe: <operation>, <operation>...'"],
                 id="probe-list"),
    pytest.param("probe: search\n", (), "script", ["only access: tools lists 'probe'"], id="probe-not-tools"),
    pytest.param(GROUPS, OPS, "tools", [], id="groups-ok"),
    pytest.param(GROUPS, (), "script", ["only access: tools lists 'cursor_groups'"], id="groups-not-tools"),
    pytest.param("cursor_groups:\n  - posts: list posts\n", OPS, "tools",
                 [("cursor_groups item 'posts: list posts' must be '<name>: <operation>, <operation>... "
                   "(<state field>)'")], id="groups-shape"),
    pytest.param(GROUPS + "  - posts: search (cursor)\n", OPS, "tools", ["cursor group 'posts' is listed twice"],
                 id="groups-name-twice"),
    pytest.param("cursor_groups:\n  - posts: list posts, nope (cursor)\n", OPS, "tools",
                 ["cursor group 'posts' names 'nope', which isn't an operation of the contract"], id="groups-op"),
    pytest.param(GROUPS + "  - more: list replies, search (cursor)\n", OPS, "tools",
                 ["operation 'list replies' is in cursor groups 'posts' and 'more'; it may be in one only"],
                 id="groups-op-twice"),
    pytest.param("cursor_groups:\n  - posts: list posts (marker)\n", OPS, "tools",
                 ["cursor group 'posts' moves 'marker', which isn't in 'state'"], id="groups-field"),
    pytest.param("cursor_groups:\n  - posts: list posts (last_checked)\n", OPS, "tools",
                 ["cursor group 'posts' moves last_checked, which every run writes; give it its own state field"],
                 id="groups-last-checked"),
])
def test_contract_errors(tmp_path, extra, ops, access, want):
    w = Wiki(tmp_path, contract_text(ops=ops, extra=extra, access=access))
    assert reader_checks.contract_errors(w.c) == want
    ok, errs = sourcelib.quietly(reader_checks.validate_contract, w.c)
    assert [e for e in errs if "probe" in e or "cursor" in e] == ["%s: %s" % (w.c, m) for m in want]
    if access == "tools":
        assert ok == (not want)


def errors(w, k):
    return [e.split(": ", 1)[1] for e in reader_checks.instance_errors(w.root, k, w.plugin)]


def test_withdrawn_plugin_keys_ignored(tmp_path):
    """reader_plugin and reader_script, keys of the withdrawn plugin: form,
    are ignored: an instance holding them stays valid, in a tools contract
    and in another."""
    for sub, access in (("t", "tools"), ("s", "script")):
        w = Wiki(tmp_path / sub, contract_text(ops=OPS if access == "tools" else (), access=access))
        w.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"] if access == "tools" else (),
               extra="reader_plugin: ex-reader@ex-market\nreader_script: scripts/r.py\n")
        assert errors(w, "k") == []
        assert sourcelib.quietly(reader_checks.validate_instance, w.root, "k", w.plugin) == (True, [])


COLLIDE = "mcp:ex-a/b-c and mcp:ex/a-b-c both have the Copilot name ex-a-b-c; rename one server and bind it again"


def test_collision(wiki):
    """Two mcp: items, one Copilot name, different canonical names: an
    error on each instance holding one, bound or denied, @copilot or not."""
    wiki.inst("a", ["search: mcp:ex-a/b-c", "read item: mcp__ex_local__r"])
    wiki.inst("b", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"], deny=["mcp:ex/a-b-c @copilot"])
    wiki.inst("c", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"])
    assert errors(wiki, "a") == [COLLIDE]
    assert errors(wiki, "b") == [("mcp:ex/a-b-c and mcp:ex-a/b-c both have the Copilot name ex-a-b-c; rename one "
                                  "server and bind it again")]          # this instance's item first
    assert errors(wiki, "c") == []
    ok, errs = sourcelib.quietly(reader_checks.validate_instance, wiki.root, "a", wiki.plugin)
    assert not ok and errs == ["%s/a.md: %s" % (contract.instance_dir(wiki.root), COLLIDE)]
    ok, errs = sourcelib.quietly(reader_checks.validate_instance, wiki.root, "c", wiki.plugin)
    assert ok and errs == []


def test_collision_within_one_and_same_tool(wiki):
    wiki.inst("a", ["search: mcp:ex-a/b-c", "search: mcp:ex/a-b-c", "read item: mcp:ex_s/r",
                    "list posts: mcp:ex_s/r"], deny=["mcp:ex_s/w"])
    wiki.inst("b", ["search: mcp:ex_s/r", "read item: mcp__ex_s__r"], deny=["mcp:ex_s/w @copilot"])
    assert errors(wiki, "a") == [COLLIDE]
    assert errors(wiki, "b") == []        # one tool in several places is no collision


def test_collision_with_denied_literal(wiki):
    """A literal MCP reader_deny item is denied under its Copilot name too,
    so a bound mcp: item with that Copilot name is the same collision (each
    shown as written), as is a literal reader item; a server-wide deny
    isn't."""
    wiki.inst("a", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"],
              deny=["mcp__a-b__c", "mcp__ex_local", "Bash(ex-reader wipe *)"])
    wiki.inst("b", ["search: mcp:a/b-c @copilot", "read item: mcp__ex_local__r"])
    want = "both have the Copilot name a-b-c; rename one server and bind it again"
    assert errors(wiki, "a") == ["mcp__a-b__c and mcp:a/b-c " + want]
    assert errors(wiki, "b") == ["mcp:a/b-c and mcp__a-b__c " + want]
    # A literal reader item: the guard checks it under a Copilot name an
    # mcp: item opens, so the same collision.
    wiki.inst("a", ["search: mcp__a-b__c", "read item: mcp__ex_local__r"])
    assert errors(wiki, "b") == ["mcp:a/b-c and mcp__a-b__c " + want]
    wiki.inst("a", ["search: mcp__a-b__x", "read item: mcp__ex_local__r"])
    assert errors(wiki, "b") == []


def test_collision_with_newer_item(wiki):
    """An mcp: name in an item of a newer form shares a bound item's
    Copilot name: the guard refuses that name, so the same error."""
    wiki.inst("a", ["search: mcp:a-b/c @future", "read item: mcp:a/b-c"])
    assert errors(wiki, "a") == [
        "mcp:a-b/c and mcp:a/b-c both have the Copilot name a-b-c; rename one server and bind it again"]


def test_no_collision_deny_vs_deny(wiki):
    """Two denies with one Copilot name, literal or mcp:: the guard refuses
    that name for both, so no error (a wiki valid before J1 stays valid)."""
    wiki.inst("a", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"], deny=["mcp__a-b__c"])
    wiki.inst("b", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"], deny=["mcp__a__b-c"])
    wiki.inst("c", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"], deny=["mcp:a-b-c/x @copilot"])
    wiki.inst("d", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"], deny=["mcp:a-b/c-x"])
    for k in "abcd":
        assert errors(wiki, k) == []
        ok, errs = sourcelib.quietly(reader_checks.validate_instance, wiki.root, k, wiki.plugin)
        assert ok and errs == [], (k, errs)


def test_copilot_marker_mix(wiki):
    """Review fix 1: one tool bound with @copilot in one instance and
    without it (mcp: or literal) in another is refused on both."""
    wiki.inst("a", ["search: mcp:ex_srv/find @copilot", "read item: mcp__ex_local__r"])
    wiki.inst("b", ["search: mcp__ex_srv__find", "read item: mcp__ex_local__r"])
    wiki.inst("c", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"],
              deny=["mcp:ex_srv/find @copilot"])
    want = [("mcp:ex_srv/find is bound with @copilot in a and without it in b: Claude has this server, so drop "
             "the marker")]
    assert errors(wiki, "a") == want
    assert errors(wiki, "b") == want
    assert errors(wiki, "c") == []
    wiki.inst("b", ["search: mcp:ex_srv/other", "read item: mcp__ex_local__r"])
    assert errors(wiki, "a") == []


MARKER = ("copilot_names lists '%s', which no mcp: item of reader names; list only the servers whose plain "
          "mcp: items were bound or checked in Copilot, comma-separated")


@pytest.mark.parametrize("marker,want", [
    pytest.param("ex_srv", [], id="one"),
    pytest.param("ex_srv,ex_cp", [], id="two-one-marked"),
    pytest.param("ex_srv,ex_new", ["ex_new"], id="unnamed-server"),
    # A literal's server (Claude's key) is not an mcp: item's.
    pytest.param("ex_local", ["ex_local"], id="literal-server"),
    # A reader_deny item is no reader item.
    pytest.param("ex_srv,ex_deny", ["ex_deny"], id="deny-server"),
    pytest.param("ex_srv, ex_cp", [" ex_cp"], id="space"),
    pytest.param("ex_srv,", [""], id="trailing-comma"),
])
def test_copilot_names_marker(wiki, marker, want):
    """copilot_names (O1, #311): each listed server must be one an mcp: item
    of reader names, so the marker can't vouch for a server added later;
    validation (install-source-file, sources show, wiki-check) refuses
    any other."""
    wiki.inst("a", ["search: mcp:ex_srv/find", "read item: mcp__ex_local__r", "read item: mcp:ex_cp/r @copilot"],
              deny=["mcp:ex_deny/w"], extra="copilot_names: %s\n" % marker)
    assert errors(wiki, "a") == [MARKER % m for m in want]
    ok, _ = sourcelib.quietly(reader_checks.validate_instance, wiki.root, "a", wiki.plugin)
    assert ok == (not want)


def test_copilot_names_no_reader(wiki):
    """A marker on an instance with no reader list names no server."""
    wiki.inst("a", extra="copilot_names: ex_srv\n")
    assert errors(wiki, "a") == [MARKER % "ex_srv"]


def test_instance_errors_unreadable(wiki):
    assert reader_checks.instance_errors(wiki.root, "nope", wiki.plugin) == []
    write("%s/odd.md" % contract.instance_dir(wiki.root), "---\nkey: odd\ntype: no-such-type\n---\n")
    assert reader_checks.instance_errors(wiki.root, "odd", wiki.plugin) == []
    ok, errs = sourcelib.quietly(reader_checks.validate_instance, wiki.root, "odd", wiki.plugin)
    assert not ok and "unknown source type 'no-such-type'" in errs[0]


def test_instance_errors_name_the_contract(tmp_path):
    w = Wiki(tmp_path, contract_text(extra="probe: list posts\n"))
    w.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"])
    assert reader_checks.instance_errors(w.root, "k", w.plugin) == [
        "%s: probe must end in a required operation (its last, 'list posts', is optional)" % w.c]


@pytest.mark.parametrize("new,cur,want", [
    pytest.param(["search: mcp:ex_github/find"], None, ["reader item 'search: mcp:ex_github/find'"], id="mcp"),
    pytest.param(["search: mcp__GitHub_ex__find name=x"], None, ["reader item 'search: mcp__GitHub_ex__find name=x'"],
                 id="literal-any-case"),
    pytest.param(["search: mcp:ex_github/find @copilot"], None, ["reader item 'search: mcp:ex_github/find @copilot'"],
                 id="copilot"),
    pytest.param(["search: mcp:ex_github/find @future"], None, ["reader item 'search: mcp:ex_github/find @future'"],
                 id="newer"),
    pytest.param(["search: mcp:ex_github/find"], ["search: mcp:ex_github/find"], [], id="kept"),
    pytest.param(["search: mcp:ex_github/find"], ["search: mcp:ex_github/other"],
                 ["reader item 'search: mcp:ex_github/find'"], id="changed"),
    pytest.param(["search: mcp:ex_srv/github_find", "read: Bash(github-cli *)"], None, [], id="tool-not-server"),
])
def test_install_errors(tmp_path, new, cur, want):
    def f(name, items):
        return posix(write(tmp_path / name, "---\nkey: k\nreader:\n%s---\n" % "".join("  - %s\n" % i for i in items)))
    got = reader_checks.install_errors(f("new.md", new), f("cur.md", cur) if cur is not None else None)
    assert got == ["%s names a GitHub server; GitHub tools are refused by the guard and can't be bound" % w
                   for w in want]


def test_install_errors_deny(tmp_path):
    new = posix(write(tmp_path / "n.md", "---\nreader_deny:\n  - mcp:ex_GITHUB/push\n  - mcp__ex__w\n---\n"))
    cur = posix(write(tmp_path / "c.md", "---\nreader_deny:\n  - mcp:ex_GITHUB/push\n---\n"))
    assert reader_checks.install_errors(new, None) == [
        ("reader_deny item 'mcp:ex_GITHUB/push' names a GitHub server; GitHub tools are refused by the guard and "
         "can't be bound")]
    assert reader_checks.install_errors(new, cur) == []


def test_newer_items(wiki):
    f = wiki.inst("k", ["search: mcp__ex_local__s", "search: future:x", "read item: mcp:ex_srv/r @later",
                        "read item: plugin:read", "read item: mcp:ex_srv/r @copilot", "bad"])
    assert reader_checks.newer_items(f) == ["search: future:x", "read item: mcp:ex_srv/r @later",
                                            "read item: plugin:read"]


GUARD_WIKI = posix(TESTS / "guard-wiki")


def _edge_block():
    """The gmail binding's lines in the pinned `sources show gmail`."""
    text = (TESTS / "fixtures/sources/edge.out").read_text(encoding="utf-8")
    block = text.split("== show gmail\n", 1)[1].split("\n\n", 1)[0].split("\n")
    return block[block.index("Reader tools and their cloud names (the plugin's sources/connectors.md):"):]


@pytest.mark.parametrize("s", [LOCAL, CLOUD], ids=["local", "cloud"])
def test_show_lines_today(s, on):
    """Gmail's literal bindings print as pinned, byte for byte: the
    cloud-names block, then, since its contract has `probe:` (google-mcp,
    G), the surface block and the probe line; in a cloud session only the
    surface's name and each item's cloud name differ. Jira's contract has
    `probe:` too (J3), so the tracker's `show` adds the same after the 7
    lines of its cloud-names block: each item's
    state (in a cloud session the two dispatcher items are not usable,
    their limit holds only under the bound name)."""
    f = GUARD_WIKI + "/.claude/sources/instances/gmail.md"
    c = contract.contract(GUARD_WIKI, "gmail", posix(PLUGIN))
    want = _edge_block()
    assert len(want) == 15 and want[7] == "Reader items in this session (claude-local):"
    assert want[-1] == "Probe: list labels (the contract's probe: list labels)"
    if s.name == "claude-cloud":
        want[7] = "Reader items in this session (claude-cloud):"
        want[8:14] = ["%s (as %s)" % (ln, ln.split(": ")[1].replace("mcp__claude_ai_Gmail__", "mcp__Gmail__"))
                      for ln in want[8:14]]
    assert readers.show_lines(GUARD_WIKI, posix(PLUGIN), f, c, s) == want
    f = GUARD_WIKI + "/.claude/sources/instances/tracker.md"
    c = contract.contract(GUARD_WIKI, "jira", posix(PLUGIN))
    lines = readers.show_lines(GUARD_WIKI, posix(PLUGIN), f, c, s)
    assert len(lines) == 15
    assert lines[2] == (
        "- find project: mcp__claude_ai_Atlassian_MCP__executeRead name=listJiraProjects; cloud: denied "
        "(mcp__Atlassian_MCP__executeRead, mcp__Atlassian-MCP__executeRead; the limit holds only under the bound "
        "name)")
    assert lines[7] == "Reader items in this session (%s):" % s.name
    pre = "mcp__claude_ai_Atlassian_MCP__"
    cloud = s.name == "claude-cloud"
    dispatcher = (": not usable (mcp__Atlassian_MCP__executeRead, mcp__Atlassian-MCP__executeRead is denied: the "
                  "limit holds only under the bound name)" if cloud else ": configured, unverified")

    def state(tool):
        return ": configured, unverified" + (
            " (as mcp__Atlassian_MCP__%s, mcp__Atlassian-MCP__%s)" % (tool, tool) if cloud else "")
    got = lines[8:14]
    want = [("site access", "getAccessibleAtlassianResources"), ("search", "searchJiraIssuesUsingJql"),
            ("read issue", "getJiraIssue"), ("list comments", "listJiraIssueComments")]
    assert got[0] == "- site access: %sgetAccessibleAtlassianResources%s" % (pre, state(want[0][1]))
    assert got[1] == "- find project: %sexecuteRead name=listJiraProjects%s" % (pre, dispatcher)
    assert got[5] == "- list remote links: %sexecuteRead name=listJiraIssueRemoteIssueLinks%s" % (pre, dispatcher)
    assert [got[i] for i in (2, 3, 4)] == ["- %s: %s%s%s" % (o, pre, t, state(t)) for o, t in want[1:]]
    assert lines[-1] == "Probe: site access (the contract's probe: site access, search)"


def test_show_lines_new_forms(tmp_path, on):
    w = Wiki(tmp_path, contract_text(extra="probe: list posts, search\n"))
    f = w.inst("k", ["search: mcp:ex_local/find", "search: mcp:ex_cp/find @copilot", "read item: mcp__ex_local__r",
                     "read item: plugin:read", "list posts: mcp:ex_local/run name=posts", "list posts: x:y"],
               extra="reader_plugin: ex-reader@ex-market\nreader_script: scripts/r.py\n")
    assert readers.show_lines(w.root, w.plugin, f, w.c, LOCAL) == [
        "Reader tools and their cloud names (the plugin's sources/connectors.md):",
        "- search: mcp:ex_local/find (mcp__ex_local__find); cloud: mcp__ex_cloud__find",
        "- read item: mcp__ex_local__r; cloud: mcp__ex_cloud__r",
        ("- list posts: mcp:ex_local/run name=posts (mcp__ex_local__run); cloud: denied (mcp__ex_cloud__run; the "
         "limit holds only under the bound name)"),
        "Reader items in this session (claude-local):",
        "- search: mcp:ex_local/find: configured, unverified; Copilot: ex_local-find",
        "- search: mcp:ex_cp/find @copilot: not usable (@copilot: a server only Copilot has); Copilot: ex_cp-find",
        "- read item: mcp__ex_local__r: configured, unverified",
        "- read item: plugin:read: needs a newer wiki plugin",
        "- list posts: mcp:ex_local/run name=posts: configured, unverified; Copilot: ex_local-run",
        "- list posts: x:y: needs a newer wiki plugin",
        "Probe: list posts (the contract's probe: list posts, search)",
    ]
    cloud = readers.show_lines(w.root, w.plugin, f, w.c, CLOUD)
    assert "- read item: mcp__ex_local__r: configured, unverified (as mcp__ex_cloud__r)" in cloud
    assert cloud[-1] == "Probe: search (the contract's probe: list posts, search)"
    assert not any("Reader surface" in ln for ln in readers.show_lines(w.root, w.plugin, f, w.c, COPILOT))


@pytest.mark.checks("readers/show-cloud-off")
def test_show_lines_cloud_off(tmp_path, monkeypatch):
    """With cloud sessions off for the wiki, show's names block lists each
    item without its cloud names, under a heading that says why (docs/adr.md, 25),
    except a tool bound only with limits, whose cloud-name denies settings
    still need; the rest as with them on."""
    _cloud(monkeypatch, False)
    f = GUARD_WIKI + "/.claude/sources/instances/gmail.md"
    c = contract.contract(GUARD_WIKI, "gmail", posix(PLUGIN))
    on_lines = _edge_block()
    off = readers.show_lines(GUARD_WIKI, posix(PLUGIN), f, c, LOCAL)
    assert off == [("Reader tools (cloud sessions are off for this wiki, so their cloud names aren't listed, "
         "except the denies a limited tool still needs):")] + [
        ln.split("; cloud: ")[0] for ln in on_lines[1:]], off
    assert not any("cloud:" in ln or "mcp__Gmail__" in ln for ln in off), off
    w = Wiki(tmp_path, contract_text(extra="probe: list posts, search\n"))
    f = w.inst("k", ["search: mcp:ex_local/find", "search: mcp:ex_cp/find @copilot", "read item: mcp__ex_local__r",
                     "read item: plugin:read", "list posts: mcp:ex_local/run name=posts", "list posts: x:y"])
    got = readers.show_lines(w.root, w.plugin, f, w.c, LOCAL)
    assert got[:4] == [
        ("Reader tools (cloud sessions are off for this wiki, so their cloud names aren't listed, "
         "except the denies a limited tool still needs):"),
        "- search: mcp:ex_local/find (mcp__ex_local__find)",
        "- read item: mcp__ex_local__r",
        ("- list posts: mcp:ex_local/run name=posts (mcp__ex_local__run); "
         "cloud: denied (mcp__ex_cloud__run; the limit holds only under the bound name)")], got
    assert got[4] == "Reader items in this session (claude-local):", got


def test_show_lines_copilot_and_probe_only(tmp_path):
    """Block (b) for a plain literal binding: only in a copilot session or
    with a probe or cursor groups in the contract."""
    w = Wiki(tmp_path)
    f = w.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"])
    assert len(readers.show_lines(w.root, w.plugin, f, w.c, LOCAL)) == 3
    assert readers.show_lines(w.root, w.plugin, f, w.c, COPILOT)[3:] == [
        "Reader items in this session (copilot):",
        "- search: mcp__ex_local__s: not usable (a Claude tool name)",
        "- read item: mcp__ex_local__r: not usable (a Claude tool name)",
    ]
    p = Wiki(tmp_path / "p", contract_text(extra="probe: search\n"))
    g = p.inst("k", ["search: mcp__ex_local__s", "read item: mcp__ex_local__r"])
    assert readers.show_lines(p.root, p.plugin, g, p.c, LOCAL)[3:] == [
        "Reader items in this session (claude-local):",
        "- search: mcp__ex_local__s: configured, unverified",
        "- read item: mcp__ex_local__r: configured, unverified",
        "Probe: search (the contract's probe: search)",
    ]


NOTES = ("\n## Reader\nShared intro.\n\n### mcp:ex_srv\n\nThe server's notes.\n```\n### not a heading\n```\n\n"
         "### mcp__ex_local\nLiteral notes.\n#### a sub-point\n### mcp:ex_cp\nCopilot notes.\n"
         "### mcp:ex_other\nUnbound notes.\n## Other\n### mcp__ex_local\nNot the reader's.\n")


def test_show_lines_notes(wiki):
    """Per-reader notes: only the subsections of this session's usable
    items' families."""
    f = wiki.inst("k", ["search: mcp:ex_srv/find", "search: mcp:ex_cp/find @copilot", "read item: mcp__ex_local__r"],
                  body=NOTES)
    lines = readers.show_lines(wiki.root, wiki.plugin, f, wiki.c, LOCAL)
    notes = lines[lines.index("Reader notes (### mcp:ex_srv):"):]
    assert notes == ["Reader notes (### mcp:ex_srv):", "The server's notes.", "```", "### not a heading", "```",
                     "Reader notes (### mcp__ex_local):", "Literal notes.", "#### a sub-point"]
    assert readers.reader_notes(f, "mcp:ex_cp") == ["Copilot notes."]
    assert readers.reader_notes(f, "mcp:ex_other") == ["Unbound notes."]
    assert readers.reader_notes(f, "mcp:none") == []
    cp = readers.show_lines(wiki.root, wiki.plugin, f, wiki.c, COPILOT)
    assert cp[cp.index("Reader notes (### mcp:ex_srv):"):] == [
        "Reader notes (### mcp:ex_srv):", "The server's notes.", "```", "### not a heading", "```",
        "Reader notes (### mcp:ex_cp):", "Copilot notes."]
