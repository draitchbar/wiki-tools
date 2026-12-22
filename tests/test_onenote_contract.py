"""The onenote contract's reader parts (docs/adr.md, 2 and 11;
plugins/wiki/sources/onenote/SOURCE.md): the `onenote`
plugin's MCP server bound with a Claude literal and an `@copilot` item per
operation, the nine shell denies its `## Bind` names, and the probe. The
binding and the denies are read from the contract's own text, so the text
and the tests can't drift: the binding validates, `sources settings --key`
renders seven allow rules and the nine denies, `select` picks the right
name in each client, and the denies refuse the script's sign-in and token
commands and a call to the token host in every shell, deciding check
`source_denies`, but pass commands that only name OneNote (plan section 7).
The state parts (W2, plan 2.6): `snapshot: repo`, the three file-snapshot
calls, the matrix, the two-sided edit rule, the required walk rows, the
stops and the cloud caveat; the no-state line the contract quotes is the one
file-snapshot prints. In-process (docs/adr.md, 6); made-up wiki and values."""

import re
import shutil

import contract
import file_snapshot
import pytest
import reader_checks
import readers
import sourcelib
from conftest import PLUGIN, TESTS, call_main, copytree, git, posix, write
from test_guard_copilot_names import INST, claude, copilot, deciding

