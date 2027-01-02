"""Cloud sessions off for a wiki (the `cloud` section of its committed
.claude/settings.wiki.json, wiki_settings; docs/adr.md, 17): `sources
settings`, `check-settings` and a local `show` give no cloud names but
the denies of a tool bound only with a limit (docs/adr.md, 25), and in a
cloud session no source runs (`list` and `due` say so, `show` and
`select` refuse first). With them on, as before (the cloud-name tests
elsewhere turn their wikis on). Made-up data; the real pair table, since
the cloud names are its own (Gmail, Microsoft 365)."""

import json
import sys

import pytest
from wikiplugin.shared import connectors
from wikiplugin.sources import permissions, readers

from conftest import (
    GMAIL_DENY,
    GMAIL_OPS,
    GMAIL_T,
    PLUGIN,
    TESTS,
    cloud_on,
    copytree,
    git,
    home_env,
    posix,
    write,
)

GC = "mcp__Gmail__"
CLOUD = {"CLAUDE_CODE_REMOTE": "true"}
OFF_WHY = "no committed .claude/settings.wiki.json"
TURN_ON = "turn them on in a local session: the plugin's cloud/SETUP.md, \"Turn cloud sessions on\""
OFF = "cloud sessions are off for this wiki (%s); " + TURN_ON
NOTE = "Cloud names (the plugin's sources/connectors.md) go in this wiki's .claude/settings.json"
SETTINGS_CLOUD = "Each rule for a claude.ai connector listed in the plugin's sources/connectors.md comes"
OFF_LINE = ("cloud sessions: off for this wiki, so its bindings get no cloud-name rules but the denies of tools "
            "bound only with a limit (.claude/settings.wiki.json, `cloud`)\n")
# The tracker instance binds executeRead only with limits: its cloud names
# are denied whatever the setting (the guard's limits hold only under the
# bound name).
LIMITED = ["mcp__Atlassian_MCP__executeRead", "mcp__Atlassian-MCP__executeRead"]
# check-settings' reason for such a deny, off (on: "(cloud name)" alone).
LIMITED_WHY = (" (cloud name of a tool bound with a limit, which holds only under the bound name; "
               "needed with cloud sessions off too)")
GONE = ("no longer needed (cloud sessions are off for this wiki; remove them, or keep them for when you turn cloud "
        "sessions on):\n")
OTHER = "mcp__Microsoft_365__teams_send_chat_message"  # a cloud name no source of the wiki uses
SKIP = "cloud sessions are off for this wiki"
ELSEWHERE = "macos" if sys.platform.startswith("linux") else "linux"  # a platform this host isn't


@pytest.fixture(scope="module")
def ow_made(tmp_path_factory):
    """ow's wiki, made and committed once; each test copies it."""
    w = copytree(TESTS / "guard-wiki", tmp_path_factory.mktemp("ow-made") / "ow")
    (w / ".claude/sources/instances/teams.md").unlink()
    git(w, "init", "-q")
    write(w / "raw/sync-log.md", "last_checked_raw: 2026-10-01\nlast_checked_gmail: 2026-10-01\n")
    git(w, "add", "-A")
    git(w, "commit", "-qm", "init", date="2026-10-01T10:00:00")
    return w


@pytest.fixture
def ow(ow_made, tmp_path):
    """A committed copy of the test wiki without the teams instance (so
    Microsoft 365 is a connector no source uses), cloud sessions off (no
    settings.wiki.json), and an empty HOME."""
    w = copytree(ow_made, tmp_path / "ow")
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    return w, dict(home_env(posix(home)), HOME=posix(home)), home


def _o(r):
    return r.merged.decode("utf-8", "surrogateescape").replace("\r", "")


def _json(o):
    return o[o.index("{"):o.index("\n}\n") + 3]


@pytest.mark.checks("sources-cloud-off/settings", "sources-cloud-off/settings-key",
                    "sources-cloud-off/settings-worktree-only", "sources-cloud-off/settings-on")
