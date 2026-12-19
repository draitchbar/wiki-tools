"""The proton-files contract's reader parts (docs/plans/copilot-readers.md,
step P; plugins/wiki/sources/proton-files/SOURCE.md): the `proton`
plugin's MCP server bound with a Claude literal and an `@copilot` item per
operation, no denies, and the probe. The binding is read from the
contract's own text, so the text and the tests can't drift: the binding
validates, `sources settings --key` renders the six literals and the
narrowed cache rule, `select` picks the right name in each client, the
guard checks a bound tool's text inputs (a `download` into the cache
passes, one naming a protected path is refused) with no core change, and
the CLI stays denied in every shell. In-process (docs/adr.md, 6); made-up
wiki and values."""

import re
import shutil

import contract
import pytest
import reader_checks
import readers
import sourcelib
from conftest import PLUGIN, TESTS, copytree, git, posix, write
from test_guard_copilot_names import INST, claude, copilot, deciding

PROTON = posix(PLUGIN / "sources" / "proton-files" / "SOURCE.md")
TEXT = (PLUGIN / "sources" / "proton-files" / "SOURCE.md").read_text(encoding="utf-8")
LIT = "mcp__plugin_proton_proton__"
LOCAL = readers.Session("claude-local", False, lambda _: "/bin/x")
CLOUD = readers.Session("claude-cloud", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")
ROOT = "/my-files/Projects/alpha/plan 2026"
CACHE_RULE = "Edit(~/.cache/wiki-sources/*/*/**)"
DOC_REFUSAL = ("`proton: '<path>' is a Proton Doc or Sheet, which the CLI can't download; export it by "
               "hand.`")
OPS = {"status": "status", "changed since": "changed", "list folder": "list", "info": "info", "size": "size",
       "download": "download"}


def section(name):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), TEXT, re.M | re.S)
    assert m, name
    return m.group(1)


def caveat(head):
    """The Caveats bullet starting with **<head>**, with its indented lines."""
    m = re.search(r"^- \*\*%s.*?(?=^- |\Z)" % re.escape(head), section("Caveats"), re.M | re.S)
    assert m, head
    return m.group(0)


def tools():
    """{operation: tool} from the Caveats table of the reader seen working."""
    return dict(re.findall(r"^  \| ([a-z ]+) \| `([a-z-]+)` \|", caveat("Reader seen working"), re.M))


def bind_items():
    """{operation: (tool, copilot item)} from the `## Bind` bullets."""
    rows = re.findall(r"^- \*\*([a-z ]+)\*\*: `([a-z-]+)` \(`([^`]+)`\)$", section("Bind"), re.M)
    return {op: (t, item) for op, t, item in rows}


def reader_items():
    return [item for op, t in tools().items()
            for item in ("%s: %s%s" % (op, LIT, t), "%s: mcp:proton/%s @copilot" % (op, t))]


def instance(reader=None):
    reader = reader_items() if reader is None else reader
    return ("---\nkey: proton\ntype: proton-files\nroots:\n  - %s\nstate:\n  - last_checked\nreader:\n%s"
            "reader_allow:\n  - %s\n---\n\n## Reader\nMade-up reader notes.\n"
            % (ROOT, "".join("  - %s\n" % i for i in reader), CACHE_RULE))


def wiki_of(tmp_path, text):
    w = tmp_path / "pw"
    git(tmp_path, "init", "-q", "pw")
    write(w / "CLAUDE.md", "# W\n")
    write(w / INST / "proton.md", text)
    return posix(w)


def select(w, sess, present):
    contract._cache.clear()
    c = contract.contract(w, "proton-files", posix(PLUGIN))
    return readers.select(w, posix(PLUGIN), "%s/proton.md" % contract.instance_dir(w), c, sess, set(present))


@pytest.fixture(scope="module")
def gw(tmp_path_factory):
    """A copy of the guard-wiki with only the proton instance, bound as
    bind-reader drafts it (the shared guard-wiki's proton.md is untouched)."""
    w = copytree(TESTS / "guard-wiki", tmp_path_factory.mktemp("pr") / "gw")
    shutil.rmtree(w / INST)
    write(w / INST / "proton.md", instance())
    return w


