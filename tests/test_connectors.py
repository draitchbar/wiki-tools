"""Connector names per surface (docs/adr.md, 17): the pair table
plugins/wiki/sources/connectors.md, each binding rule under its cloud name
in the settings rules (a tool bound with a limit denied there), the
refusal of a binding that names one connector under both names, a broken
table, and `sources show`'s cloud names. check-settings' cloud-name
lines on the test wiki are in test_reader_binding.py. Every case runs
in-process in both modes; the tests marked boundary also run in the call
form, and test_boundary_internal_error and the install tests always do
(docs/adr.md, 6)."""


import sys

import pytest

import sources
import sourcelib
import wiki_check
from wiki_settings import CLOUD_NOTE
from conftest import (GMAIL_DENY, GMAIL_OPS, GMAIL_T, PLUGIN, SCRIPTS_P, TESTS, call_main, cloud_on, copytree, git,
                      home_env,
                      msys, posix, reset_modules, write)

P = posix(PLUGIN)
GC = "mcp__Gmail__"
AT, AC, AH = "mcp__claude_ai_Atlassian_MCP__", "mcp__Atlassian_MCP__", "mcp__Atlassian-MCP__"
MT, MC, MH = "mcp__claude_ai_Microsoft_365__", "mcp__Microsoft_365__", "mcp__Microsoft-365__"
GD = "mcp__claude_ai_Google_Drive__"
GMAIL = posix(PLUGIN / "sources/gmail/SOURCE.md")
JIRA_OK = ["search: %ssearchJiraIssuesUsingJql", "read issue: %sgetJiraIssue", "list comments: %slistJiraIssueComments"]
BOTH = "name one connector under both its local name"
# The user's installer in the call form, the content on stdin.
ISF = [sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py", "install-source-file"]
SHELL = "Bash(bash ~/.claude/skills/example-drive/drive.sh *)"


@pytest.fixture(autouse=True)
def _fresh():
    reset_modules()
    yield
    reset_modules()


def pairs():
    return sourcelib.connector_pairs(P)


def jira(key, t, extra=(), deny=()):
    """A jira instance file's text, its required operations bound with prefix t."""
    reader = [r % t for r in JIRA_OK] + list(extra)
    return ("---\nkey: %s\ntype: jira\nsite: example.atlassian.net\nscopes:\n  - s | project = ABC\nstate:\n"
            "  - last_checked\nreader:\n%s" % (key, "".join("  - %s\n" % r for r in reader))
            + ("reader_deny:\n" + "".join("  - %s\n" % r for r in deny) if deny else "") + "---\n")


def gmail(prefix, key="gmail"):
    """A gmail instance bound with one prefix (GMAIL_T, or a cloud one)."""
    return ("---\nkey: %s\ntype: gmail\nlabels: Receipts\nstate:\n  - last_checked\nreader:\n" % key
            + "".join("  - %s: %s%s\n" % (o, prefix, t) for o, t in GMAIL_OPS.items())
            + "reader_deny:\n" + "".join("  - %s%s\n" % (prefix, t) for t in GMAIL_DENY) + "---\n")


def wiki(tmp_path, name, files):
    """A wiki folder with these instance files ({key: text}), no git."""
    w = tmp_path / name
    for k, text in files.items():
        write(w / ".claude/sources/instances" / (k + ".md"), text)
    return posix(w)


def gw(tmp_path, name="gw"):
    """A git copy of the test wiki."""
    w = copytree(TESTS / "guard-wiki", tmp_path / name)
    git(w, "init", "-q")
    return w


def empty_home(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    return dict(home_env(posix(home)), HOME=posix(home))


# --- the table ---------------------------------------------------------------

def test_shipped_table():
    assert list(pairs().items()) == [("claude_ai_Gmail", ("Gmail",)),
                                     ("claude_ai_Microsoft_365", ("Microsoft_365", "Microsoft-365")),
                                     ("claude_ai_Atlassian_MCP", ("Atlassian_MCP", "Atlassian-MCP"))]


def test_cloud_list(tmp_path):
    """cloud= takes a comma-separated list, each name kept as written."""
    p = tmp_path / "plugin"
    write(p / "sources/connectors.md", _table(["local=a_b cloud=A_B,A-B", "local=c cloud=C"]))
    assert sourcelib.connector_pairs(posix(p)) == {"a_b": ("A_B", "A-B"), "c": ("C",)}


def _table(items):
    return "---\nservers:\n" + "".join("  - %s\n" % i for i in items) + "---\n"


@pytest.mark.parametrize("text,want", [
    pytest.param(_table(["local=a"]), "servers item 'local=a' must be 'local=<server> cloud=<server>[,<server>...]'",
                 id="connectors/bad-item"),
    pytest.param(_table(["local=a__b cloud=c"]), "servers item 'local=a__b cloud=c' must be", id="double-underscore"),
    pytest.param(_table(["local=_a cloud=c"]), "servers item 'local=_a cloud=c' must be", id="leading-underscore"),
    pytest.param(_table(["local=a cloud=b", "local=a cloud=c"]), "server 'a' is listed twice", id="dup-local"),
    pytest.param(_table(["local=a cloud=c", "local=b cloud=c"]), "server 'c' is listed twice", id="dup-cloud"),
    pytest.param(_table(["local=a cloud=b", "local=b cloud=c"]), "server 'b' is listed twice", id="local-and-cloud"),
    pytest.param(_table(["local=a cloud=b,c", "local=d cloud=e,c"]), "server 'c' is listed twice",
                 id="dup-across-lists"),
    pytest.param(_table(["local=a cloud=b,b"]), "server 'b' is listed twice", id="dup-in-list"),
    pytest.param(_table(["local=a cloud=b,a"]), "server 'a' is listed twice", id="local-in-own-list"),
    pytest.param(_table(["local=a cloud=b,"]), "servers item 'local=a cloud=b,' must be", id="trailing-comma"),
    pytest.param(_table(["local=a cloud=b, c"]), "servers item 'local=a cloud=b, c' must be", id="space-in-list"),
    pytest.param(None, "missing or has no frontmatter", id="missing"),
    pytest.param("servers:\n  - local=a cloud=b\n", "missing or has no frontmatter", id="no-frontmatter"),
    pytest.param("---\ntitle: x\n---\n", "no 'servers' list", id="no-key"),
    pytest.param("---\nserver:\n  - local=a cloud=b\n---\n", "no 'servers' list", id="misspelled-key"),
    pytest.param("---\nservers:\n---\n", "the 'servers' list is empty", id="empty"),
])
def test_table_errors(text, want, tmp_path):
    p = tmp_path / "plugin"
    (p / "sources").mkdir(parents=True)
    if text is not None:
        write(p / "sources/connectors.md", text)
    with pytest.raises(sourcelib.ConnectorsError) as e:
        sourcelib.connector_pairs(posix(p))
    # The message starts with the table's path as given.
    assert str(e.value).startswith("%s/sources/connectors.md: %s" % (posix(p), want)), str(e.value)


@pytest.mark.parametrize("rule,want", [
    (GMAIL_T + "search_threads", [GC + "search_threads"]),
    ("mcp__claude_ai_Gmail", ["mcp__Gmail"]),
    ("mcp__claude_ai_Gmail__*", ["mcp__Gmail__*"]),
    (AT + "executeRead", [AC + "executeRead", AH + "executeRead"]),  # every cloud name, in the table's order
    (MT + "get_me", [MC + "get_me", MH + "get_me"]),
    ("mcp__claude_ai_GmailX__a", []),             # never a prefix match
    ("mcp__claude_ai_Gmail_x__a", []),
    (GC + "a", []),                               # no cloud -> local
    (AH + "a", []),
    (GD + "a", []),                               # not paired
    ("Bash(x *)", []),
])
def test_cloud_names(rule, want):
    assert sourcelib.cloud_names(rule, pairs()) == want


@pytest.mark.parametrize("rule,want", [
    (AC + "a", True), (AH + "a", True), (MH + "a", True), ("mcp__Atlassian-MCP", True),
    (AT + "a", False), ("mcp__Atlassian-MCPX__a", False), ("mcp__Atlassian__a", False), ("Bash(x *)", False),
])
def test_is_cloud(rule, want):
    """Each cloud name of a connector is one, matched exactly."""
    assert sourcelib.is_cloud(rule, pairs()) is want


@pytest.mark.parametrize("t,key,server,deny,read", [
    pytest.param("ms-teams", "teams", "claude_ai_Microsoft_365", "teams_send_chat_message", "teams_list_channels",
                 id="ms-teams"),
    pytest.param("jira", "tracker", "claude_ai_Atlassian_MCP", "executeWrite", "getJiraIssue", id="jira"),
])
def test_settings_every_cloud_name(t, key, server, deny, read, tmp_path, cli):
    """`sources settings <type> --key <key>` gives a denied tool and a
    bound one under the local name and every cloud name of its connector,
    the underscore and the hyphen spelling alike (cloud sessions on)."""
    w = gw(tmp_path)
    cloud_on(w)
    o = cli("sources", "settings", t, "--key", key, cwd=w).out.decode("utf-8", "surrogateescape")
    allow, denied = o[o.index('"allow"'):o.index('"deny"')], o[o.index('"deny"'):]
    cloud = server[len("claude_ai_"):]
    for s in (server, cloud, cloud.replace("_", "-")):
        assert '"mcp__%s__%s"' % (s, deny) in denied, (s, o)
        assert '"mcp__%s__%s"' % (s, read) in allow, (s, o)


# --- the settings rules --------------------------------------------------------

def test_reader_rules_both_names():
    f = posix(TESTS / "guard-wiki/.claude/sources/instances/gmail.md")
    want = []
    for t in GMAIL_OPS.values():
        want += ["allow\t%s%s\t%s%s" % (GMAIL_T, t, GMAIL_T, t), "allow\t%s%s\t%s%s" % (GC, t, GC, t)]
    for t in GMAIL_DENY:
        want += ["deny\t%s%s\t%s%s" % (GMAIL_T, t, GMAIL_T, t), "deny\t%s%s\t%s%s" % (GC, t, GC, t)]
    assert sourcelib.reader_rules(f, pairs()) == want


def test_limited_cloud_denied(tmp_path):
    # One instance alone, its limited dispatcher denied under the cloud name:
    # test_reader_binding.py's test_reader_rules.
    tracker = (TESTS / "guard-wiki/.claude/sources/instances/tracker.md").read_text(encoding="utf-8")
    # A second instance binding the dispatcher free: free wiki-wide, as the
    # guard treats it, so its cloud name is allowed, never denied.
    free = jira("t2", AT, ["count: %sexecuteRead" % AT])
    for name, t2 in (("valid", free), ("invalid", free.replace("  - list comments: %slistJiraIssueComments\n" % AT, ""))):
        w = wiki(tmp_path, name, {"tracker": tracker, "t2": t2})
        ok, _ = sourcelib.quietly(sourcelib.validate_instance, w, "t2", P)
        assert ok == (name == "valid")
        need = sourcelib.needed_rules(w, P, cloud=True)
        assert "allow\t%sexecuteRead\t%sexecuteRead" % (AC, AC) in need, need
        assert "deny\t%sexecuteRead\t%sexecuteRead" % (AC, AC) not in need, need


def test_limited_cloud_denied_off(tmp_path):
    """Cloud sessions off: a tool bound only with limits is still denied
    under each cloud name (the guard's limits hold only under the bound
    name; docs/adr.md, 25), and no other cloud-name line is needed (the
    guard denies reader_deny under every cloud name itself). Bound free in
    a second instance, it gets none. On: as before."""
    limited = jira("t1", AT, ["count: %sexecuteRead name=countJiraIssues" % AT], deny=[AT + "executeWrite"])
    w = wiki(tmp_path, "lim", {"t1": limited})
    cloud = [ln for ln in sourcelib.needed_rules(w, P, cloud=False) if sourcelib.is_cloud(ln.split("\t")[1], pairs())]
    assert cloud == ["deny\t%sexecuteRead\t%sexecuteRead" % (c, c) for c in (AC, AH)], cloud
    on = sourcelib.needed_rules(w, P, cloud=True)
    assert set(cloud) < set(on) and "deny\t%sexecuteWrite\t%sexecuteWrite" % (AH, AH) in on, on
    assert "allow\t%sgetJiraIssue\t%sgetJiraIssue" % (AC, AC) in on, on
    w = wiki(tmp_path, "free", {"t1": limited, "t2": jira("t2", AT, ["count: %sexecuteRead" % AT])})
    assert not [ln for ln in sourcelib.needed_rules(w, P, cloud=False) if sourcelib.is_cloud(ln.split("\t")[1], pairs())]


def test_limited_cloud_binding_off(tmp_path):
    """A binding written in a cloud name with a limit, cloud sessions off:
    taken as it is, one allow line (the guard limits it under that name),
    no deny for it and no other name."""
    w = wiki(tmp_path, "cl", {"t1": jira("t1", AC, ["count: %sexecuteRead name=countJiraIssues" % AC])})
    need = sourcelib.needed_rules(w, P, cloud=False)
    assert [ln for ln in need if "executeRead" in ln] == ["allow\t%sexecuteRead\t%sexecuteRead" % (AC, AC)], need
    assert not [ln for ln in need if ln.split("\t")[1].startswith((AT, AH))], need


@pytest.mark.checks("connectors/install-limited-off")
def test_install_limited_off(tmp_path, run):
    """install-source-file, cloud sessions off (no commit, so no committed
    setting): a limited tool's cloud-name denies among the lines to add,
    with the note on where cloud names go; no other cloud name."""
    git(tmp_path, "init", "-q", "lw")
    w = tmp_path / "lw"
    write(w / "CLAUDE.md", "# W\n")
    text = jira("t1", AT, ["count: %sexecuteRead name=countJiraIssues" % AT], deny=[AT + "executeWrite"])
    r = run(ISF + ["instances/t1.md"], cwd=w, input=text.encode(),
            env={"CLAUDECODE": None, "WIKI_INSTALL_ANSWER": "y", "HOME": posix(tmp_path / "home")})
    o = r.out.decode("utf-8", "surrogateescape")
    assert r.rc == 0 and "Installed .claude/sources/instances/t1.md." in o, (r, r.err)
    deny = o.split('under "permissions" -> "deny":\n', 1)[1]
    for c in (AC, AH):
        assert '      "%sexecuteRead",\n' % c in deny, o
    assert "\n  " + CLOUD_NOTE + "\n" in o, o
    assert "%sexecuteWrite" % AC not in o and "%sgetJiraIssue" % AC not in o and AH + "getJiraIssue" not in o, o


def test_server_only_rule(tmp_path):
    f = posix(write(tmp_path / "x.md", "---\nkey: x\ntype: gmail\nreader_deny:\n  - mcp__claude_ai_Gmail\n---\n"))
    assert sourcelib.reader_rules(f, pairs()) == ["deny\tmcp__claude_ai_Gmail\tmcp__claude_ai_Gmail",
                                                 "deny\tmcp__Gmail\tmcp__Gmail"]


def test_unpaired_unchanged(tmp_path):
    f = posix(write(tmp_path / "d.md", "---\nkey: d\ntype: google-drive\nreader:\n  - get item: %sget_file_metadata\n"
                    "reader_deny:\n  - %strash_file\n---\n" % (GD, GD)))
    assert sourcelib.reader_rules(f, pairs()) == sourcelib.reader_rules(f) == [
        "allow\t%sget_file_metadata\t%sget_file_metadata" % (GD, GD), "deny\t%strash_file\t%strash_file" % (GD, GD)]


def test_cloud_binding_literal(tmp_path):
    """A binding in cloud names (the old advice for cloud wikis) validates and
    is taken as it is: one line per rule, all counted only from the wiki's
    settings; with cloud sessions off (the wiki's setting: no git here) and on."""
    w = wiki(tmp_path, "cw", {"gmail": gmail(GC)})
    ok, errs = sourcelib.quietly(sourcelib.validate_instance, w, "gmail", P)
    assert ok, errs
    for cloud in (None, True):
        reader = set()
        need = sourcelib.needed_rules(w, P, reader, cloud=cloud)
        assert need == (["allow\t%s%s\t%s%s" % (GC, t, GC, t) for t in dict.fromkeys(GMAIL_OPS.values())]
                        + ["deny\t%s%s\t%s%s" % (GC, t, GC, t) for t in GMAIL_DENY]), cloud
        assert reader == set(), cloud


@pytest.mark.parametrize("reader,deny", [
    pytest.param(["search threads: %ssearch_threads" % GMAIL_T, "read thread: %sget_thread" % GMAIL_T],
                 [GC + "send_message"], id="reader-local-deny-cloud"),
    pytest.param(["search threads: %ssearch_threads" % GMAIL_T, "read thread: %sget_thread" % GC], [],
                 id="reader-local-and-cloud"),
    pytest.param(["search threads: %ssearch_threads" % GC, "read thread: %sget_thread" % GC],
                 [GMAIL_T + "send_message"], id="reader-cloud-deny-local"),
    pytest.param(["search threads: %ssearch_threads" % GC, "read thread: %sget_thread" % GC], [],
                 id="reader-cloud-and-local"),
])
def test_both_forms_refused(reader, deny, tmp_path):
    reader = reader + ["list labels: %slist_labels" % GMAIL_T]
    f = posix(write(tmp_path / "x.md", "---\nkey: x\ntype: gmail\nreader:\n" + "".join("  - %s\n" % r for r in reader)
                    + ("reader_deny:\n" + "".join("  - %s\n" % r for r in deny) if deny else "") + "---\n"))
    got = sourcelib.reader_errors(f, GMAIL, pairs())
    assert got == ["reader and reader_deny %s (mcp__claude_ai_Gmail__…) and its cloud name (mcp__Gmail__…); "
                   "bind the local names only: {wiki} sources settings adds the cloud names "
                   "(the plugin's sources/connectors.md)" % BOTH], got
    assert sourcelib.reader_errors(f, GMAIL) == []  # without the table: not checked


@pytest.mark.checks("connectors/install-refuses-both-forms")
def test_install_refuses_both_forms(tmp_path, run):
    git(tmp_path, "init", "-q", "iw")
    w = tmp_path / "iw"
    write(w / "CLAUDE.md", "# W\n")
    text = gmail(GMAIL_T).replace("  - %ssend_message\n" % GMAIL_T, "  - %ssend_message\n" % GC)
    r = run(ISF + ["instances/gmail.md"], cwd=w, input=text.encode(),
            merged=True, env={"CLAUDECODE": None, "WIKI_INSTALL_ANSWER": "y", "HOME": posix(tmp_path / "home")})
    o = r.merged.decode("utf-8", "surrogateescape")
    assert r.rc == 1 and BOTH in o and not (w / ".claude/sources/instances/gmail.md").exists(), o


def _mix_msg(who):
    return ("%s one connector under both its local name (mcp__claude_ai_Atlassian_MCP__…) and its cloud name "
            "(mcp__Atlassian_MCP__…); bind every instance with the local names: {wiki} sources settings adds the cloud "
            "names (the plugin's sources/connectors.md)" % who)


@pytest.mark.checks("across")
@pytest.mark.boundary("connectors/boundary-refusal",
                      "a user's error: exit 1, its one line on stderr only, from sources and the bridge")
def test_mixed_forms_across_wiki(tmp_path, cli):
    """One instance in local names, another in cloud names: refused, since a
    cloud name's allow or deny would depend on which binding wins."""
    _mixed_forms("across", tmp_path, cli)


@pytest.mark.checks("one-instance")
def test_mixed_forms_one_instance(tmp_path, cli):
    """One instance with both names: refused too (alone it is invalid, but
    its rules would still be printed)."""
    _mixed_forms("one-instance", tmp_path, cli)


def _mixed_forms(case, tmp_path, cli):
    w = gw(tmp_path)
    inst = w / ".claude/sources/instances"
    if case == "across":
        write(inst / "b.md", jira("b", AC))
        msg, later = _mix_msg("instances tracker, b name"), "source `tracker` (type jira) is valid"
    else:
        (inst / "tracker.md").unlink()
        write(inst / "b.md", jira("b", AT, ["find project: %sexecuteRead name=x" % AT, "count: %sexecuteRead" % AC]))
        msg, later = _mix_msg("instance b names"), "source `gmail` (type gmail) is valid"
    write(w / ".claude/settings.json", "{}\n")
    with pytest.raises(sourcelib.BindingMixError) as e:
        sourcelib.needed_rules(posix(w), P)
    assert str(e.value) == msg and e.value.key == "b"
    env = empty_home(tmp_path)
    for args in (["settings"], ["settings", "jira", "--key", "b"], ["check-settings"]):
        r = cli("sources", *args, cwd=w, env=env)
        assert r.rc == 1 and r.err.decode() == "sources: %s\n" % msg, (args, r)
    # The bridge's commands: a user error (exit 1), not an internal one.
    for args in (["needed-rules", posix(w)], ["missing-rules", posix(w), posix(w / ".claude/settings.json")]):
        r = cli("sourcelib", *args, cwd=w, env=env)
        assert r.rc == 1 and r.err.decode() == "sourcelib: %s\n" % msg, (args, r)
    o = cli("wiki-check", cwd=w, env=env).merged.decode("utf-8", "surrogateescape")
    assert "- FAIL %s. Fix: bind the instance again locally with /wiki:bind-reader b\n" % msg in o, o
    assert later in o, o  # the later checks still run


@pytest.mark.checks("connectors/install-mixed-forms")
def test_install_mixed_forms(tmp_path, run):
    """An instance valid alone, in cloud names, beside one in local names:
    installed, then the settings rules can't be given; the message is the
    user's to act on, not an internal error, and the exit is 1."""
    git(tmp_path, "init", "-q", "iw")
    w = tmp_path / "iw"
    write(w / "CLAUDE.md", "# W\n")
    write(w / ".claude/sources/instances/tracker.md", jira("tracker", AT))
    r = run(ISF + ["instances/b.md"], cwd=w, input=jira("b", AC).encode(),
            env={"CLAUDECODE": None, "WIKI_INSTALL_ANSWER": "y", "HOME": posix(tmp_path / "home")})
    err = r.err.decode("utf-8", "surrogateescape")
    assert r.rc == 1 and (w / ".claude/sources/instances/b.md").is_file(), r
    assert err == "install-source-file: %s\n" % _mix_msg("instances tracker, b name"), err
    assert "Installed .claude/sources/instances/b.md." in r.out.decode(), r


# --- a broken table --------------------------------------------------------------

@pytest.fixture
def broken(tmp_path, run, pydata):
    """A copy of the plugin whose connectors.md doesn't parse, and a runner
    for its commands (in-process with --plugin in both modes, or with
    launcher=True the copy's wiki.py in the call form, in both modes)."""
    p = copytree(PLUGIN, tmp_path / "plugin")
    write(p / "sources/connectors.md", "---\nservers:\n  - local=claude_ai_Gmail\n---\n")
    mods = {"sources": sources, "wiki-check": wiki_check}

    def _run(name, *args, cwd, env=None, launcher=False):
        if launcher:
            return run([sys.executable, "-I", "-S", "-X", "utf8", posix(p / "scripts/wiki.py"), name] + list(args),
                       cwd=cwd, env=env)
        return call_main(mods[name].main, ["--plugin", posix(p)] + list(args), cwd=cwd,
                         env=dict(env or {}, CLAUDE_PLUGIN_DATA=pydata))
    return p, _run


def test_broken_table(tmp_path, broken):
    p, prun = broken
    w = gw(tmp_path)
    write(w / ".claude/settings.json", "{}\n")
    env = empty_home(tmp_path)
    bad = "%s/sources/connectors.md: servers item 'local=claude_ai_Gmail' must be" % posix(p)

    def o(r):
        # Through the launcher on Windows, the plugin path keeps Git Bash's
        # spelling (/c/...), as messages give paths as they came in.
        return r.merged.decode("utf-8", "surrogateescape").replace(msys(posix(p)), posix(p))
    for args in (["settings"], ["check-settings"]):
        r = prun("sources", *args, cwd=w, env=env)
        assert r.rc == 3 and "sources: internal error: ConnectorsError: " + bad in o(r), (args, o(r))
    r = prun("sources", "list", cwd=w, env=env)
    assert r.rc == 0 and "- gmail: type gmail (standard), INVALID (run: {wiki} sources show gmail)" in o(r), o(r)
    assert "- scans: type local-folder (standard), valid" in o(r), o(r)
    r = prun("sources", "show", "gmail", cwd=w, env=env)
    assert r.rc == 1 and "gmail.md: can't check its connector names: " + bad in o(r), o(r)
    r = prun("sources", "due", cwd=w, env=env)
    assert r.rc == 0 and "- gmail: invalid ({wiki} sources show gmail)" in o(r), o(r)
    r = prun("wiki-check", cwd=w, env=env)
    assert ("- FAIL source permission rules can't be checked: %s" % bad) in o(r), o(r)
    assert "Fix: update or reinstall the wiki plugin (its sources/connectors.md)" in o(r), o(r)
    assert "source `scans` (type local-folder) is valid" in o(r), o(r)
    # The instance's own line points at the plugin too, not only at the file.
    assert ("can't check its connector names: %s" % bad) in o(r), o(r)
    assert ("Fix: update or reinstall the wiki plugin (its sources/connectors.md); for any other error listed, "
            "correct `.claude/sources/instances/gmail.md` (you, not Claude)") in o(r), o(r)
    # A wiki whose only binding is a shell reader never reads the table.
    pw = tmp_path / "pw"
    git(tmp_path, "init", "-q", "pw")
    cloud_on(pw)  # the cloud-name column, for a shell reader
    write(pw / ".claude/sources/instances/proton.md", "---\nkey: proton\ntype: proton-files\nroots:\n"
          "  - /my-files/Projects/alpha\nstate:\n  - last_checked\nreader:\n"
          + "".join("  - %s: %s\n" % (op, SHELL) for op in ("changed since", "list folder", "info", "size",
                                                           "download")) + "---\n")
    r = prun("sources", "settings", cwd=pw, env=env)
    assert r.rc == 0 and '"%s"' % SHELL in o(r), o(r)
    r = prun("sources", "show", "proton", cwd=pw, env=env)
    assert r.rc == 0 and "- list folder: %s; cloud: the same" % SHELL in o(r), o(r)


# --- sources show ------------------------------------------------------------------

def test_show_cloud_names(tmp_path, cli):
    w = gw(tmp_path)
    cloud_on(w)
    inst = w / ".claude/sources/instances"
    g = "mcp__claude_ai_Google_Drive__"
    write(inst / "drive.md", "---\nkey: drive\ntype: google-drive\nfolders:\n  - Receipts (1AbCdEf)\nstate:\n"
          "  - last_checked\nreader:\n"
          + "".join("  - %s\n" % r for r in ("get item: %sget_file_metadata" % g, "list folder: %ssearch_files" % g,
                                             "search by name: %ssearch_files" % g,
                                             "read file: %sread_file_content" % g,
                                             "download file: %sdownload_file_content" % g))
          + "reader_deny:\n  - %strash_file\n---\n" % g)
    write(inst / "proton.md", "---\nkey: proton\ntype: proton-files\nroots:\n  - /my-files/Projects/alpha\nstate:\n"
          "  - last_checked\nreader:\n" + "".join("  - %s: %s\n" % (op, SHELL) for op in (
              "changed since", "list folder", "info", "size", "download")) + "---\n")
    head = "Reader tools and their cloud names (the plugin's sources/connectors.md):"
    surface = "Reader surface (this session: %s): "

    # scans (access: filesystem) is available only with a root here (issue #248): its ~/Pictures/Receipts.
    (tmp_path / "home/Pictures/Receipts").mkdir(parents=True)
    home = {"HOME": posix(tmp_path / "home"), "USERPROFILE": None}

    def show(k, remote):
        r = cli("sources", "show", k, cwd=w, env=dict(home, CLAUDE_CODE_REMOTE="true") if remote else home)
        assert r.rc == 0, r
        return r.out.decode("utf-8", "surrogateescape")
    o = show("gmail", True)
    assert surface % "cloud" in o and head in o, o
    assert "- search threads: %ssearch_threads; cloud: %ssearch_threads\n" % (GMAIL_T, GC) in o, o
    assert o.index(surface % "cloud") < o.index(head) < o.index("===== Instance file"), o
    assert surface % "local" in show("gmail", False)
    o = show("tracker", False)
    assert ("- find project: %sexecuteRead name=listJiraProjects; cloud: denied (%sexecuteRead, %sexecuteRead; the "
            "limit holds only under the bound name)\n" % (AT, AC, AH)) in o, o
    assert "- read issue: %sgetJiraIssue; cloud: %sgetJiraIssue, %sgetJiraIssue\n" % (AT, AC, AH) in o, o
    o = show("drive", False)
    assert "- get item: %sget_file_metadata; cloud: unknown (no pair in the plugin's sources/connectors.md)\n" % g in o, o
    o = show("proton", False)
    assert "- list folder: %s; cloud: the same\n" % SHELL in o, o
    o = show("scans", True)
    assert "Reader tools" not in o and "this session:" not in o, o


@pytest.mark.boundary("connectors/boundary-show-surface", "success: exit 0, CLAUDE_CODE_REMOTE passed through bash picks the surface")
def test_show_unbound_cloud(tmp_path, cli):
    """The session line comes for an unbound instance too, and in a cloud
    session the hint is to bind locally, not /wiki:bind-reader (cloud
    sessions on for the wiki)."""
    w = gw(tmp_path)
    cloud_on(w)
    for remote, surface, hint in ((True, "cloud", "this instance has no reader binding yet; bind it in a local "
                                                  "session.\n"),
                                  (False, "local", "this instance has no reader binding yet; /wiki:bind-reader proton "
                                                   "drafts it.\n")):
        r = cli("sources", "show", "proton", cwd=w, env={"CLAUDE_CODE_REMOTE": "true"} if remote else None)
        o = r.out.decode("utf-8", "surrogateescape")
        assert r.rc == 0 and "Reader surface (this session: %s): " % surface in o and hint in o, o
        assert o.index("this session:") < o.index("Check needed: proton-files names no tools"), o
        assert ("/wiki:bind-reader" in o.split("=====")[0]) != remote, o


# --- the cloud rules must be in the wiki's settings before a cloud ingest -------

MISSING = "Check needed: cloud rules missing from .claude/settings.json:"


@pytest.fixture
def gated(tmp_path, cli):
    """A committed test wiki with gmail last checked 2026-10-01, cloud
    sessions on, and the settings `sources settings` prints (not committed:
    no matter here)."""
    w = gw(tmp_path)
    write(w / "raw/sync-log.md", "last_checked_gmail: 2026-10-01\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "init")
    cloud_on(w)
    o = cli("sources", "settings", cwd=w).out.decode()
    return w, o[o.index("{"):o.index("\n}\n") + 3]


def _show_due(cli, w, remote=True):
    env = {"CLAUDE_CODE_REMOTE": "true"} if remote else None
    r1, r2 = cli("sources", "show", "gmail", cwd=w, env=env), cli("sources", "due", cwd=w, env=env)
    assert r1.rc == 0 and r2.rc == 0, (r1, r2)
    # show's status lines, before the instance file and the contract (which quotes them).
    return r1.out.decode("utf-8", "surrogateescape").split("=====")[0], r2.out.decode("utf-8", "surrogateescape")


def test_cloud_rules_present(gated, cli):
    w, sjson = gated
    write(w / ".claude/settings.json", sjson)
    show, due = _show_due(cli, w)
    assert "cloud rules missing" not in show and "Check needed" not in show, show
    assert "- gmail: last checked 2026-10-01\n" in due, due


@pytest.mark.parametrize("case", ["one-missing", "no-settings"])
def test_cloud_rules_missing(case, gated, cli):
    """In a cloud session a bound instance whose cloud-name rules the wiki's
    settings lack is stopped (fail closed): show's Check needed line, which
    the unattended ingest refuses and Check stops at, and due skips it.
    Locally nothing changes: the local names are what the session has."""
    w, sjson = gated
    if case == "one-missing":
        write(w / ".claude/settings.json", sjson.replace('      "%ssend_message",\n' % GC, ""))
        rules = ' "%ssend_message"' % GC
    else:
        rules = ' "%ssearch_threads" "%sget_thread"' % (GC, GC)
    show, due = _show_due(cli, w)
    assert MISSING + rules in show, show
    assert ("; run {wiki} sources settings in a local session, paste the lines and commit .claude/settings.json; this "
            "source can't run in a cloud session until then.\n") in show, show
    assert ("- gmail: Check needed: cloud rules missing from .claude/settings.json ({wiki} sources show gmail)\n"
            in due), due
    show, due = _show_due(cli, w, remote=False)
    assert "cloud rules missing" not in show + due and "- gmail: last checked 2026-10-01\n" in due, due




@pytest.mark.checks("connectors/boundary-internal-error")
def test_boundary_internal_error(tmp_path, broken):
    """An internal error through a copied plugin's own wiki.py sources:
    exit 3, the message on stderr only, the copy's path as wiki.py found it."""
    p, prun = broken
    w = gw(tmp_path)
    write(w / ".claude/settings.json", "{}\n")
    r = prun("sources", "settings", cwd=w, env=empty_home(tmp_path), launcher=True)
    err = r.err.decode("utf-8", "surrogateescape").replace(msys(posix(p)), posix(p))
    assert r.rc == 3 and r.out == b"", r
    assert err.startswith("sources: internal error: ConnectorsError: %s/sources/connectors.md: servers item "
                          "'local=claude_ai_Gmail' must be" % posix(p)), err
