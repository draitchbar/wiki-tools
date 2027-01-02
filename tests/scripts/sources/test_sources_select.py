"""`sources select <key> [<name>...]` (readers.select, sources.op_select;
docs/adr.md, 11, 12): per operation the first reader item, in binding
order, whose tool is among the names the session found in its tool list
(under this session's name: the bound name in claude-local, the cloud name
first in claude-cloud, <server>-<tool> in Copilot; a shell item when usable
here), cursor groups that lose an operation, required operations, the
probe call, exit 4 for no reader in this session and exit 1 for refusals.
In-process (docs/adr.md, 6): the core with a Session whose `which` is
injected, the command through the `cli` fixture. Made-up servers, but for
the cloud rules case (a paired connector)."""

import pytest
from wikiplugin.guard import contract
from wikiplugin.shared import validation
from wikiplugin.sources import readers

from conftest import PLUGIN, cloud_on, git, posix, write

SECTIONS = "".join("## %s\nnot supported\n" % s for s in validation.SECTIONS)
OPS = ("search (required)", "read item (required)", "list posts (optional)", "list replies (optional)")
GROUPS = "cursor_groups:\n  - posts: list posts, list replies (cursor)\n"
COPILOT_ENV = {"COPILOT_CLI": "1"}
NEVER = "PowerShell(example-never-on-path *)"
BASE = ["search: mcp:ex_srv/search", "read item: mcp:ex_srv/read"]
NAMES = ["mcp__ex_srv__search", "mcp__ex_srv__read"]


def found(_):
    return "/bin/x"


def missing(_):
    return None


def sess(name, windows=False, which=found):
    return readers.Session(name, windows, which)


LOCAL, CLOUD, COPILOT = sess("claude-local"), sess("claude-cloud"), sess("copilot")


def items(key, lst):
    return "%s:\n%s" % (key, "".join("  - %s\n" % i for i in lst)) if lst else ""


def box_type(extra="", access="tools"):
    return ("---\ntype: notes-box\ntitle: Notes box\naccess: %s\nplatforms:\n  - linux\n  - macos\n  - windows\n"
            "cite_prefix: Notes\nstate:\n  - last_checked: date\n  - cursor: text\n%s%s---\n\n%s"
            % (access, items("operations", OPS), extra, SECTIONS))


def box(key, reader):
    return "---\nkey: %s\ntype: notes-box\nstate:\n  - last_checked\n%s---\n" % (key, items("reader", reader))


class Core:
    """A wiki with the local type notes-box, and a plugin folder whose
    connectors.md pairs ex_local with ex_cloud and ex_free with
    ex_freecloud: readers.select in-process."""

    def __init__(self, tmp_path, extra="", ops=OPS):
        self.root = posix(tmp_path / "w")
        self.plugin = posix(tmp_path / "plug")
        write(tmp_path / "plug/sources/connectors.md",
              "---\nservers:\n  - local=ex_local cloud=ex_cloud\n  - local=ex_free cloud=ex_freecloud\n---\n")
        self.c = posix(write(tmp_path / "w/.claude/sources/types/notes-box/SOURCE.md",
                             box_type(extra).replace(items("operations", OPS), items("operations", ops))))

    def select(self, reader, present, s=LOCAL):
        contract._cache.clear()
        f = posix(write("%s/box.md" % contract.instance_dir(self.root), box("box", reader)))
        return readers.select(self.root, self.plugin, f, self.c, s, set(present))

    def lines(self, reader, present, s=LOCAL):
        return readers.select_lines(self.select(reader, present, s))


@pytest.fixture
def core(tmp_path):
    return lambda extra="", ops=OPS: Core(tmp_path, extra, ops)


@pytest.mark.checks("sources-select/first-absent-second-present")
def test_first_absent_second_present(core):
    """The first candidate's tool is absent, the second's present: the
    second is selected; both present: the first, in binding order."""
    c = core()
    reader = ["search: mcp:ex_a/search", "search: mcp:ex_b/find", BASE[1]]
    assert c.lines(reader, ["mcp__ex_b__find", NAMES[1]]) == [
        "search: mcp__ex_b__find", "read item: mcp__ex_srv__read", "Probe: none"]
    assert c.lines(reader, ["mcp__ex_b__find", "mcp__ex_a__search", NAMES[1]])[0] == "search: mcp__ex_a__search"


