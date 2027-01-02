"""The session surface in `sources` and `install-source-file` (readers.py,
reader_checks.py; docs/adr.md, 11, 17, 20): `list`, `show` and `due` for
an instance with no reader in this session (claude-local, claude-cloud or
copilot, set through env=), what `show` prints of mcp: items, cursor
groups, a probe and reader notes, the settings rules of mcp: items, and
what install-source-file refuses (a new GitHub item, a Copilot name
collision, a bad plugin reader key) or notes (an item that needs a newer
wiki plugin). Every case runs in-process (docs/adr.md, 6). Made-up servers
only; shell items name a command that is on no PATH, so nothing here
depends on the machine (their states are test_readers.py's)."""

import pytest
import wiki as wiki_py
from wikiplugin.shared import validation, wiki_settings
from wikiplugin.sources import install_source, sources

from conftest import GMAIL_READER, PLUGIN_BASH, call_main, cloud_on, git, posix, write

COPILOT = {"COPILOT_CLI": "1"}
CLOUD = {"CLAUDE_CODE_REMOTE": "true"}
JIRA = ("search: mcp:example_srv/search_issues", "read issue: mcp:example_srv/get_issue",
        "list comments: mcp:example_srv/list_comments")
NONE_HERE = "no reader in this session (%s): none of its reader items can be used here"
BOX_OPS = ("search (required)", "read item (required)", "list posts (optional)", "list replies (optional)")
SECTIONS = "".join("## %s\nnot supported\n" % s for s in validation.SECTIONS)
NEVER = "PowerShell(example-never-on-path *)"


def items(key, lst):
    return "%s:\n%s" % (key, "".join("  - %s\n" % i for i in lst)) if lst else ""


def jira(key, reader, deny=()):
    return ("---\nkey: %s\ntype: jira\nsite: example.atlassian.net\nscopes:\n  - s | project = ABC\nstate:\n"
            "  - last_checked\n%s%s---\n" % (key, items("reader", reader), items("reader_deny", deny)))


def box(key, reader, extra="", body=""):
    """An instance of the local type notes-box."""
    return "---\nkey: %s\ntype: notes-box\nstate:\n  - last_checked\n%s%s---\n%s" % (
        key, items("reader", reader), extra, body)


def box_type(extra=""):
    return ("---\ntype: notes-box\ntitle: Notes box\naccess: tools\nplatforms:\n  - linux\n  - macos\n  - windows\n"
            "cite_prefix: Notes\nstate:\n  - last_checked: date\n  - cursor: text\n%s%s---\n\n%s"
            % (items("operations", BOX_OPS), extra, SECTIONS))


@pytest.fixture
def wiki(tmp_path):
    """mk({key: text}): a git wiki with the local type notes-box and these
    instances, cloud sessions on (the surfaces' cloud names)."""
    def mk(files, ctype=""):
        w = tmp_path / "sw"
        git(tmp_path, "init", "-q", "sw")
        cloud_on(w)
        write(w / "CLAUDE.md", "# W\n")
        write(w / ".claude/sources/types/notes-box/SOURCE.md", box_type(ctype))
        for k, text in files.items():
            write(w / ".claude/sources/instances" / (k + ".md"), text)
        return w
    return mk


def src(cli, w, *args, env=None):
    r = cli("sources", *args, cwd=w, env=env)
    return r.rc, r.merged.decode("utf-8", "surrogateescape").replace("\r", "")


def avail(o, k):
    return next(ln for ln in o.split("\n") if ln.startswith("- %s:" % k)).split("available here: ")[1]


def test_plugin_tools_in_the_cloud(cli, wiki):
    """A plugin's MCP tool (mcp__plugin_…) keeps its name in the cloud
    when the environment loads the plugin: show says so instead of
    `unknown`, and select in claude-cloud takes it under its bound name."""
    pre = "mcp__plugin_example_example__"
    tool = pre + "get_issue"
    w = wiki({"tracker": jira("tracker", tuple("%s: %s%s" % (op, pre, t) for op, t in (
        ("search", "search_issues"), ("read issue", "get_issue"), ("list comments", "list_comments"))))})
    rc, o = src(cli, w, "show", "tracker", env=CLOUD)
    assert rc == 0, o
    assert "- read issue: %s; cloud: the same, if the cloud environment loads the plugin\n" % tool in o, o
    assert "unknown (no pair" not in o, o
    rc, o = src(cli, w, "select", "tracker", *(pre + t for t in ("search_issues", "get_issue", "list_comments")),
                env=CLOUD)
    assert rc == 0 and "read issue: %s\n" % tool in o, o