def test_settings(ow, cli):
    """Off: local names only, but a limited tool's cloud-name denies, with
    the note on where cloud names go (not how they come); a working-tree copy that turns them on doesn't count; committed
    on: the cloud names and the note."""
    w, env, _ = ow
    pairs = connectors.connector_pairs(posix(PLUGIN))
    for args in (["settings"], ["settings", "gmail", "--key", "gmail"], ["settings", "jira", "--key", "tracker"]):
        o = _o(cli("sources", *args, cwd=w, env=env))
        perms = json.loads(_json(o))["permissions"]
        assert not [r for r in perms["allow"] if connectors.is_cloud(r, pairs)], o
        assert [r for r in perms["deny"] if connectors.is_cloud(r, pairs)] == ([] if args[1:2] == ["gmail"] else LIMITED), o
        if args[1:2] != ["jira"]:
            assert '"%ssend_message"' % GMAIL_T in o and '"%ssearch_threads"' % GMAIL_T in o, o
        # The note on where cloud names go, for the limited tool's denies only.
        assert (NOTE in o) == (args[1:2] != ["gmail"]) and SETTINGS_CLOUD not in o, o
    write(w / ".claude/settings.wiki.json", '{"cloud": {"enabled": true}}\n')
    o = _o(cli("sources", "settings", cwd=w, env=env))
    assert GC not in o and "mcp__Atlassian_MCP__getJiraIssue" not in o, o
    cloud_on(w)
    for args in (["settings"], ["settings", "gmail", "--key", "gmail"]):
        o = _o(cli("sources", *args, cwd=w, env=env))
        assert '"%ssend_message"' % GC in o and SETTINGS_CLOUD in o and NOTE in o, o
    assert '"mcp__Atlassian-MCP__getJiraIssue"' in _o(cli("sources", "settings", cwd=w, env=env))


@pytest.mark.checks("sources-cloud-off/check-settings-unneeded", "sources-cloud-off/check-settings-local-only",
                    "sources-cloud-off/check-settings-limited", "sources-cloud-off/check-settings-on")
def test_check_settings(ow, cli):
    """Off: the settings `settings` printed with cloud sessions on pass;
    their cloud-name lines are listed as no longer needed (not as stale),
    but a limited tool's cloud-name denies, which stay needed, and never a
    hand-written cloud deny for a connector no source uses; exit 0. The
    settings printed off pass with the off line alone; without a limited
    tool's cloud-name deny they fail, the line saying why it is needed. On: the on line, and a missing cloud
    name fails as before."""
    w, env, _ = ow
    cloud_on(w)
    full = json.loads(_json(_o(cli("sources", "settings", cwd=w, env=env))))
    cloud_on(w, enabled=False)
    full["permissions"]["deny"].append(OTHER)
    write(w / ".claude/settings.json", json.dumps(full, indent=2) + "\n")
    r = cli("sources", "check-settings", cwd=w, env=env)
    o = _o(r)
    assert r.rc == 0 and "missing: none" in o and "stale: none" in o, o
    assert "misspelled keys: none\n" + OFF_LINE + GONE in o, o
    block = o.split(GONE)[1].split("reader rules")[0]
    assert "  deny: %ssend_message\n" % GC in block and "  allow: %ssearch_threads\n" % GC in block, o
    assert "  allow: mcp__Atlassian_MCP__getJiraIssue\n" in block and "Microsoft" not in block, o
    pairs = connectors.connector_pairs(posix(PLUGIN))
    want = {"  %s: %s" % (lst, r) for lst in ("allow", "deny") for r in full["permissions"][lst]
            if connectors.is_cloud(r, pairs) and r != OTHER and r not in LIMITED}
    assert sorted(block.strip("\n").split("\n")) == sorted(want), block  # each once
    assert all(r in full["permissions"]["deny"] for r in LIMITED), full
    o = _o(cli("sources", "settings", cwd=w, env=env))
    write(w / ".claude/settings.json", _json(o))
    r = cli("sources", "check-settings", cwd=w, env=env)
    assert r.rc == 0 and OFF_LINE in _o(r) and "no longer needed" not in _o(r), _o(r)
    local = json.loads(_json(o))
    local["permissions"]["deny"] = [r for r in local["permissions"]["deny"] if r not in LIMITED]
    write(w / ".claude/settings.json", json.dumps(local, indent=2) + "\n")
    r = cli("sources", "check-settings", cwd=w, env=env)
    assert r.rc == 1 and "no longer needed" not in _o(r), _o(r)
    assert "missing (rules your sources need):\n%s" % "".join(
        "  deny: %s%s\n" % (c, LIMITED_WHY) for c in LIMITED) in _o(r), _o(r)
    cloud_on(w)
    r = cli("sources", "check-settings", cwd=w, env=env)
    assert r.rc == 1 and "misspelled keys: none\ncloud sessions: on for this wiki\n" in _o(r), _o(r)
    assert "  deny: %ssend_message (cloud name)\n" % GC in _o(r), _o(r)