@pytest.mark.parametrize("levels", [("required", "optional"), ("optional", "required")])
def test_operation_twice(core, levels):
    """An operation the contract lists twice is required when either item
    says so, whatever their order, and is picked once per item."""
    c = core(ops=(*("search (%s)" % v for v in levels), "read item (optional)"))
    assert c.select(BASE, NAMES).picked == [("search", NAMES[0]), ("search", NAMES[0]), ("read item", NAMES[1])]
    assert "'search' (required)" in (c.select(BASE, NAMES[1:]).out or "")


@pytest.mark.checks("sources-select/group-drops-whole")
def test_group_drops_whole(core):
    """A cursor group with a bound operation not present is out with all
    its operations, even the one whose tool is present."""
    c = core(GROUPS)
    reader = [*BASE, "list posts: mcp:ex_srv/posts", "list replies: mcp:ex_srv/replies"]
    sel = c.select(reader, [*NAMES, "mcp__ex_srv__replies"])
    assert sel.out is None and sel.picked == [("search", NAMES[0]), ("read item", NAMES[1])]
    assert [(g.name, g.op, g.field) for g in sel.groups_out] == [("posts", "list posts", "cursor")]
    assert readers.select_lines(sel) == ["search: mcp__ex_srv__search", "read item: mcp__ex_srv__read",
                                         "out: posts (list posts)", "Probe: none"]
    assert c.lines(reader, [*NAMES, "mcp__ex_srv__replies", "mcp__ex_srv__posts"])[2:4] == [
        "list posts: mcp__ex_srv__posts", "list replies: mcp__ex_srv__replies"]


@pytest.mark.checks("sources-select/required-absent")
def test_required_absent(core):
    c = core()
    assert c.lines(BASE, [NAMES[0]]) == [
        "no reader in this session (claude-local): 'read item' (required) has no item in this session's tool list"]
    assert c.lines(BASE, []) == [
        "no reader in this session (claude-local): none of its reader items is in this session's tool list"]


@pytest.mark.checks("sources-select/required-in-out-group")
def test_required_in_out_group(core):
    c = core("cursor_groups:\n  - items: read item, list posts (cursor)\n")
    reader = [*BASE, "list posts: mcp:ex_srv/posts"]
    assert c.lines(reader, NAMES) == [
        "out: items (list posts)",
        ("no reader in this session (claude-local): the cursor group 'items' is out ('list posts' has no item in "
         "this session's tool list) and holds 'read item' (required)")]


@pytest.mark.checks("sources-select/all-in-out-groups")
def test_all_in_out_groups(core):
    """A contract with no required operation: every operation present is in
    a cursor group that is out."""
    c = core(GROUPS, ops=("search (optional)", "list posts (optional)", "list replies (optional)"))
    reader = ["list posts: mcp:ex_srv/posts", "list replies: mcp:ex_srv/replies"]
    assert c.lines(reader, ["mcp__ex_srv__posts"]) == [
        "out: posts (list replies)",
        ("no reader in this session (claude-local): every operation in this session's tool list is in a cursor "
         "group that is out")]


@pytest.mark.checks("sources-select/probe")
@pytest.mark.parametrize("reader,present,probe", [
    ([*BASE, "list posts: mcp:ex_srv/posts"], [*NAMES, "mcp__ex_srv__posts"],
     "Probe: list posts: mcp__ex_srv__posts"),                    # the first probe op, bound and present
    ([*BASE, "list posts: mcp:ex_srv/posts"], NAMES, "Probe: search: mcp__ex_srv__search"),  # bound, absent
    (BASE, NAMES, "Probe: search: mcp__ex_srv__search"),             # not bound
], ids=["first", "bound-absent", "unbound"])
def test_probe(core, reader, present, probe):
    """The probe is the contract's first probe operation picked (an
    instance binding only the required operations probes the next one)."""
    assert core("probe: list posts, search\n").lines(reader, present)[-1] == probe


@pytest.mark.checks("sources-select/probe-none")
def test_probe_none(core):
    assert core().lines(BASE, NAMES)[-1] == "Probe: none"