@pytest.mark.checks("sources-surface/mcp-local", "sources-surface/mcp-copilot")
def test_mcp_items(cli, wiki):
    """mcp: items are configured, unverified in claude-local (show names the
    canonical tool and its Copilot name) and, since J2 (the guard knows
    their Copilot names), in a copilot session too."""
    w = wiki({"tracker": jira("tracker", JIRA)})
    rc, o = src(cli, w, "list")
    assert rc == 0 and avail(o, "tracker") == "yes, last checked: no sync-log", o
    rc, o = src(cli, w, "show", "tracker")
    head = o.split("=====")[0]
    assert rc == 0, o
    assert "Reader surface (this session: local): call each reader tool under its bound name." in head, o
    assert ("- search: mcp:example_srv/search_issues (mcp__example_srv__search_issues); cloud: unknown "
            "(no pair in the plugin's sources/connectors.md)\n") in head, o
    assert "Reader items in this session (claude-local):\n" in head, o
    assert ("- read issue: mcp:example_srv/get_issue: configured, unverified; Copilot: example_srv-get_issue\n"
            in head), o

    rc, o = src(cli, w, "list", env=COPILOT)
    assert rc == 0 and avail(o, "tracker") == "yes, last checked: no sync-log", o
    rc, o = src(cli, w, "show", "tracker", env=COPILOT)
    assert rc == 0 and "Reader items in this session (copilot):\n" in o, o
    assert "- read issue: mcp:example_srv/get_issue: configured, unverified; Copilot: example_srv-get_issue\n" in o, o
    rc, o = src(cli, w, "due", env=COPILOT)
    assert rc == 0 and "- tracker: never checked (first ingest: /wiki:ingest tracker)\n" in o, o
    assert "no reader in this session" not in o, o


@pytest.mark.checks("sources-surface/literal-copilot")
def test_literal_copilot(cli, wiki):
    """Claude tool names (literal mcp__ items) are not usable in Copilot."""
    w = wiki({"gmail": "---\nkey: gmail\ntype: gmail\nlabels: Test\nstate:\n  - last_checked\n"
                       + GMAIL_READER + "---\n"})
    assert avail(src(cli, w, "list")[1], "gmail").startswith("yes"), w
    rc, o = src(cli, w, "list", env=COPILOT)
    assert avail(o, "gmail").startswith("no (%s)" % (NONE_HERE % "copilot")), o
    rc, o = src(cli, w, "show", "gmail", env=COPILOT)
    assert rc == 1 and "isn't available in this session: %s." % (NONE_HERE % "copilot") in o, o


@pytest.mark.checks("sources-surface/shell-copilot")
def test_shell_copilot(cli, wiki):
    """A shell item stays usable in Copilot; show prints no Reader surface
    line there (J2's), but each item's state. Locally the surface line
    comes, and, as proton-files has a probe, each item's state and the
    probe too (the local no-probe case: test_readers.py's
    test_show_lines_copilot_and_probe_only)."""
    w = wiki({"drive": "---\nkey: drive\ntype: proton-files\nroots:\n  - /my-files/alpha\nstate:\n  - last_checked\n"
                       + items("reader", ["%s: %s" % (o, NEVER) for o in
                                          ("changed since", "list folder", "info", "size", "download")]) + "---\n"})
    rc, o = src(cli, w, "show", "drive", env=COPILOT)
    head = o.split("=====")[0]
    assert rc == 0 and "Reader surface" not in head, o
    assert "Reader items in this session (copilot):\n" in head, o
    assert "- info: %s: configured, unverified (example-never-on-path not found on PATH)\n" % NEVER in head, o
    rc, o = src(cli, w, "show", "drive")
    head = o.split("=====")[0]
    assert rc == 0 and "Reader surface (this session: local)" in head, o
    assert "Reader items in this session (claude-local):\n" in head, o
    assert "\nProbe: changed since (the contract's probe: status, changed since)\n" in head, o