ONENOTE = posix(PLUGIN / "sources" / "onenote" / "SOURCE.md")
TEXT = (PLUGIN / "sources" / "onenote" / "SOURCE.md").read_text(encoding="utf-8")
LIT = "mcp__plugin_onenote_onenote__"
LOCAL = readers.Session("claude-local", False, lambda _: "/bin/x")
CLOUD = readers.Session("claude-cloud", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")
CACHE_DIR = "~/.cache/wiki-sources/w/onenote/Garden/"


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
    rows = re.findall(r"^  \| ([a-z ]+) \| `([a-z-]+)` \|", caveat("Reader seen working"), re.M)
    return dict(rows)


def denies():
    """The `reader_deny` items the `## Bind` section lists, one per bullet."""
    return re.findall(r"^- `(Bash\(.*\))`$", section("Bind"), re.M)


DENY_COUNT = 9
OPS = {"show scope": "status", "list notebooks": "notebooks", "list sections": "sections",
       "list pages": "pages", "read page": "page", "read section": "section-export",
       "download page files": "files"}


def reader_items():
    return [item for op, t in tools().items()
            for item in ("%s: %s%s" % (op, LIT, t), "%s: mcp:onenote/%s @copilot" % (op, t))]


def instance(reader=None, deny=None):
    reader = reader_items() if reader is None else reader
    deny = denies() if deny is None else deny
    return ("---\nkey: onenote\ntype: onenote\nsections:\n  - Home notes > Garden\nstate:\n  - last_checked\n"
            "  - cursor\nreader:\n%sreader_deny:\n%s---\n\n## Reader\nMade-up reader notes.\n"
            % ("".join("  - %s\n" % i for i in reader), "".join("  - %s\n" % d for d in deny)))


def wiki_of(tmp_path, text):
    w = tmp_path / "ow"
    git(tmp_path, "init", "-q", "ow")
    write(w / "CLAUDE.md", "# W\n")
    write(w / INST / "onenote.md", text)
    return posix(w)


def select(w, sess, present):
    contract._cache.clear()
    c = contract.contract(w, "onenote", posix(PLUGIN))
    return readers.select(w, posix(PLUGIN), "%s/onenote.md" % contract.instance_dir(w), c, sess, set(present))


@pytest.fixture(scope="module")
def gw(tmp_path_factory):
    """The guard-wiki with only the OneNote instance, bound as bind-reader drafts it."""
    w = copytree(TESTS / "guard-wiki", tmp_path_factory.mktemp("on") / "gw")
    shutil.rmtree(w / INST)
    write(w / INST / "onenote.md", instance())
    return w


def test_contract_text_reads():
    """The table maps the seven operations of decision 8; `recent` and
    `search` are not in it; nine denies, none a PowerShell copy."""
    assert tools() == OPS
    assert len(denies()) == DENY_COUNT
    assert set(denies()) == {"Bash(*onenote.%s %s*)" % (ext, cmd) for ext in ("py", "sh")
                             for cmd in ("signin", "signout", "export-refresh", "refresh")} | {
        "Bash(*login.microsoftonline.com/*token*)"}
    assert not re.search(r"^- `PowerShell\(", section("Bind"), re.M)


def test_contract_validates(capsys):
    """The contract with its probe validates; the probe is show scope, then
    list notebooks (required)."""
    assert reader_checks.contract_errors(ONENOTE) == []
    assert reader_checks.validate_contract(ONENOTE)
    assert capsys.readouterr().err == ""
    assert readers.probe_ops(ONENOTE) == ["show scope", "list notebooks"]
    assert re.search(r"^probe: show scope, list notebooks\noperations:$", TEXT, re.M)


def test_binding_validates(tmp_path):
    """The two-client binding (seven literal and `@copilot` pairs) and the
    nine denies validate."""
    w = wiki_of(tmp_path, instance())
    contract._cache.clear()
    assert reader_checks.instance_errors(w, "onenote", posix(PLUGIN)) == []
    assert sourcelib.quietly(reader_checks.validate_instance, w, "onenote", posix(PLUGIN)) == (True, [])
    assert len(reader_items()) == 2 * len(OPS)


def test_select_per_client(tmp_path):
    """Claude (local and cloud) picks the literals, Copilot the dashed names
    of the `@copilot` items; the probe is show scope."""
    w = wiki_of(tmp_path, instance())
    for sess in (LOCAL, CLOUD):
        sel = select(w, sess, [LIT + t for t in OPS.values()])
        assert sel.out is None and dict(sel.picked) == {o: LIT + t for o, t in OPS.items()}
        assert sel.probe == ("show scope", LIT + "status")
    sel = select(w, COPILOT, ["onenote-" + t for t in OPS.values()])
    assert sel.out is None and dict(sel.picked) == {o: "onenote-" + t for o, t in OPS.items()}
    assert sel.probe == ("show scope", "onenote-status")


def test_select_probe_without_show_scope(tmp_path):
    """An instance binding only the required operations probes with list notebooks."""
    req = [i for i in reader_items() if not i.startswith(("show scope", "read section", "download page files"))]
    w = wiki_of(tmp_path, instance(req))
    sel = select(w, COPILOT, ["onenote-" + t for t in OPS.values()])
    assert sel.probe == ("list notebooks", "onenote-notebooks")


def test_settings_key(tmp_path, cli):
    """`sources settings onenote --key onenote`: exactly seven allow rules of
    the plugin's server (the literals) and the nine `Bash(...)` denies."""
    w = wiki_of(tmp_path, instance())
    o = cli("sources", "settings", "onenote", "--key", "onenote", cwd=w).out.decode("utf-8")
    allow = o[o.index('"allow"'):o.index('"deny"')]
    deny = o[o.index('"deny"'):]
    assert sorted(re.findall(r'"(%s[a-z-]+)"' % re.escape(LIT), allow)) == sorted(LIT + t for t in OPS.values())
    assert LIT not in deny and "onenote-" not in allow
    assert sorted(re.findall(r'"(Bash\([^"]*\))"', deny)) == sorted(denies())
    assert "Bash(" not in allow


PY = "/home/u/src/readers/plugins/onenote/scripts/onenote.py"
SH = "/home/u/src/readers/plugins/onenote/scripts/onenote.sh"
REFUSE = [
    pytest.param("python3 %s signin --browser" % PY, id="py-signin"),
    pytest.param("bash %s signout" % SH, id="sh-signout"),
    pytest.param("python3 %s export-refresh" % PY, id="py-export-refresh"),
    pytest.param("bash %s export-refresh" % SH, id="sh-export-refresh"),
    pytest.param("python3 %s refresh" % PY, id="py-refresh"),
    pytest.param("py -3 C:\\src\\readers\\plugins\\onenote\\scripts\\onenote.py signin --device", id="win-signin"),
    pytest.param("curl -d refresh_token=x https://login.microsoftonline.com/t/oauth2/v2.0/token", id="token-host"),
    pytest.param('curl -d refresh_token=x "https://login.microsoftonline.com/t/oauth2/v2.0/token"',
                 id="token-host-quoted"),
    pytest.param("curl -d refresh_token=x https://login.microsoftonline.com/common/oauth2/token", id="token-host-v1"),
    # The stated false positive: the host, then the word `token` later in any text.
    pytest.param('git commit -m "login.microsoftonline.com/ named; token notes"', id="token-false-positive"),
]
PASS = [
    pytest.param('git commit -m "onenote: refresh of the garden notes"', id="commit-refresh"),
    pytest.param('git commit -m "ingest onenote (3 pages); the signin page updated"', id="commit-signin"),
    pytest.param("ls %s && echo refresh done" % CACHE_DIR, id="ls-cache"),
    pytest.param('git commit -m "onenote: token refresh notes"', id="commit-token"),
    pytest.param("curl https://login.microsoftonline.com/", id="token-host-no-token-path"),
    # The stated gap (the contract's `## Bind`): a token URL followed by `?`
    # or `/`, and other endpoints, aren't matched; a guardrail only.
    pytest.param("curl https://login.microsoftonline.com/t/oauth2/v2.0/token?x=1", id="gap-token-query"),
    pytest.param("curl https://login.microsoftonline.com/t/oauth2/v2.0/token/", id="gap-token-slash"),
    pytest.param("curl https://login.microsoftonline.com/t/oauth2/v2.0/devicecode", id="gap-devicecode"),
]
# Claude's Bash and PowerShell tools; Copilot's shell tool arrives as Bash
# (docs/guard.md), with PowerShell text on Windows.
SHELLS = [("claude-bash", claude, "Bash"), ("claude-powershell", claude, "PowerShell"),
          ("copilot-shell", copilot, "Bash")]


@pytest.mark.parametrize("cmd", REFUSE)
def test_shell_denies_refuse(cmd, gw):
    for name, payload, tool in SHELLS:
        assert deciding(payload(tool, {"command": cmd}), gw) == "source_denies", name


@pytest.mark.parametrize("cmd", PASS)
def test_shell_denies_pass(cmd, gw):
    for name, payload, tool in SHELLS:
        assert deciding(payload(tool, {"command": cmd}), gw) != "source_denies", name


def test_mcp_tools_in_guard(gw):
    """The binding as the guard sees it. Claude: a bound `page` is checked
    (`reader_inputs` refuses an `out_dir` naming the wiki's settings, passes
    one in the cache), an unbound `recent` with the same input isn't.
    Copilot: a bound `page` in the cache passes, an unbound `recent` is
    refused by name."""
    ti = {"id": "0-made-up-page", "out_dir": CACHE_DIR, "no_attachments": True, "no_images": True}
    bad = dict(ti, out_dir=posix(gw / ".claude" / "settings.json"))
    assert deciding(claude(LIT + "page", ti), gw) == ""
    assert deciding(claude(LIT + "page", bad), gw) == "reader_inputs"
    assert deciding(claude(LIT + "recent", bad), gw) == ""
    assert deciding(copilot("onenote-page", ti), gw) == ""
    assert deciding(copilot("onenote-page", bad), gw) == "reader_inputs"
    assert deciding(copilot("onenote-recent", {}), gw) == "known_tool"
    # `walk` (W2): in the cache it passes; naming a source folder, refused.
    walk = dict(ti, walk=CACHE_DIR + "../walk.tsv")
    in_sources = dict(ti, walk=posix(gw / ".claude" / "sources" / "walk.tsv"))
    for payload, name in ((claude, LIT + "page"), (copilot, "onenote-page"),
                          (claude, LIT + "section-export"), (copilot, "onenote-section-export")):
        assert deciding(payload(name, walk), gw) == "", name
        assert deciding(payload(name, in_sources), gw) == "reader_inputs", name


def test_caveats_text():
    """Caveats: both tool-name forms, the plugin's server, `out_dir` under
    the cache, the sign-in line from `status`; the clone route is gone."""
    seen = caveat("Reader seen working")
    assert "`mcp__plugin_onenote_onenote__<tool>`" in seen and "`onenote-<tool>`" in seen
    assert "`read page: mcp:onenote/page @copilot`" in seen and "key `onenote`" in seen
    assert "never from a clone or a script path" in seen
    assert "`out_root`" in seen and "~/.cache/wiki-sources/<wiki>/<key>/<section>/" in seen
    assert "`recent` and `search` are not bound" in seen
    assert "`signinCommand`" in seen and "in a terminal" in seen
    assert "if it is null, take the sign-in line" in seen
    assert "pass it as `id` to `pages` or `section-export`" in seen
    assert "bash <clone>" not in TEXT and "onenote.sh <command>" not in TEXT
    assert "hence the clone" not in TEXT
    assert "the read rules are `Bash(bash */plugins/onenote/scripts/onenote.sh status)`" not in TEXT
    assert "allow it one rule per read command" not in TEXT


def test_probe_paragraph():
    head = TEXT.split("\n## Bind\n")[0]
    probe = next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))
    assert "the first of `show scope`, `list notebooks`" in probe
    assert "counts as Check's step 2" in probe and "a failed Check" in probe