@pytest.mark.checks("sources-select/surfaces")
def test_surfaces(core):
    """Each surface's names: claude-local the bound name (literal or mcp:),
    copilot an mcp: item's dashed name, never a literal; @copilot only in
    copilot; claude-cloud a paired literal under its cloud name."""
    c = core()
    lit = ["search: mcp__ex_lit__search", "read item: mcp__ex_lit__read"]
    lit_names = ["mcp__ex_lit__search", "mcp__ex_lit__read"]
    assert c.lines(lit, lit_names)[:2] == ["search: mcp__ex_lit__search", "read item: mcp__ex_lit__read"]
    assert c.lines(BASE, NAMES)[:2] == ["search: mcp__ex_srv__search", "read item: mcp__ex_srv__read"]
    assert c.lines(BASE, ["ex_srv-search", "ex_srv-read"], COPILOT)[:2] == [
        "search: ex_srv-search", "read item: ex_srv-read"]
    assert c.lines(BASE, NAMES, COPILOT)[-1].startswith("no reader in this session (copilot): none of")
    # A literal is never selected in Copilot, even under a name that matches its dashed form.
    both = [lit[0], "search: mcp:ex_cp/search @copilot", BASE[1]]
    assert c.lines(both, ["mcp__ex_lit__search", "ex_lit-search", "ex_cp-search", "ex_srv-read"], COPILOT)[:2] == [
        "search: ex_cp-search", "read item: ex_srv-read"]
    # @copilot: not in claude-local, even when its canonical name is present.
    cp_first = ["search: mcp:ex_cp/search @copilot", lit[0], BASE[1]]
    assert c.lines(cp_first, ["mcp__ex_cp__search", "mcp__ex_lit__search", NAMES[1]])[0] ==         "search: mcp__ex_lit__search"
    assert c.lines(cp_first, ["mcp__ex_cp__search", NAMES[1]])[0].startswith(
        "no reader in this session (claude-local): 'search' (required)")
    paired = ["search: mcp__ex_local__search", "read item: mcp__ex_local__read"]
    assert c.lines(paired, ["mcp__ex_cloud__search", "mcp__ex_cloud__read"], CLOUD)[:2] == [
        "search: mcp__ex_cloud__search", "read item: mcp__ex_cloud__read"]


@pytest.mark.checks("sources-select/cloud-order")
def test_cloud_order(core):
    """In claude-cloud the cloud name comes first: with both names present,
    the cloud name is selected; with only the bound one, that one."""
    c = core()
    reader = ["search: mcp:ex_local/search", "read item: mcp__ex_local__read"]
    allnames = ["mcp__ex_local__search", "mcp__ex_cloud__search", "mcp__ex_local__read", "mcp__ex_cloud__read"]
    assert c.lines(reader, allnames, CLOUD)[:2] == ["search: mcp__ex_cloud__search", "read item: mcp__ex_cloud__read"]
    assert c.lines(reader, ["mcp__ex_local__search", "mcp__ex_local__read"], CLOUD)[:2] == [
        "search: mcp__ex_local__search", "read item: mcp__ex_local__read"]
    assert readers.session_names(contract.reader_entry(reader[0]), LOCAL, {"ex_local": ("ex_cloud",)}) == [
        "mcp__ex_local__search"]


@pytest.mark.checks("sources-select/cloud-limited")
def test_cloud_limited(core, tmp_path):
    """A limited item in claude-cloud: unpaired, under its bound name; on a
    paired server bound free elsewhere in the wiki, under its cloud name;
    on a paired server bound free nowhere, not usable, so the next item of
    its operation is selected."""
    c = core()
    write(tmp_path / "w/.claude/sources/instances/other.md", box("other", ["search: mcp__ex_free__run", BASE[1]]))
    reader = ["search: mcp__ex_srv__run name=search", "read item: mcp:ex_free/run name=read"]
    assert c.lines(reader, ["mcp__ex_srv__run", "mcp__ex_freecloud__run"], CLOUD)[:2] == [
        "search: mcp__ex_srv__run name=search", "read item: mcp__ex_freecloud__run name=read"]
    reader = ["search: mcp__ex_local__run name=search", "search: mcp:ex_srv/search", BASE[1]]
    assert c.lines(reader, ["mcp__ex_cloud__run", "mcp__ex_local__run", *NAMES], CLOUD)[0] == \
        "search: mcp__ex_srv__search"