@pytest.mark.checks("sources-surface/copilot-only-required")
def test_copilot_marker_required(cli, wiki):
    """A required operation bound only with @copilot has no reader in
    claude-local."""
    reader = ["search: mcp:example_srv/search_issues @copilot"] + list(JIRA[1:])
    w = wiki({"tracker": jira("tracker", reader)})
    why = "no reader in this session (claude-local): 'search' (required) has no reader item usable here"
    rc, o = src(cli, w, "list")
    assert avail(o, "tracker") == "no (%s), last checked: no sync-log" % why, o
    rc, o = src(cli, w, "due")
    assert "- tracker: %s\n" % why in o, o
    rc, o = src(cli, w, "show", "tracker")
    assert (rc, o) == (1, "sources: source 'tracker' (type jira) isn't available in this session: %s.\n" % why)


def pair_plugin(tmp_path):
    """A plugin folder whose connectors.md pairs ex_local with ex_cloud."""
    write(tmp_path / "plug/sources/connectors.md", "---\nservers:\n  - local=ex_local cloud=ex_cloud\n---\n")
    return posix(tmp_path / "plug")


def srcp(w, plug, *args, env=None):
    """sources in-process with plugin folder plug."""
    r = call_main(sources.main, ["--plugin", plug, *args], cwd=w, env=env)
    return r.rc, r.merged.decode("utf-8", "surrogateescape").replace("\r", "")


@pytest.mark.checks("sources-surface/paired-limited-only-cloud")
def test_paired_limited_only_cloud(tmp_path, wiki):
    """In the cloud, a required operation bound only with a limit on a
    paired server is not usable (the cloud name is denied): no reader there;
    locally it is."""
    plug = pair_plugin(tmp_path)
    w = wiki({"box": box("box", ["search: mcp:ex_local/run name=search", "read item: mcp:ex_local/read"])})
    why = "no reader in this session (claude-cloud): 'search' (required) has no reader item usable here"
    rc, o = srcp(w, plug, "list")
    assert avail(o, "box").startswith("yes"), o
    rc, o = srcp(w, plug, "list", env=CLOUD)
    assert avail(o, "box") == "no (%s), last checked: no sync-log" % why, o
    rc, o = srcp(w, plug, "due", env=CLOUD)
    assert "- box: %s\n" % why in o.split("Skipped")[1], o
    rc, o = srcp(w, plug, "show", "box", env=CLOUD)
    assert (rc, o) == (1, "sources: source 'box' (type notes-box) isn't available in this session: %s.\n" % why)


BAD_PROBE = "probe must end in a required operation (its last, 'list posts', is optional)"
BAD_GROUP = "cursor group 'posts' names 'nosuch', which isn't an operation of the contract"
BAD_TYPE = "probe: search, list posts\ncursor_groups:\n  - posts: list posts, nosuch (cursor)\n"


@pytest.mark.checks("sources-surface/contract-probe-groups")
def test_contract_probe_groups(cli, wiki):
    """`sources contract` reports a bad probe and a bad cursor group."""
    w = wiki({}, ctype=BAD_TYPE)
    rc, o = src(cli, w, "contract", "notes-box")
    assert rc == 0 and "WARNING: contract does not validate:\n" in o, o
    assert BAD_PROBE in o and BAD_GROUP in o, o


@pytest.mark.checks("sources-surface/probe-groups-notes")
def test_probe_groups_notes(cli, wiki):
    """A local type with a probe and a cursor group: show prints the probe,
    the group that is out (its only list posts item is @copilot) and the
    reader notes of the usable items' server; the instance stays available."""
    reader = ["search: mcp:example_srv/search", "read item: mcp:example_srv/read",
              "list posts: mcp:other_srv/list_posts @copilot", "list replies: mcp:example_srv/list_replies"]
    body = ("\n## Reader\n\n### mcp:example_srv\n\nPass the box id.\n\n### mcp:other_srv\n\nNot shown.\n")
    w = wiki({"box": box("box", reader, body=body)},
             ctype="probe: read item, search\ncursor_groups:\n  - posts: list posts, list replies (cursor)\n")
    rc, o = src(cli, w, "list")
    assert avail(o, "box").startswith("yes"), o
    rc, o = src(cli, w, "show", "box")
    head = o.split("=====")[0]
    assert rc == 0, o
    assert ("- list posts: mcp:other_srv/list_posts @copilot: not usable (@copilot: a server only Copilot has); "
            "Copilot: other_srv-list_posts\n") in head, o
    assert ("Cursor group 'posts' isn't used in this session: 'list posts' has no usable reader item; its state "
            "field cursor stays untouched.\nProbe: read item (the contract's probe: read item, search)\n"
            "Reader notes (### mcp:example_srv):\nPass the box id.\n\n") in head, o
    assert "Not shown." not in head, o