def test_bind_names_denies_and_no_reader_paths():
    bind = section("Bind")
    assert "**Known reader: the `onenote` plugin's MCP server**" in bind
    assert "never a clone or a script path" in bind
    assert "no `PowerShell(...)` copies" in bind


# --- W2: the state in the repo (plan 2.6) ------------------------------------

NO_STATE = "file-snapshot: no saved state raw/state/<key>.tsv yet; every row is new."


def test_snapshot_repo_key():
    """`snapshot: repo` right after `cite_prefix`, outside the probe and
    operations lines (test_wiki_check's local-type-probe-groups replaces
    them as one block)."""
    assert re.search(r"^cite_prefix: OneNote\nsnapshot: repo\nprobe: ", TEXT, re.M)
    assert TEXT.count("\nsnapshot:") == 1


def test_no_state_line_is_file_snapshots(tmp_path):
    """The line Check quotes is what `compare --merge` prints for an
    onenote instance with no `raw/state/<key>.tsv` (repo mode from the
    contract), with the key filled in."""
    w = tmp_path / "sw"
    git(tmp_path, "init", "-q", "sw")
    write(w / INST / "garden.md", "---\nkey: garden\ntype: onenote\nsections:\n  - Home notes > Garden\n---\n")
    home = tmp_path / "home"
    write(home / ".cache/wiki-sources/sw/garden/walk.tsv", "1-a\tHome notes > Garden/1-a\tsha256:00\n")
    r = call_main(file_snapshot.main, ["garden", "compare", "--merge"], cwd=w, env={"HOME": posix(home)})
    assert r.rc == 0, r.merged
    assert NO_STATE.replace("<key>", "garden") in r.out.decode("utf-8")
    assert NO_STATE in section("Check")