@pytest.mark.checks("sources-select/limit-carried")
def test_limit_carried(core):
    """A limit is carried into the printed item, in both spellings and in
    Copilot."""
    c = core()
    reader = ["search: mcp__ex_srv__run name=search", "read item: mcp:ex_srv/run name=read"]
    assert c.lines(reader, ["mcp__ex_srv__run"])[:2] == [
        "search: mcp__ex_srv__run name=search", "read item: mcp__ex_srv__run name=read"]
    assert c.lines(reader[1:] + ["search: mcp:ex_srv/run name=search"], ["ex_srv-run"], COPILOT)[:2] == [
        "search: ex_srv-run name=search", "read item: ex_srv-run name=read"]


@pytest.mark.checks("sources-select/shell-item")
@pytest.mark.parametrize("which", [found, missing], ids=["found", "not-found"])
def test_shell_item(core, which):
    """A shell item usable here is selected whether `which` finds its
    command or not (the probe or Check catches a missing one), with no name
    passed; in a cloud session it has no reader."""
    c = core("probe: search\n")
    reader = ["search: %s" % NEVER, "read item: %s" % NEVER]
    assert c.lines(reader, [], sess("claude-local", which=which)) == [
        "search: %s" % NEVER, "read item: %s" % NEVER, "Probe: search: %s" % NEVER]
    assert c.lines(reader, [], sess("copilot", which=which))[0] == "search: %s" % NEVER
    assert c.lines(reader, [], CLOUD) == [
        "no reader in this session (claude-cloud): %s" % readers.LOCAL_READER]


@pytest.mark.checks("sources-select/shell-not-found-shadows")
def test_shell_not_found_shadows(core):
    """A shell item not found on PATH is taken only when no later item of
    its operation is present; one found on PATH counts as present."""
    c = core()
    reader = ["search: Bash(example-nope-cli *)", "search: mcp:ex_srv/search", BASE[1]]
    nope = sess("claude-local", which=missing)
    assert c.lines(reader, NAMES, nope)[0] == "search: mcp__ex_srv__search"
    assert c.lines(reader, NAMES[1:], nope)[0] == "search: Bash(example-nope-cli *)"
    assert c.lines(reader, NAMES, LOCAL)[0] == "search: Bash(example-nope-cli *)"


# The command, through wiki.py's dispatcher.

@pytest.fixture
def wiki(tmp_path):
    """mk({key: text}, ctype): a git wiki with the local type notes-box
    (extra frontmatter ctype) and these instances, cloud sessions on (the
    claude-cloud cases)."""
    def mk(files, ctype=""):
        w = tmp_path / "sw"
        git(tmp_path, "init", "-q", "sw")
        cloud_on(w)
        write(w / "CLAUDE.md", "# W\n")
        write(w / ".claude/sources/types/notes-box/SOURCE.md", box_type(ctype))
        write(w / ".claude/sources/types/notes-dir/SOURCE.md",
              box_type().replace("notes-box", "notes-dir").replace("access: tools", "access: filesystem")
              .replace(items("operations", OPS), ""))
        for k, text in files.items():
            write(w / ".claude/sources/instances" / (k + ".md"), text)
        return w
    return mk


def run(cli, w, *args, env=None):
    r = cli("sources", "select", *args, cwd=w, env=env)
    return r.rc, r.out.decode("utf-8", "surrogateescape").replace("\r", ""), \
        r.err.decode("utf-8", "surrogateescape").replace("\r", "")


@pytest.mark.checks("sources-select/command")
def test_command(cli, wiki):
    """Exit 0 with the selection; exit 4 with the no-reader line on
    stdout, nothing on stderr; zero names allowed."""
    w = wiki({"box": box("box", [*BASE, "list posts: mcp:ex_srv/posts"])}, "probe: list posts, search\n" + GROUPS)
    rc, o, e = run(cli, w, "box", *NAMES, "mcp__ex_srv__posts", "ex_srv-read", "mcp__other__x")
    assert (rc, e) == (0, ""), (o, e)
    assert o == ("search: mcp__ex_srv__search\nread item: mcp__ex_srv__read\nlist posts: mcp__ex_srv__posts\n"
                 "Probe: list posts: mcp__ex_srv__posts\n")
    rc, o, e = run(cli, w, "box", *NAMES)
    assert (rc, e) == (0, "") and o.endswith("out: posts (list posts)\nProbe: search: mcp__ex_srv__search\n"), o
    rc, o, e = run(cli, w, "box", "ex_srv-search", "ex_srv-read", env=COPILOT_ENV)
    assert (rc, e) == (0, "") and o.startswith("search: ex_srv-search\nread item: ex_srv-read\n"), o
    rc, o, e = run(cli, w, "box", NAMES[0])
    assert (rc, e) == (4, ""), (o, e)
    assert o == ("out: posts (list posts)\nno reader in this session (claude-local): 'read item' (required) has "
                 "no item in this session's tool list\n")
    rc, o, e = run(cli, w, "box")
    assert (rc, e) == (4, "") and o.endswith(": none of its reader items is in this session's tool list\n"), o