@pytest.mark.checks("sources-surface/settings-mcp")
def test_settings_mcp(tmp_path, wiki):
    """`settings --key`: an mcp: item gives its local rule and, for a paired
    server, the cloud one; an @copilot item gives no rule."""
    plug = pair_plugin(tmp_path)
    w = wiki({"box": box("box", ["search: mcp:ex_local/search", "read item: mcp:ex_local/read @copilot"])})
    rc, o = srcp(w, plug, "settings", "notes-box", "--key", "box")
    assert rc == 0, o
    assert '"mcp__ex_local__search"' in o and '"mcp__ex_cloud__search"' in o, o
    assert "__read" not in o, o
    assert wiki_settings.SETTINGS_CLOUD in o, o


FORBID = ["mcp:ex_srv/purge", "mcp:ex_cp/wipe @copilot", "mcp__ex_lit__drop", NEVER]
ODD = ["mcp:ex_s/t name=x", "mcp:ex_s/u @future", "mcp:ex__b/c", "mcp:ex_srv"]  # don't parse: kept as written


@pytest.mark.checks("sources-surface/settings-forbidden-mcp")
def test_settings_forbidden_mcp(tmp_path, wiki):
    """A contract's forbidden_tools mcp: item gives its Claude rule (none
    for @copilot); literal and shell items, and an mcp: item that doesn't
    parse, stay as written; check-settings asks for the same rules."""
    plug = pair_plugin(tmp_path)
    w = wiki({"box": box("box", ["search: mcp:ex_local/search", "read item: mcp:ex_local/read"])},
             ctype=items("forbidden_tools", FORBID + ODD))
    for args in (["settings", "notes-box"], ["settings", "notes-box", "--key", "box"], ["settings"]):
        rc, o = srcp(w, plug, *args)
        assert rc == 0, o
        deny = o[o.index('"deny"'):o.index("\n}\n")]
        for r in ("mcp__ex_srv__purge", "mcp__ex_lit__drop", NEVER, *ODD):
            assert '"%s"' % r in deny, (args, o)
        assert "mcp:ex_srv/purge" not in o and "wipe" not in o, (args, o)
    sjson = o[o.index("{"):o.index("\n}\n") + 3]
    write(w / ".claude/settings.json", sjson)
    rc, o = srcp(w, plug, "check-settings", env={"HOME": posix(tmp_path / "home")})
    assert "missing: none" in o, o
    write(w / ".claude/settings.json", sjson.replace('      "mcp__ex_srv__purge",\n', ""))
    rc, o = srcp(w, plug, "check-settings", env={"HOME": posix(tmp_path / "home")})
    assert rc == 1 and "mcp__ex_srv__purge" in o and "missing: none" not in o, o


# install-source-file's check step, in-process.

def check(w, tmp_path, target, text):
    scratch = tmp_path / ("scratch-%s" % target.replace("/", "-"))
    write(scratch / "pasted", text)
    r = call_main(install_source.main, ["--plugin", PLUGIN_BASH, "check", target, posix(scratch)], cwd=w,
                  env={"HOME": posix(tmp_path / "home")})
    return r.rc, r.merged.decode("utf-8", "surrogateescape")


BOX_OK = ["search: mcp:ex_a/search", "read item: mcp:ex_a/read"]


@pytest.mark.checks("sources-surface/install-newer-note")
def test_install_newer_note(tmp_path, wiki):
    w = wiki({})
    rc, o = check(w, tmp_path, "instances/box.md", box("box", [*BOX_OK, "search: future:find"]))
    assert rc == 0, o
    assert ("Note:\n  - reader item 'search: future:find' needs a newer wiki plugin: this copy can't use it, and "
            "never uses it (a typo such as 'mpc:' reads the same way)\n") in o, o