def test_state_paragraph():
    """State: rows of id, path and hash in raw/state/<key>.tsv; no titles,
    no text; the cache keeps no page copies."""
    head = TEXT.split("\n## Bind\n")[0]
    state = next(ln for ln in head.splitlines() if ln.startswith("**State.**"))
    assert "`raw/state/<key>.tsv`" in state and "`{wiki} file-snapshot`" in state
    assert "No titles, no text" in state and "a row no wiki page cites is a skipped page" in state
    assert "`<cache>/walk.tsv`" in state and "the cache keeps no page copies" in state
    assert "**Snapshots.**" not in TEXT


def test_walk_rows_required():
    """A reader without walk rows stops the ingest, in every session: no
    fallback to cache snapshots; Check and Bind say so."""
    head = TEXT.split("\n## Bind\n")[0]
    walk = next(ln for ln in head.splitlines() if ln.startswith("**Walk rows are required.**"))
    assert "take no walk file (no `walk` input in the tool's schema, and none in the instance's `## Reader`" in walk
    assert "load the schema before deciding" in walk and "stop with nothing changed" in walk
    assert ("the plugin copy is too old (walk rows came with aitchbar-ai-tools `fcdcf2d`): update the reader; "
            "there is no fallback") in walk
    assert "If its bound read tools take no walk file, stop" in section("Check")
    assert "legacy" not in TEXT.lower()
    assert "A listed page with no walk row after that (a read cut short) is read with **read page** too" in TEXT
    assert "If that leaves `<cache>/walk.tsv` empty and there is no state file yet, don't save" in TEXT