def test_contract_text_reads():
    """The table and the Bind bullets map the six operations alike, each
    with its `mcp:proton/<tool> @copilot` item; Bind holds no shell item
    and no spelled-out literal (test_bind_reader's server pairing)."""
    assert tools() == OPS
    assert bind_items() == {op: (t, "%s: mcp:proton/%s @copilot" % (op, t)) for op, t in OPS.items()}
    bind = section("Bind")
    assert not re.search(r"^- `Bash\(", bind, re.M)
    assert LIT not in bind
    assert "`mcp__plugin_<plugin>_<server>__<tool>`, with plugin and server `proton`" in bind


def test_contract_validates(capsys):
    """The contract with its probe validates; the probe is status, then
    changed since (required); the cache rule is still recommended."""
    assert reader_checks.contract_errors(PROTON) == []
    assert reader_checks.validate_contract(PROTON)
    assert capsys.readouterr().err == ""
    assert readers.probe_ops(PROTON) == ["status", "changed since"]
    assert re.search(r"^cite_prefix: Proton\nprobe: status, changed since\noperations:$", TEXT, re.M)
    assert "recommended_tools:\n  - %s (download)\n" % CACHE_RULE in TEXT


def test_binding_validates(tmp_path):
    """The two-client binding (six literal and `@copilot` pairs) with no
    denies validates."""
    w = wiki_of(tmp_path, instance())
    contract._cache.clear()
    assert reader_checks.instance_errors(w, "proton", posix(PLUGIN)) == []
    assert sourcelib.quietly(reader_checks.validate_instance, w, "proton", posix(PLUGIN)) == (True, [])
    assert len(reader_items()) == 2 * len(OPS)


def test_select_per_client(tmp_path):
    """Claude (local and cloud) picks the literals, Copilot the dashed names
    of the `@copilot` items; the probe is status."""
    w = wiki_of(tmp_path, instance())
    for sess in (LOCAL, CLOUD):
        sel = select(w, sess, [LIT + t for t in OPS.values()])
        assert sel.out is None and dict(sel.picked) == {o: LIT + t for o, t in OPS.items()}
        assert sel.probe == ("status", LIT + "status")
    sel = select(w, COPILOT, ["proton-" + t for t in OPS.values()])
    assert sel.out is None and dict(sel.picked) == {o: "proton-" + t for o, t in OPS.items()}
    assert sel.probe == ("status", "proton-status")


def test_select_probe_without_status(tmp_path):
    """An instance binding only the required operations probes with changed since."""
    w = wiki_of(tmp_path, instance([i for i in reader_items() if not i.startswith("status")]))
    sel = select(w, COPILOT, ["proton-" + t for t in OPS.values()])
    assert sel.probe == ("changed since", "proton-changed")


def test_settings_key(tmp_path, cli):
    """`sources settings proton-files --key proton`: the six literals and
    the cache rule narrowed to the wiki and key as allow rules; the CLI's
    deny; no Copilot names, no literal denied."""
    w = wiki_of(tmp_path, instance())
    o = cli("sources", "settings", "proton-files", "--key", "proton", cwd=w).out.decode("utf-8")
    allow = o[o.index('"allow"'):o.index('"deny"')]
    deny = o[o.index('"deny"'):]
    assert sorted(re.findall(r'"(%s[a-z-]+)"' % re.escape(LIT), allow)) == sorted(LIT + t for t in OPS.values())
    assert '"Edit(~/.cache/wiki-sources/pw/proton/**)"' in allow
    assert '"Bash(proton-drive *)"' in deny
    assert "proton-drive" not in allow
    assert not re.search(r'"proton-[a-z]+"', allow) and LIT not in deny


def test_mcp_tools_in_guard(gw):
    """The binding as the guard sees it, with no core change: a bound
    `download` into the cache with the root as base passes, and `changed`
    with a `root` array; a `to` naming the wiki's settings or the plugins
    folder is refused by `reader_inputs`. Copilot refuses an unbound
    `proton-` tool by name; Claude leaves an unbound literal to its
    settings."""
    ok = {"path": ROOT + "/offers/a.pdf", "to": "~/.cache/wiki-sources/gw/proton", "base": ROOT}
    walk = {"since": "2026-12-01", "root": [ROOT, "/my-files/Projects/beta"]}
    bad = [dict(ok, to=posix(gw / ".claude" / "settings.json")), dict(ok, to="~/.claude/plugins/x")]
    for payload, pre in ((claude, LIT), (copilot, "proton-")):
        assert deciding(payload(pre + "download", ok), gw) == "", pre
        assert deciding(payload(pre + "changed", walk), gw) == "", pre
        for ti in bad:
            assert deciding(payload(pre + "download", ti), gw) == "reader_inputs", (pre, ti["to"])
    assert deciding(copilot("proton-trash", {"path": ROOT}), gw) == "known_tool"
    assert deciding(claude(LIT + "trash", {"path": ROOT}), gw) == ""