@pytest.mark.checks("sources-cloud-off/check-settings-no-pairs")
def test_check_settings_no_pairs(ow, cli):
    """A wiki whose bindings name no paired connector gets no cloud line."""
    w, env, _ = ow
    for k in ("gmail", "tracker"):
        (w / ".claude/sources/instances" / (k + ".md")).unlink()
    write(w / ".claude/settings.json", _json(_o(cli("sources", "settings", cwd=w, env=env))))
    r = cli("sources", "check-settings", cwd=w, env=env)
    assert r.rc == 0 and "cloud sessions" not in _o(r), _o(r)


@pytest.mark.checks("sources-cloud-off/cloud-name-binding")
def test_cloud_name_binding(ow, cli):
    """A binding written in a cloud name, off: its lines as written, the
    note on where cloud names go (not how they come), met only from the
    wiki's own settings (not the user's)."""
    w, env, home = ow
    write(w / ".claude/sources/instances/gmail.md",
          "---\nkey: gmail\ntype: gmail\nlabels: Receipts\nstate:\n  - last_checked\nreader:\n"
          + "".join("  - %s: %s%s\n" % (op, GC, t) for op, t in GMAIL_OPS.items())
          + "reader_deny:\n" + "".join("  - %s%s\n" % (GC, t) for t in GMAIL_DENY) + "---\n")
    o = _o(cli("sources", "settings", cwd=w, env=env))
    assert '"%ssearch_threads"' % GC in o and '"%ssend_message"' % GC in o and GMAIL_T not in o, o
    assert NOTE in o and SETTINGS_CLOUD not in o, o
    sjson = _json(o)
    write(w / ".claude/settings.json", sjson.replace('      "%sget_thread",\n' % GC, ""))
    write(home / ".claude/settings.json", '{"permissions": {"allow": ["%sget_thread"]}}\n' % GC)
    r = cli("sources", "check-settings", cwd=w, env=env)
    assert r.rc == 1 and ("  allow: %sget_thread (cloud name; only in ~/.claude/settings.json, which a cloud "
                          "session doesn't read)\n" % GC) in _o(r), _o(r)
    assert OFF_LINE in _o(r) and "no longer needed" not in _o(r), _o(r)


@pytest.mark.checks("sources-cloud-off/binding-mix", "sources-cloud-off/settings-check")
def test_settings_check_off(ow):
    """In-process: settings_check (wiki-check's and install-source-file's)
    needs no cloud name off but a limited tool's cloud-name denies, which
    readers.limited_denies names (check-settings' reason; none with cloud
    sessions on); a binding mix is still an error."""
    w, _, _ = ow
    root = posix(w)
    pairs = connectors.connector_pairs(posix(PLUGIN))
    miss, _, _ = permissions.settings_check(root, posix(PLUGIN), root + "/.claude/settings.json")
    assert any(r == GMAIL_T + "send_message" for _, r in miss), miss
    assert [m for m in miss if connectors.is_cloud(m[1], pairs)] == [("deny", r) for r in LIMITED], miss
    assert [ln for ln in permissions.needed_rules(root, posix(PLUGIN)) if connectors.is_cloud(ln.split("\t")[1], pairs)
            ] == ["deny\t%s\t%s" % (r, r) for r in LIMITED]
    assert readers.limited_denies(root, posix(PLUGIN)) == set(LIMITED)  # not the reader_deny cloud names
    cloud_on(w)
    assert readers.limited_denies(root, posix(PLUGIN)) == set()  # on, the line says "(cloud name)" alone
    write(w / ".claude/sources/instances/g2.md", "---\nkey: g2\ntype: gmail\nlabels: X\nstate:\n  - last_checked\n"
          "reader:\n  - search threads: %ssearch_threads\n---\n" % GC)
    for cloud in (None, False, True):
        with pytest.raises(connectors.BindingMixError):
            permissions.needed_rules(root, posix(PLUGIN), cloud=cloud)