def test_move_reads_old_snapshots():
    """The move is the only reader of the old cache snapshots: a wiki that
    hasn't moved yet keeps its skipped pages skipped."""
    move = next(ln for ln in section("List new").splitlines() if "**move to repo state**" in ln)
    assert "`<cache>/ingested/<section>/<created YYYY-MM-DD> <page title>.md`" in move
    assert "`<cache>/ingested/_skipped/`" in move and "`diff -B -w`" in move and "one last time" in move
    assert "a page with a `_skipped/` snapshot stays skipped" in move
    assert TEXT.count("_skipped/") == move.count("_skipped/")


def test_check_state_stop():
    """No state yet, with a cursor or citations: unattended or in a cloud
    session, Check stops with nothing changed; attended and local, the
    move. A never-ingested instance may start anywhere."""
    check = section("Check")
    assert "and `cursor_<key>` is set or a wiki page cites one of the instance's sections:" in check
    assert ("unattended or in a cloud session, stop with nothing changed and report "
            "`state not in the repo yet: run one attended ingest locally`") in check
    assert "attended and local, this ingest is the move" in check
    assert "With neither, go on anywhere: the empty-cursor rule." in check


RESEED = ("the reader's token refresh failed: check first that the environment's Allowed domains include "
          "`graph.microsoft.com` and `login.microsoftonline.com` (a blocked request fails the same way); "
          "if they do, re-seed the secret (`export-refresh`)")


def test_reseed_message():
    """M5: `working: false` is a failed Check, with the reader's error; the
    re-seed message only in the refresh mode, the Allowed domains first;
    else a new local sign-in. The status fields are in the table."""
    head = TEXT.split("\n## Bind\n")[0]
    probe = next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))
    assert "`working: false`); show the reader's error with it" in probe and "`token refresh failed (…)`" in probe
    mode = ("In the refresh mode (`status`'s `source` is `ONENOTE_REFRESH_TOKEN`, with a `refreshMode`; "
            "with no `source` field, as when the probe is `list notebooks`, a cloud session is the sign of it; "
            '**Caveats**, "In a cloud routine"), report "%s"' % RESEED)
    assert mode in probe
    assert "Otherwise the local sign-in has lapsed: the user signs in again in a terminal (`signinCommand`)" in probe
    assert '"%s"' % RESEED in caveat("In a cloud routine")
    row = next(ln for ln in caveat("Reader seen working").splitlines() if ln.startswith("  | show scope |"))
    assert "`source` in every mode" in row and "`refreshMode` in the refresh mode" in row
    for f in ("working", "error"):
        assert "`%s`" % f in row, f