@pytest.mark.checks("sources-surface/install-github")
def test_install_github(tmp_path, wiki):
    """A new item naming a GitHub server is refused; one the installed file
    already has stays through an unrelated edit."""
    gh = "search: mcp:My_GitHub_srv/search"
    w = wiki({"old": box("old", [gh, BOX_OK[1]])})
    rc, o = check(w, tmp_path, "instances/box.md", box("box", [*BOX_OK, gh], extra=items("reader_deny", [
        "mcp__github_x__delete"])))
    assert rc == 1, o
    assert "reader item '%s' names a GitHub server" % gh in o, o
    assert "reader_deny item 'mcp__github_x__delete' names a GitHub server" in o, o
    rc, o = check(w, tmp_path, "instances/old.md", box("old", [gh, BOX_OK[1], "list posts: mcp:ex_a/posts"]))
    assert rc == 0, o


@pytest.mark.checks("sources-surface/install-collision")
def test_install_collision(tmp_path, wiki):
    w = wiki({"a": box("a", ["search: mcp:ex-a/b", BOX_OK[1]])})
    rc, o = check(w, tmp_path, "instances/b.md", box("b", ["search: mcp:ex/a-b", BOX_OK[1]]))
    assert rc == 1 and "mcp:ex/a-b and mcp:ex-a/b both have the Copilot name ex-a-b; rename one server" in o, o


@pytest.mark.checks("sources-surface/install-plugin-withdrawn")
def test_install_plugin_withdrawn(tmp_path, wiki):
    """The withdrawn plugin: form: its items, malformed or not, read as
    needing a newer wiki plugin, and its reader_plugin and reader_script
    keys are ignored (once errors that refused the install)."""
    w = wiki({})
    text = box("box", [*BOX_OK, "search: plugin:find", "read item: plugin:Bad name=x"],
               extra="reader_plugin: wiki@example-tools\nreader_script: /scripts/read.ps1\n")
    rc, o = check(w, tmp_path, "instances/box.md", text)
    assert rc == 0, o
    assert "reader item 'search: plugin:find' needs a newer wiki plugin" in o, o
    assert "reader item 'read item: plugin:Bad name=x' needs a newer wiki plugin" in o, o
    assert "reader_plugin" not in o and "reader_script" not in o, o


@pytest.mark.checks("sources-surface/install-contract-probe-groups")
def test_install_contract_probe_groups(tmp_path, wiki):
    """A local type's SOURCE.md with a bad probe and cursor group is refused."""
    w = wiki({})
    rc, o = check(w, tmp_path, "types/notes-box/SOURCE.md", box_type(BAD_TYPE))
    assert rc == 1 and BAD_PROBE in o and BAD_GROUP in o, o
    rc, o = check(w, tmp_path, "types/notes-box/SOURCE.md",
                  box_type("probe: list posts, search\ncursor_groups:\n  - posts: list posts, list replies (cursor)\n"))
    assert rc == 0, o


def terminal(w, tmp_path, target, text):
    """The whole install-source-file flow (wiki.py's dispatcher), answered y."""
    r = call_main(wiki_py.main, ["install-source-file", target], cwd=w, input=text.encode(),
                  env={"HOME": posix(tmp_path / "home"), "CLAUDECODE": None, "WIKI_INSTALL_ANSWER": "y"})
    return r.rc, r.merged.decode("utf-8", "surrogateescape").replace("\r", "")


@pytest.mark.checks("sources-surface/install-flow")
def test_install_flow(tmp_path, wiki):
    """Through the terminal flow: a GitHub item refused, nothing written; a
    newer-form item installed with its Note."""
    w = wiki({})
    dest = w / ".claude/sources/instances/box.md"
    rc, o = terminal(w, tmp_path, "instances/box.md", box("box", [*BOX_OK, "search: mcp:github_srv/find"]))
    assert rc == 1 and "reader item 'search: mcp:github_srv/find' names a GitHub server" in o, o
    assert not dest.exists()
    rc, o = terminal(w, tmp_path, "instances/box.md", box("box", [*BOX_OK, "search: future:find"]))
    assert rc == 0 and "Note:\n  - reader item 'search: future:find' needs a newer wiki plugin" in o, o
    assert "Install it? [y/N] y\n" in o and "Installed .claude/sources/instances/box.md." in o, o
    assert dest.read_text(encoding="utf-8") == box("box", [*BOX_OK, "search: future:find"])