@pytest.mark.checks("sources-cloud-off/show-local")
def test_show_local(ow, cli):
    """A local show, off: no cloud names, the off heading; the surface line stays."""
    w, env, _ = ow
    r = cli("sources", "show", "gmail", cwd=w, env=env)
    head = _o(r).split("=====")[0]
    assert r.rc == 0 and "Reader surface (this session: local)" in head, head
    assert ("Reader tools (cloud sessions are off for this wiki, so their cloud names aren't listed, "
        "except the denies a limited tool still needs):\n"
            "- search threads: %ssearch_threads\n" % GMAIL_T) in head, head
    assert "cloud:" not in head and GC not in head, head


def _plant(w):
    """The list cases: an invalid instance, one of an unknown type, one
    whose type runs only on another platform."""
    inst = w / ".claude/sources/instances"
    write(inst / "bad.md", "---\nkey: worse\ntype: gmail\n---\n")
    write(inst / "odd.md", "---\nkey: odd\ntype: nosuchtype\n---\n")
    bk = w / ".claude/sources/types/bookish/SOURCE.md"
    text = bk.read_text(encoding="utf-8")
    for p in ("linux", "macos", "windows"):
        text = text.replace("  - %s\n" % p, "")
    write(bk, text.replace("platforms:\n", "platforms:\n  - %s\n" % ELSEWHERE, 1))


@pytest.mark.checks("sources-cloud-off/list", "sources-cloud-off/list-on", "sources-cloud-off/catalog")
def test_list_cloud(ow, cli):
    """In a cloud session, off: the line after the heading, and raw and
    every instance (valid, invalid, other platform, unknown type) not
    available here; locally and with cloud sessions on, as before."""
    w, env, _ = ow
    _plant(w)
    r = cli("sources", "list", cwd=w, env=dict(env, **CLOUD))
    lines = _o(r).split("\n")
    assert r.rc == 0 and lines[1] == "Cloud sessions are off for this wiki: no source runs here (%s)." % (
        OFF % OFF_WHY), lines
    assert lines[2] == "- raw: built in (raw/), available here: no (%s), last checked: 2026-10-01" % SKIP, lines
    for k in ("gmail", "bad", "books", "scans"):
        ln = next(x for x in lines if x.startswith("- %s:" % k))
        assert ", available here: no (%s), last checked: " % SKIP in ln, ln
    assert "- odd: type nosuchtype: UNKNOWN TYPE, available here: no (%s)" % SKIP in lines, lines
    for e in (env, dict(env, **CLOUD)):
        if e is not env:
            cloud_on(w)
        o = _o(cli("sources", "list", cwd=w, env=e))
        assert "Cloud sessions are off" not in o and SKIP not in o, o
        assert "- raw: built in (raw/), last checked: 2026-10-01\n" in o and "- odd: type nosuchtype: UNKNOWN TYPE\n" in o
        assert "- books: type bookish (local), valid, available here: no (only %s)" % ELSEWHERE in o, o
    cloud_on(w, enabled=False)
    r = cli("sources", "catalog", cwd=w, env=dict(env, **CLOUD))
    assert r.rc == 0 and "Source types" in _o(r), _o(r)