@pytest.mark.checks("sources-select/command-cloud")
def test_command_cloud(cli, wiki):
    """Through the command in claude-cloud: an unpaired server under its
    bound name; without its names, no reader there."""
    w = wiki({"box": box("box", BASE)})
    env = {"CLAUDE_CODE_REMOTE": "true"}
    rc, o, e = run(cli, w, "box", *NAMES, env=env)
    assert (rc, o, e) == (0, "search: mcp__ex_srv__search\nread item: mcp__ex_srv__read\nProbe: none\n", ""), (o, e)
    rc, o, e = run(cli, w, "box", "ex_srv-search", env=env)
    assert (rc, e) == (4, "") and o.startswith("no reader in this session (claude-cloud): "), (o, e)


@pytest.mark.checks("sources-select/cloud-rules-missing")
def test_command_cloud_rules_missing(cli, wiki):
    """In claude-cloud an instance bound on a paired connector (the plugin's
    connectors.md: the one case that can't use a made-up server) whose cloud
    rules the wiki's settings lack is refused as show stops it: exit 1, show's
    Check needed line, before any reader call. With the rules, or locally,
    it selects."""
    gm = "mcp__claude_ai_Gmail__"
    w = wiki({"box": box("box", ["search: %ssearch_threads" % gm, "read item: %sget_thread" % gm])})
    cloud = ["mcp__Gmail__search_threads", "mcp__Gmail__get_thread"]
    env = {"CLAUDE_CODE_REMOTE": "true"}
    rc, o, e = run(cli, w, "box", *cloud, env=env)
    assert (rc, o) == (1, ""), (o, e)
    assert e.startswith('sources: Check needed: cloud rules missing from .claude/settings.json: '
                        '"mcp__Gmail__search_threads" "mcp__Gmail__get_thread"; run {wiki} sources settings '
                        "in a local session"), e
    rc, o, e = run(cli, w, "box", gm + "search_threads", gm + "get_thread")
    assert (rc, e) == (0, "") and o.startswith("search: %ssearch_threads\n" % gm), (o, e)
    s = cli("sources", "settings", cwd=w).out.decode()
    write(w / ".claude/settings.json", s[s.index("{"):s.index("\n}\n") + 3])
    rc, o, e = run(cli, w, "box", *cloud, env=env)
    assert (rc, e) == (0, "") and o.startswith("search: mcp__Gmail__search_threads\n"), (o, e)


@pytest.mark.checks("sources-select/cloud-name-list")
@pytest.mark.parametrize("server,tools", [
    pytest.param("claude_ai_Microsoft_365", ("teams_list_channels", "read_resource"), id="microsoft-365"),
    pytest.param("claude_ai_Atlassian_MCP", ("searchJiraIssuesUsingJql", "getJiraIssue"), id="atlassian"),
])
def test_command_cloud_name_list(cli, wiki, server, tools):
    """A connector with several cloud names (the plugin's connectors.md):
    in claude-cloud each of them selects, the hyphen spelling as the
    underscore one, each matched exactly."""
    t = "mcp__%s__" % server
    w = wiki({"box": box("box", ["search: %s%s" % (t, tools[0]), "read item: %s%s" % (t, tools[1])])})
    s = cli("sources", "settings", cwd=w).out.decode()
    write(w / ".claude/settings.json", s[s.index("{"):s.index("\n}\n") + 3])
    env = {"CLAUDE_CODE_REMOTE": "true"}
    cloud = server[len("claude_ai_"):]
    for c in (cloud, cloud.replace("_", "-")):
        rc, o, e = run(cli, w, "box", *("mcp__%s__%s" % (c, x) for x in tools), env=env)
        assert (rc, e) == (0, "") and o == "search: mcp__%s__%s\nread item: mcp__%s__%s\nProbe: none\n" % (
            c, tools[0], c, tools[1]), (c, o, e)
    rc, o, e = run(cli, w, "box", *("mcp__%sX__%s" % (cloud.replace("_", "-"), x) for x in tools), env=env)
    assert (rc, e) == (4, "") and o.startswith("no reader in this session (claude-cloud): "), (o, e)