SHELLS = [("claude-bash", claude, "Bash"), ("claude-powershell", claude, "PowerShell"),
          ("copilot-shell", copilot, "Bash")]


def test_shell_still_denied(gw):
    """With the instance bound to the server, the CLI stays denied in every shell."""
    for name, payload, tool in SHELLS:
        assert deciding(payload(tool, {"command": "proton-drive filesystem list /"}), gw) == "source_denies", name


def test_probe_paragraph():
    head = TEXT.split("\n## Bind\n")[0]
    probe = next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))
    assert "the first of `status`, `changed since`" in probe
    assert "a failed Check" in probe and "in a terminal" in probe and "never in this session" in probe
    assert "counts as that step's" in probe
    assert "`never` when this run checks the source (Check's step 2), otherwise `\"<last_checked_<key>>\"`" in probe
    assert "A run with neither Check nor List new (an audit, a clarify re-read) uses today's date instead" in probe
    assert ("a **changed since** probe can't tell a missing sign-in from another error, so report the CLI's "
            "error and name `proton-drive auth login` (in a terminal, by the user) as one possible cause") in probe
    assert probe.index("never in this session. So is a result saying the CLI isn't found") < probe.index(
        "Only **status** points to the sign-in")
    assert "show the reader's whole message (for the known reader the part after `CLI said:`" in probe
    assert "a sign-in is the likely one" in probe
    assert "run **status** if it is bound" not in probe


def test_changed_since_timeout():
    """The walk takes minutes: the user raises the client's timeout (named
    only in Caveats) and restarts it; per-root calls may time out only for
    queueing behind the old walk, so a root is too large only after the
    restart; skipped names make the walk incomplete."""
    op = next(ln for ln in TEXT.splitlines() if ln.startswith("- **changed since** (required)"))
    assert "ask the user to raise the client's tool timeout and restart the client" in op
    assert "MCP_TOOL_TIMEOUT" not in op and "later calls queue behind that walk" in op
    assert "a call per root can time out only because it waits" in op
    assert "one call per root, each with that one root, merging the lists by date" in op
    assert ("Conclude that a single root is too large, and ask the user for a narrower root, only when it still "
            "times out after the client's restart") in op
    assert "the walk is incomplete" in op and "If a single root still times out" not in op
    assert "only after a restart does a timeout on one root mean the root is too large" in caveat("Reader seen working")
    assert "timeout of 10 minutes" not in TEXT