def test_list_new_calls_in_order():
    """clear, compare --merge, save --merge, then the state file staged;
    no section picked: no call; the walk, never a glob of the cache (#237)."""
    ln = section("List new")
    calls = ["`{wiki} file-snapshot <key> clear`", "`{wiki} file-snapshot <key> compare --merge`",
             "`{wiki} file-snapshot <key> save --merge`", "`git add raw/state/<key>.tsv`"]
    step4 = ln.index("\n4. ")
    at = [ln.index(c) for c in calls[:2]] + [ln.index(c, step4) for c in calls[2:]]
    assert at == sorted(at), at
    assert "If none is picked, read nothing and make no `{wiki} file-snapshot` call" in ln
    assert "never by globbing `<cache>`" in ln
    assert "the walk file `<cache>/walk.tsv`" in ln
    assert "the snapshots hold the list" not in ln and "their rows are in the state file" in ln


def test_matrix():
    """The table of compare's lines against cited and uncited (plan 2.6;
    R-T4: a merged repeat goes to the two-sided edit check)."""
    rows = {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(
        r"^   \| (.+?) \| (.+?) \| (.+?) \|$", section("List new"), re.M)}
    assert rows["`compare` says"] == ("cited", "uncited")
    assert rows["`new`"][0].startswith("ingested earlier without a row") and "not proposed" in rows["`new`"][0]
    assert "with the cursor set, **edited?** (below) first" in rows["`new`"][0]
    assert rows["`new`"][0].endswith("with it empty, as ingested")
    assert rows["`new`"][1].startswith("**new**")
    assert rows["`changed (was unreadable)`"] == ("as `changed`, cited",
                                                  "**new** (it was never read); unattended, in the report only")
    assert rows["`changed (was ?)` (a merged repeat) or `changed`"][0] == "**edited?** (below)"
    assert rows["`changed (was ?)` (a merged repeat) or `changed`"][1].startswith("a skipped page changed")
    assert rows["`moved` (another section)"][1] == "nothing"
    assert rows["no line"] == ("unchanged", "still skipped")
    assert rows["any line whose token is `unreadable` (not `was unreadable`)"][0] == "**a page that can't be read** (below)"


def test_two_sided_edit_and_skips():
    """Edited? both ways; unattended a removed statement is a question; a
    page whose citations were all removed counts as skipped (M6 e); the
    unreadable row replaces the skipped-unreadable record (M6 a); a change
    of reader saves the walk (M6 b); the empty cursor gives cited pages
    rows (M6 c)."""
    ln = section("List new")
    assert "**Edited?** is two-sided" in ln and "**or** a statement the citing pages make from it is no longer in it" in ln
    assert "such a removed statement is an `unclear` question, never a silent change" in ln
    assert "A page whose citations were all removed (a merge, an audit fix) is uncited, so it counts as skipped" in ln
    assert "A failed **read section** leaves an `unreadable` row in the walk, a failed **read page** none" in ln
    assert "`_skipped/` snapshot holding only the line" not in ln
    assert "If the differences are only rendering, save the walk (step 4)" in ln
    assert "they get their rows with this ingest" in ln
    assert "**move to repo state**, once, attended and local" in ln


def test_bind_walk_row():
    """Bind test 5 checks one walk row."""
    test5 = next(ln for ln in section("Bind").splitlines() if ln.startswith("5. "))
    assert "the walk file `<cache>/walk.tsv`" in test5 and "the walk got one row" in test5
    assert "`<section path>/<page id>`" in test5 and "No row: test 5 fails" in test5