@pytest.mark.checks("sources-select/surface-no-reader")
def test_surface_no_reader(cli, wiki):
    """A binding of literals only, in Copilot: no reader in this session
    whatever names are passed (view's reason), exit 4."""
    w = wiki({"box": box("box", ["search: mcp__ex_lit__search", "read item: mcp__ex_lit__read"])})
    rc, o, e = run(cli, w, "box", "ex_lit-search", "ex_lit-read", env=COPILOT_ENV)
    assert (rc, o, e) == (4, "no reader in this session (copilot): none of its reader items can be used here\n", "")


@pytest.mark.checks("sources-select/refusals")
@pytest.mark.parametrize("args,msg", [
    ((), "usage: {wiki} sources select <key> [<name>...]"),
    (("box", NAMES[0], ""), "usage: {wiki} sources select <key> [<name>...]"),
    (("raw",), "source 'raw' is built in; it has no reader to select."),
    (("a?b",), "invalid key 'a?b'"),
    (("nosuch",), "no source 'nosuch' in this wiki"),
    (("bad", "x"), "source 'bad' doesn't validate:"),
    (("dir",), "source 'dir' (type notes-dir) has no reader to select (access: filesystem)."),
    (("unbound", NAMES[0]), "source 'unbound' has no reader binding yet; its Check runs /wiki:bind-reader unbound."),
], ids=["usage", "empty-name", "raw", "invalid-key", "unknown", "invalid", "not-tools", "unbound"])
def test_refusals(cli, wiki, args, msg):
    w = wiki({"box": box("box", BASE), "bad": box("bad", ["search: mcp:ex_srv/search"]).replace("key: bad", "key: x"),
              "dir": "---\nkey: dir\ntype: notes-dir\nstate:\n  - last_checked\n---\n",
              "unbound": box("unbound", [])})
    rc, o, e = run(cli, w, *args)
    assert (rc, o) == (1, ""), (o, e)
    assert e.startswith("sources: " + msg), e


@pytest.mark.checks("sources/select-refused-no-root")
def test_refused_no_root(cli, wiki, tmp_path):
    """An access: filesystem instance none of whose roots is on this machine
    (issue #248): refused as not available here, with the neutral fix line,
    before the access refusal; with a root here, the access refusal."""
    dirf = "---\nkey: dir\ntype: notes-dir\nroots:\n  - %s\nstate:\n  - last_checked\n---\n"
    w = wiki({"dir": dirf % posix(tmp_path / "nowhere")})
    rc, o, e = run(cli, w, "dir")
    assert (rc, o, e) == (1, "", ("sources: source 'dir' (type notes-dir) isn't available here: no root is on this "
                                  "machine.\nTo use it here, add this machine's path to its roots: (drafted, installed "
                                  "with {wiki} install-source-file, committed); see {wiki} sources contract notes-dir.\n")), e
    write(w / ".claude/sources/instances/dir.md", dirf % posix(tmp_path))
    rc, o, e = run(cli, w, "dir")
    assert (rc, o, e) == (1, "", ("sources: source 'dir' (type notes-dir) has no reader to select "
                                  "(access: filesystem).\n")), e


@pytest.mark.checks("sources/probe-direct-call")
def test_text_probe_is_a_direct_call():
    """reader-selection.md: `select` runs once per list of names and calls no
    tool; the probe is the next step, a direct tool call; a probe counts as
    failed only with what the call returned."""
    text = (PLUGIN / "skills" / "ingest" / "reader-selection.md").read_text(encoding="utf-8")
    select = next(ln for ln in text.splitlines() if ln.startswith("2. **Select.**"))
    probe = next(ln for ln in text.splitlines() if ln.startswith("3. **Probe.**"))
    assert "run it again only with a changed list of names" in select and "it calls none" in select
    assert "a tool you call directly, by the name printed" in probe
    assert "not through the shell, and not by running `select` again" in probe
    assert "After `select` exits 0, this call is your next step" in probe
    assert "only with the error or denial the call returned" in probe