def test_caveats_text():
    """Caveats: both tool-name forms, the plugin's server, `to` in the
    cache and the root as `base`, the prerequisites, `\\/` as printed, saved results, the
    server start, the OCR path file, the old user rule; the clone and shell
    routes are gone."""
    seen = caveat("Reader seen working")
    assert "`mcp__plugin_proton_proton__<tool>`" in seen and "`proton-<tool>`" in seen
    assert "`download: mcp:proton/download @copilot`" in seen and "key `proton`" in seen
    assert "never from a clone or a script path" in seen
    assert all("`%s%s`" % (LIT, t) in seen for t in OPS.values())
    assert '`"~/.cache/wiki-sources/<wiki>/<key>"`' in seen and "`base`: the file's root" in seen
    assert "the reader must receive one backslash, exactly as printed (`/my-files/a\\/b.pdf`)" in seen
    assert ("wherever your call is written as JSON (always for an item of `root`, and for every input if your "
            "tool calls are written as JSON), that is `\\\\/`") in seen
    assert "in JSON write it" not in TEXT and "`proton: downloaded to <local path>`" in seen
    assert "Can't reach the drive: only `status` points to the sign-in" in seen and "so run `status` to tell" in seen
    assert "`sign in by hand in a terminal: proton-drive auth login. CLI said: <the CLI's first 200 characters>`" in seen
    assert "treat a sign-in as the likely cause, not a certain one" in seen
    assert "for `list`, `info`, `size` and `download` the CLI's warnings (its stderr)" in seen
    assert "at `f93580f` or later" in seen and "84fe960" not in TEXT
    assert ("`/my-files/a\\/b.pdf` with the base `/my-files` lands as `b.pdf` in a folder `a\\` on Linux "
            "(on Windows `a`), and the reported path (`<cache>/a\\/b.pdf`) is where it is") in seen
    assert DOC_REFUSAL in seen
    assert "(or any call)" not in TEXT
    assert "read it with the file-view tool by line ranges, to its end, and check for the reader's notes" in seen
    assert "{wiki} expand-saved <key> '<ms>-copilot-tool-output-<32 hex>.txt'" in seen
    assert "`expand-saved: wrote <path> (<n> lines, longest <m> characters)`" in seen
    assert "If `expand-saved` refuses it (`isn't JSON`), read the saved file by line ranges as it is" in seen
    assert "Never parse a saved result with a shell command or a script" in seen and "parsed too" not in seen
    assert "past that (a `changed` with `never` on a large root), call it once per root" in seen
    assert "the client's MCP tool timeout is the user's to raise" in seen and "`MCP_TOOL_TIMEOUT`" in seen
    assert "Copilot CLI on Linux isn't claimed by the reader yet" in seen
    assert "fix that and restart the client, don't rebind" in caveat("Server didn't start")
    assert "`Proton Drive reader (proton plugin):`" in seen and "`USERPROFILE`" in seen
    pre = caveat("Prerequisite, per machine")
    assert "`uv`" in pre and "PATH" in pre and "`proton-drive auth login`" in pre
    settings = caveat("Settings")
    assert "`( ) ' & !`" in settings and "remove it by hand" in settings
    assert "not in a cloud session" in TEXT.lower()
    for old in ("loaded from a local clone", '--root "<root>"', '--to "<cache>" --base', "timeout of 10 minutes",
                "commands are in its skill", "Allow the reader's command yourself"):
        assert old not in TEXT, old


def test_size_and_reader_fixes():
    """size counts trashed files (the CLI's help), folders only, no
    unsourced revision claim. The reader at f93580f fixed the `\\/` paths
    and refuses a Proton Doc or Sheet on download, so the workarounds are
    gone; Fetch still skips `p` lines, and a Doc refusal is no failed run
    (Fetch lists it, Resolve citation marks it source-missing)."""
    assert "**size** takes folders only and counts every file below the folder, trashed ones too" in TEXT
    assert "all revisions" not in TEXT
    for old in ("use its folder", "a reader bug", "until the reader fixes it", "look in its folder below",
                "it wasn't downloaded", "is not downloaded", "doesn't check for a Proton Doc"):
        assert old not in TEXT, old
    fetch = section("Fetch")
    assert fetch.startswith("Skip `p` lines (Proton Docs and Sheets") and "list them for the user" in fetch
    doc = "A download refused as a Proton Doc or Sheet"
    assert doc + " is not a failed run: list the file for the user as not ingested" in fetch
    resolve = section("Resolve citation")
    assert doc in resolve and "is not a failed run: mark it `source-missing`" in resolve
    assert "Glob the part after its last `/`, since locally every `/` separates" in resolve
    assert "its `\\/` read as one folder separator (on Windows the folder is `a`, not `a\\`)" in resolve
    refuses = next(ln for ln in section("Caveats").splitlines() if ln.startswith("- If the reader refuses"))
    assert "stop and show the user the message. One exception: a download refused as a Proton Doc" in refuses
    assert DOC_REFUSAL in refuses and "in Resolve citation, mark it `source-missing`" in refuses
    assert "or `<cache>/<the file's name as printed>` for a file that is itself a root" in TEXT
    assert "(for a file that is itself a root, its name), as printed" in section("Bind")


def test_cancel_note():
    """A client that sends notifications/cancelled stops the walk; one that
    doesn't leaves it running; which clients send it isn't checked live."""
    seen = caveat("Reader seen working")
    assert ("A client that sends `notifications/cancelled` when it gives up stops the walk, and the next call "
            "doesn't wait; one that doesn't leaves the walk running") in seen
    assert "Whether Claude Code and Copilot CLI send it on a timeout isn't checked live yet" in seen
    assert "doesn't stop a walk the client gave up on" not in TEXT
    op = next(ln for ln in TEXT.splitlines() if ln.startswith("- **changed since** (required)"))
    assert "unless the client cancelled the call when it gave up (**Caveats**)" in op
    assert "notifications/cancelled" not in op
    moving = caveat("Moving an existing instance")
    assert "update the plugin in each client to `f93580f` or later first" in moving