@pytest.mark.checks("sources-cloud-off/show-select-refused")
@pytest.mark.parametrize("args", [["show", "gmail"], ["show", "raw"], ["show", "bad"], ["show", "odd"],
                                  ["show", "books"], ["select", "gmail", GC + "search_threads"], ["select", "raw"]],
                         ids=["show", "show-raw", "show-invalid", "show-unknown-type", "show-other-platform",
                              "select", "select-raw"])
def test_refused_cloud(args, ow, cli):
    """In a cloud session, off: show and select refuse first, with the
    message (exit 1), before any other refusal."""
    w, env, _ = ow
    _plant(w)
    r = cli("sources", *args, cwd=w, env=dict(env, **CLOUD))
    assert (r.rc, r.out) == (1, b""), _o(r)
    assert _o(r) == "sources: source '%s' isn't available in this session: %s\n" % (args[1], OFF % OFF_WHY), _o(r)


@pytest.mark.boundary("sources-cloud-off/boundary-due", "CLAUDE_CODE_REMOTE through the call form stops every source")
def test_due_cloud(ow, cli):
    """In a cloud session, off: the line first, every key (raw included)
    skipped with the reason, nothing due or not due; manual keys as before.
    The reason is the committed file's (`cloud.enabled` false here)."""
    w, env, _ = ow
    write(w / "raw/sync-log.md", "last_checked_raw: 2026-10-01\nlast_checked_gmail: 2026-10-01\n"
          "last_checked_notes: 2026-10-01\n")
    cloud_on(w, enabled=False)
    why = "`cloud.enabled` isn't true in the committed .claude/settings.wiki.json"
    r = cli("sources", "due", cwd=w, env=dict(env, **CLOUD))
    o = _o(r)
    assert r.rc == 0, o
    keys = ["raw", "books", "code", "gmail", "proton", "scans", "tracker"]
    assert o.split("\n", 1)[0] == "Cloud sessions are off for this wiki: no source runs here (%s)." % (OFF % why), o
    assert "\n- none\nNot due:\n- none\nSkipped (need the user or another skill):\n" in o, o
    assert o.split("Skipped (need the user or another skill):\n")[1] == "".join(
        "- %s: %s\n" % (k, SKIP) for k in keys) + "- notes: manual key (enters via raw/ or user statements)\n", o
    r = cli("sources", "due", cwd=w, env=env)
    assert r.rc == 0 and SKIP not in _o(r) and "- gmail: last checked 2026-10-01\n" in _o(r), _o(r)


@pytest.mark.checks("sources-cloud-off/wiki-check-limited")
def test_wiki_check_limited(ow, cli):
    """Off: wiki-check fails while the wiki's settings lack a limited tool's
    cloud-name denies, with the note on where they go; with them, no
    source rule is missing."""
    w, env, _ = ow
    full = json.loads(_json(_o(cli("sources", "settings", cwd=w, env=env))))
    local = dict(full, permissions=dict(full["permissions"], deny=[
        r for r in full["permissions"]["deny"] if r not in LIMITED]))
    write(w / ".claude/settings.json", json.dumps(local, indent=2) + "\n")
    o = _o(cli("wiki-check", cwd=w, env=env))
    want = "- FAIL source permission rules missing from .claude/settings.json:%s." % "".join(' "%s"' % r for r in LIMITED)
    assert want in o and NOTE in o.split(want)[1].split("\n")[0], o
    write(w / ".claude/settings.json", json.dumps(full, indent=2) + "\n")
    o = _o(cli("wiki-check", cwd=w, env=env))
    assert "source permission rules missing" not in o, o


@pytest.mark.checks("sources-cloud-off/cloud-missing-off")
def test_cloud_missing_off(ow):
    """Off, a limited tool's cloud-name denies are settings rules, but the
    cloud stop (cloud_missing) has nothing to ask for: the off stop comes
    first. On, the same wiki without settings lacks them."""
    w, _, _ = ow
    root, f = posix(w), posix(w / ".claude/sources/instances/tracker.md")
    assert readers.cloud_missing(root, posix(PLUGIN), f) == []
    cloud_on(w)
    miss = readers.cloud_missing(root, posix(PLUGIN), f)
    assert all(("deny", r) in miss for r in LIMITED), miss