def test_caveats_state_and_cloud():
    """`walk` for page and section-export; `~` on Windows (m10); the cloud
    caveat: environment, timeout, the seed, never ONENOTE_ACCESS_TOKEN."""
    seen = caveat("Reader seen working")
    for op in ("read page", "read section"):
        row = next(ln for ln in seen.splitlines() if ln.startswith("  | %s |" % op))
        assert "`walk`" in row, op
    assert "`~/.cache/wiki-sources/<wiki>/<key>/walk.tsv`" in seen
    assert "On Windows the reader expands `~` by `USERPROFILE`, while the wiki's cache uses `HOME` first" in seen
    assert "`compare` says `no walk file` (fail closed)" in seen
    assert "Never set `ONENOTE_ACCESS_TOKEN` in the cloud" in seen
    assert "For an unattended run it reads `ONENOTE_ACCESS_TOKEN`" not in TEXT
    cloud = caveat("In a cloud routine")
    assert "`{plugin}/cloud/SETUP.md`, **Reader plugins**" in cloud
    assert "`ONENOTE_REFRESH_TOKEN=network-secret`" in cloud and "`MCP_TOOL_TIMEOUT=900000`" in cloud
    assert "`graph.microsoft.com` and `login.microsoftonline.com` allowed" in cloud
    assert "re-seed by day 80" in cloud and "up to 90 days" in cloud and "so read `working`" in cloud
    assert 're-seed the secret (`export-refresh`)' in cloud and "No titles, no text" in cloud


def test_retry_and_left_for_later():
    """Failed pages re-read before compare; no walk, no compare; a saved
    page that failed keeps its row (its walk rows deleted); a page left for
    later loses every walk row and holds the cursor; unreadable pages named
    by id."""
    ln = section("List new")
    assert ln.index("Re-read each page the reads report failed with **read page**") < ln.index(
        "Then run `{wiki} file-snapshot <key> compare --merge`")
    assert "there is no walk file or an empty one: skip `compare`" in ln
    step4 = ln[ln.index("\n4. "):]
    assert ("delete from `<cache>/walk.tsv` every row of a page left for later (a new page not yet decided, "
            "an edit not yet taken in) and of a page whose saved hash must stay") in step4
    assert "Name the unreadable pages by page id" in step4


def test_cloud_caveat_accounts_and_fallback():
    cloud = caveat("In a cloud routine")
    assert cloud.startswith("- **In a cloud routine** (Claude Code, the machine off; work accounts only, "
                            "personal accounts in the cloud are not supported yet): ")
    assert "only if the secret form has no Body parameter, the fallback `ONENOTE_REFRESH_TOKEN=<the token>`" in cloud
    assert "(it prints both dates)" in cloud


def test_unreadable_cursor_rules():
    """B: only a new failure holds the cursor; a saved `unreadable` that
    still fails doesn't; a saved hash keeps its row and holds it until it
    reads or the user moves on (then its `unreadable` row is saved); a page
    that reads again is never ingested unattended if uncited."""
    ln = section("List new")
    assert "   - **none** (`new`, token `unreadable`): the row is saved; the failure is new, so the page holds" in ln
    assert "   - **`unreadable`**, and it still fails (no line): nothing to do; it doesn't hold the cursor." in ln
    assert "   - **a hash** (`changed`, token `unreadable`): delete its walk rows before the save (step 4), so the hash stays" in ln
    assert ("It holds the cursor and is reported each run until it reads or, in an attended run, the user moves on "
            "from it") in ln
    assert "then keep its `unreadable` row in the walk, so it is saved, and it no longer holds the cursor" in ln
    assert ("unattended, an uncited one goes to the report only, never ingested (it may be a page skipped on "
            "purpose); attended, it is proposed as new") in ln
    assert "If a picked section has a page whose failure holds the cursor (step 2), or a page left for later," in ln


def test_unattended_left_out_and_empty_sections():
    """C: unattended, a raised question counts as taken in, a borderline page
    left out as skipped; neither holds the cursor. D(2): no walk, no save or
    git add, and with no state file the cursor stays."""
    ln = section("List new")
    assert ("Unattended, a page with a raised question counts as taken in (the question is where it waits), and a "
            "borderline page left out counts as skipped and is named in the report; neither holds the cursor.") in ln
    assert "skip `compare`, and step 4's save and `git add raw/state/<key>.tsv`, for this run" in ln
    assert "With no state file yet, leave `cursor_<key>` as it was too" in ln
