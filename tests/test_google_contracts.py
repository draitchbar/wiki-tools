"""The contracts that read Google through its own remote MCP servers
(docs/adr.md, 26; docs/google-setup.md), beside the claude.ai connectors: one Service per contract, so a
further contract is one more entry in SERVICES. The bound tools and the
denies are read from the contract's own `## Bind`, and checked against the
servers' public tools/list (tests/fixtures/google-mcp/tools.json: names and
readOnlyHint). Drafted instances in both item orders validate; `select`
follows the order in Claude and takes Google's server in Copilot; an
instance bound only to the connector works as before. In-process
(docs/adr.md, 6); made-up ids."""

import json
import re
import shutil
from typing import NamedTuple

import contract
import pytest
import reader_checks
import readers
import sourcelib
from conftest import GMAIL_DENY, GMAIL_OPS, GMAIL_T, PLUGIN, TESTS, cloud_on, copytree, git, posix, write
from test_guard_copilot_names import INST, claude, copilot, deciding

FIXTURE = json.loads((TESTS / "fixtures" / "google-mcp" / "tools.json").read_text(encoding="utf-8"))
SETUP = (TESTS.parent / "docs" / "google-setup.md").read_text(encoding="utf-8")
LOCAL = readers.Session("claude-local", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")


class Service(NamedTuple):
    type: str
    server: str  # Google's server key
    connector: str  # the connector's literals, up to the tool
    con_tools: dict  # operation: the connector's tool
    con_deny: tuple
    probe: str
    params: str  # the instance's parameter lines
    read_deny: set  # read tools denied too
    unbound: set  # operations Google's server can't do
    con_head: str  # what opens the connector's part of `## Bind`
    default: str  # the reader the bind question recommends in Claude

    @property
    def path(self):
        return posix(PLUGIN / "sources" / self.type / "SOURCE.md")

    @property
    def text(self):
        return (PLUGIN / "sources" / self.type / "SOURCE.md").read_text(encoding="utf-8")


DRIVE = Service(
    type="google-drive", server="google_drive", connector="mcp__claude_ai_Google_Drive__",
    con_tools={"get item": "get_file_metadata", "list folder": "search_files", "search by name": "search_files",
               "read file": "read_file_content", "download file": "download_file_content",
               "list revisions": "list_file_revisions"},
    con_deny=("create_file", "copy_file", "update_file", "share_file", "trash_file", "request_access",
              "get_file_permissions"),
    probe="get item", params="folders:\n  - Receipts (1AbCdEf)\n", read_deny={"get_file_permissions"},
    unbound={"show scope"}, con_head="**The connector**", default="Google's server")
GMAIL = Service(
    type="gmail", server="google_gmail", connector=GMAIL_T, con_tools=GMAIL_OPS, con_deny=GMAIL_DENY,
    probe="list labels", params="labels:\n  - Receipts\n", read_deny={"list_drafts", "get_draft"},
    unbound={"show scope", "download attachment"}, con_head="**The claude.ai Gmail connector.**",
    default="the connector")
SERVICES = [pytest.param(DRIVE, id="google-drive"), pytest.param(GMAIL, id="gmail")]
each = pytest.mark.parametrize("svc", SERVICES)


def section(svc, name):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), svc.text, re.M | re.S)
    assert m, name
    return m.group(1)


def google_tools(svc):
    """{operation: Google's tool} from the table in `## Bind`."""
    return dict(re.findall(r"^\| ([a-z ]+) \| `([a-z_]+)`", section(svc, "Bind"), re.M))


def google_deny(svc):
    """The tools the `- **Deny**` bullet of `## Bind` names."""
    line = next(ln for ln in section(svc, "Bind").splitlines() if ln.startswith("- **Deny**"))
    return re.findall(r"`([a-z_]+)`", line.split(" Never call ")[0])


def google_items(svc, mark=""):
    return ["%s: mcp:%s/%s%s" % (op, svc.server, t, mark) for op, t in google_tools(svc).items()]


def connector_items(svc):
    return ["%s: %s%s" % (op, svc.connector, t) for op, t in svc.con_tools.items()]


def instance(svc, reader, mark=None, con=True):
    """An instance of svc with these reader items, the connector's denies
    (con) and Google's, marked mark (None: without them)."""
    deny = [svc.connector + t for t in svc.con_deny] if con else []
    deny += [] if mark is None else ["mcp:%s/%s%s" % (svc.server, t, mark) for t in google_deny(svc)]
    return ("---\nkey: g\ntype: %s\n%sstate:\n  - last_checked\nreader:\n%sreader_deny:\n%s---\n\n## Reader\n"
            "Made-up readers.\n\n### mcp:%s\ngoogle notes\n\n### %s\nconnector notes\n"
            % (svc.type, svc.params, "".join("  - %s\n" % i for i in reader), "".join("  - %s\n" % i for i in deny),
               svc.server, svc.connector.rstrip("_")))


def google_first(svc):
    """Google's items first. Operations only the connector does are left out:
    Gmail's **download attachment** can't use Google's attachment IDs."""
    con = [i for i in connector_items(svc) if i.split(":")[0] in google_tools(svc)]
    return instance(svc, google_items(svc) + con, "")


def connector_first(svc):
    return instance(svc, connector_items(svc) + google_items(svc), "")


def copilot_added(svc):
    """What a Copilot bind makes of a connector-bound instance."""
    return instance(svc, connector_items(svc) + google_items(svc, " @copilot"), " @copilot")


def google_only(svc):
    return instance(svc, google_items(svc), "", con=False)


def google_only_copilot(svc):
    return instance(svc, google_items(svc, " @copilot"), " @copilot", con=False)


def wiki_of(tmp_path, text):
    w = tmp_path / "gmw"
    git(tmp_path, "init", "-q", "gmw")
    write(w / "CLAUDE.md", "# W\n")
    write(w / INST / "g.md", text)
    contract._cache.clear()
    return posix(w)


def found(svc, w, sess, *names):
    """select's result for a session that has the tools in names."""
    contract._cache.clear()
    c = contract.contract(w, svc.type, posix(PLUGIN))
    return readers.select(w, posix(PLUGIN), contract.instance_dir(w) + "/g.md", c, sess,
                          {n for ns in names for n in ns})


def con_names(svc):
    return {op: svc.connector + t for op, t in svc.con_tools.items()}


def google_names(svc):
    return {op: "mcp__%s__%s" % (svc.server, t) for op, t in google_tools(svc).items()}


def con_both(svc):
    """The connector's tools for the operations Google's server does too."""
    return {o: n for o, n in con_names(svc).items() if o in google_tools(svc)}


def copilot_names(svc):
    return {op: "%s-%s" % (svc.server, t) for op, t in google_tools(svc).items()}


@each
def test_contract_validates(svc, capsys):
    """The contract is valid with its probe, and the known readers do every operation but the unbound ones."""
    assert reader_checks.contract_errors(svc.path) == []
    assert reader_checks.validate_contract(svc.path)
    assert capsys.readouterr().err == ""
    assert readers.probe_ops(svc.path) == [svc.probe]
    levels = dict(filter(None, map(contract.operation, contract.list_(svc.path, "operations"))))
    assert set(google_tools(svc)) == set(levels) - svc.unbound
    assert {o for o, lv in levels.items() if lv == "required"} <= set(google_tools(svc))
    head = svc.text.split("\n## Bind\n")[0]
    assert "`%s`" % svc.probe in next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))


@each
def test_tools_match_fixture(svc):
    """Every bound tool is one of the server's read tools; every other tool
    (readOnlyHint false or absent) is denied, with the read tools the
    contract denies too; the rest are named as unbound."""
    tools = FIXTURE[svc.server]
    reads = {t for t, ro in tools.items() if ro is True}
    bound, deny = set(google_tools(svc).values()), google_deny(svc)
    assert bound <= reads
    assert len(deny) == len(set(deny)) and set(deny) == (set(tools) - reads) | svc.read_deny
    for t in reads - bound - set(deny):
        assert "`%s`" % t in section(svc, "Bind"), t
    assert set(svc.con_deny) <= set(re.findall(r"`([a-z_]+)`", section(svc, "Bind").split("\n" + svc.con_head, 1)[1]))


@each
@pytest.mark.parametrize("draft", [google_first, connector_first, copilot_added, google_only,
                                   google_only_copilot])
def test_drafted_instances_validate(svc, draft, tmp_path):
    w = wiki_of(tmp_path, draft(svc))
    assert reader_checks.instance_errors(w, "g", posix(PLUGIN)) == []
    assert sourcelib.quietly(reader_checks.validate_instance, w, "g", posix(PLUGIN)) == (True, [])


@each
def test_select_follows_order(svc, tmp_path):
    """Claude with both readers takes the instance's first; with one, that
    one. Copilot takes Google's whatever the order."""
    google, con, both = google_names(svc), con_names(svc), con_both(svc)
    w = wiki_of(tmp_path, google_first(svc))
    sel = found(svc, w, LOCAL, google.values(), con.values())
    assert sel.out is None and dict(sel.picked) == google
    assert sel.probe == (svc.probe, google[svc.probe])
    assert dict(found(svc, w, LOCAL, con.values()).picked) == both
    assert dict(found(svc, w, COPILOT, copilot_names(svc).values()).picked) == copilot_names(svc)
    write(tmp_path / "gmw" / INST / "g.md", connector_first(svc))
    sel = found(svc, w, LOCAL, google.values(), con.values())
    assert sel.out is None and dict(sel.picked) == con and sel.probe == (svc.probe, con[svc.probe])
    assert dict(found(svc, w, LOCAL, google.values()).picked) == google
    sel = found(svc, w, COPILOT, copilot_names(svc).values())
    assert sel.out is None and dict(sel.picked) == copilot_names(svc)
    assert sel.probe == (svc.probe, copilot_names(svc)[svc.probe])


@each
def test_select_copilot_only_items(svc, tmp_path):
    """Google's items marked `@copilot`: Claude keeps the connector, also
    when it has a server of that key; a session with neither is out."""
    w = wiki_of(tmp_path, copilot_added(svc))
    sel = found(svc, w, LOCAL, google_names(svc).values(), con_names(svc).values())
    assert dict(sel.picked) == con_names(svc)
    assert dict(found(svc, w, COPILOT, copilot_names(svc).values()).picked) == copilot_names(svc)
    assert found(svc, w, LOCAL, google_names(svc).values()).out is not None
    assert found(svc, w, COPILOT).out is not None


@each
def test_google_only_instance(svc, tmp_path, cli):
    """Only Google's items: untagged, both clients read and Claude needs the
    rules; all `@copilot`, Claude has no reader and needs no rule."""
    w = wiki_of(tmp_path, google_only(svc))
    sel = found(svc, w, LOCAL, google_names(svc).values(), con_names(svc).values())
    assert sel.out is None and dict(sel.picked) == google_names(svc)
    assert dict(found(svc, w, COPILOT, copilot_names(svc).values()).picked) == copilot_names(svc)
    assert settings(cli, svc, w) == (set(google_names(svc).values()),
                                     {"mcp__%s__%s" % (svc.server, t) for t in google_deny(svc)})
    write(tmp_path / "gmw" / INST / "g.md", google_only_copilot(svc))
    assert found(svc, w, LOCAL, google_names(svc).values(), con_names(svc).values()).out is not None
    sel = found(svc, w, COPILOT, copilot_names(svc).values())
    assert sel.out is None and dict(sel.picked) == copilot_names(svc)
    out = cli("sources", "settings", svc.type, "--key", "g", cwd=w).out.decode("utf-8")
    assert svc.server not in out, out


def settings(cli, svc, w):
    """The allow and the deny rules `sources settings --key` prints."""
    o = cli("sources", "settings", svc.type, "--key", "g", cwd=w).out.decode("utf-8")
    allow, deny = o[o.index('"allow"'):o.index('"deny"')], o[o.index('"deny"'):]
    return (set(re.findall(r'"(mcp__[A-Za-z0-9_]+)"', allow)), set(re.findall(r'"(mcp__[A-Za-z0-9_]+)"', deny)))


@each
def test_settings_untagged(svc, tmp_path, cli):
    """Untagged items need Claude's rules: both readers' reads allowed and
    denies denied; check-settings reports each until it is there. Tagged
    ones need none."""
    w = wiki_of(tmp_path, google_first(svc))
    con_deny = {svc.connector + t for t in svc.con_deny}
    rules = {"mcp__%s__%s" % (svc.server, t) for t in google_deny(svc)}
    allow, deny = settings(cli, svc, w)
    assert allow == {*google_names(svc).values(), *con_both(svc).values()} and deny == rules | con_deny
    write(tmp_path / "gmw/.claude/settings.json", json.dumps(
        {"permissions": {"allow": sorted(con_names(svc).values()), "deny": sorted(con_deny)}}))
    r = cli("sources", "check-settings", cwd=w)
    out = (r.out + r.err).decode("utf-8")
    assert r.rc != 0 and all(n in out for n in rules | set(google_names(svc).values())), out
    write(tmp_path / "gmw/.claude/settings.json", json.dumps(
        {"permissions": {"allow": sorted(allow), "deny": sorted(deny)}}))
    r = cli("sources", "check-settings", cwd=w)
    assert r.rc == 0, r
    write(tmp_path / "gmw" / INST / "g.md", copilot_added(svc))
    assert settings(cli, svc, w) == (set(con_names(svc).values()), con_deny)


@each
def test_connector_only_instance(svc, tmp_path, cli):
    """An instance bound to the connector before Google's server: valid with
    no migration, the same tools and rules, flat notes allowed, and no
    reader in Copilot."""
    text = instance(svc, connector_items(svc)).split("\n### mcp:")[0] + "\n"
    assert svc.server not in text
    w = wiki_of(tmp_path, text)
    assert sourcelib.quietly(reader_checks.validate_instance, w, "g", posix(PLUGIN)) == (True, [])
    sel = found(svc, w, LOCAL, con_names(svc).values())
    assert sel.out is None and dict(sel.picked) == con_names(svc)
    assert sel.probe == (svc.probe, con_names(svc)[svc.probe])
    assert settings(cli, svc, w) == (set(con_names(svc).values()), {svc.connector + t for t in svc.con_deny})
    r = cli("sources", "show", "g", cwd=w)
    assert r.rc == 0 and b"Check needed" not in r.out, r
    assert found(svc, w, COPILOT).out is not None


@each
def test_show_notes_per_client(svc, tmp_path):
    """A session sees only the notes of the readers it can use."""
    w = wiki_of(tmp_path, copilot_added(svc))
    f, c = contract.instance_dir(w) + "/g.md", contract.contract(w, svc.type, posix(PLUGIN))
    cp = readers.show_lines(w, posix(PLUGIN), f, c, COPILOT)
    assert "google notes" in cp and "connector notes" not in cp
    loc = readers.show_lines(w, posix(PLUGIN), f, c, LOCAL)
    assert "connector notes" in loc and "google notes" not in loc


@each
def test_guard(svc, tmp_path):
    """With the instance bound the guard passes the bound reads and refuses
    every denied tool in both clients, and in Copilot any other tool of the
    server."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    shutil.rmtree(w / INST)
    write(w / INST / "g.md", google_first(svc))
    for t in set(google_tools(svc).values()):
        assert deciding(copilot("%s-%s" % (svc.server, t), {}), w) == "", t
        assert deciding(claude("mcp__%s__%s" % (svc.server, t), {}), w) == "", t
    for t in google_deny(svc):
        assert deciding(copilot("%s-%s" % (svc.server, t), {}), w) == "source_denies", t
        assert deciding(claude("mcp__%s__%s" % (svc.server, t), {}), w) == "source_denies", t
    left = {t for t, ro in FIXTURE[svc.server].items() if ro} - set(google_tools(svc).values()) - set(google_deny(svc))
    for t in left:
        assert deciding(copilot("%s-%s" % (svc.server, t), {}), w) == "known_tool", t


@each
def test_procedures_name_no_reader(svc):
    """The readers' tools and servers are named in Bind and Caveats only;
    no word of the dropped CLI reader."""
    for name in ("Check", "List new", "Fetch", "Mark ingested", "Cite", "Resolve citation"):
        sec = section(svc, name)
        assert "mcp__" not in sec and "mcp:" not in sec and svc.server not in sec, name
        for t in FIXTURE[svc.server]:
            assert t not in sec, (name, t)
    assert "gws" not in svc.text


def test_drive_downloads_text():
    """Drive: base64 is decoded only from a file the client saved, never
    retyped; the notes that say how Google's server differs, with the
    connector's behaviour as the default."""
    fetch, bind = section(DRIVE, "Fetch"), section(DRIVE, "Bind")
    assert "Never retype base64" in fetch and "Write the base64 text" not in DRIVE.text
    assert "otherwise report the file as skipped, with its size" in fetch
    assert "must equal the file's size from **get item**" in fetch
    assert "--raw" in fetch and "<ms>-copilot-tool-output-<32 hex>.txt" in fetch
    # Seen live: Copilot CLI saves JSON, Claude Code the raw file.
    assert "(no `--raw`). **Claude Code:** a binary file saved as raw bytes" in bind
    for note in ("comments: never", "PDFs: download first", "download limit: 10 MB"):
        assert "`%s`" % note in bind, note
    head = DRIVE.text.split("\n## Bind\n")[0]
    assert "comments when they may matter, PDFs through **read file**, no known limit" in head
    assert "{wiki} expand-saved <key> '<saved file>'" in head


def test_core_base64_rule():
    """The core file-reading rules agree: the model writes base64 out only
    where a contract says so (Gmail's and Teams' do), and name no source."""
    core = (PLUGIN / "skills" / "ingest" / "reading-files.md").read_text(encoding="utf-8")
    line = next(ln for ln in core.splitlines() if ln.startswith("- **Base64 downloads**"))
    assert "Write base64 into a file yourself only where the source's contract says so" in line
    assert "a file you wrote the base64 into" not in core and "Google" not in line


def test_drive_probe_and_choice_text():
    """A folder that can't be opened is no failed probe, anything unclear
    is; the bind question states what Google's server may lose in Claude."""
    head, bind = DRIVE.text.split("\n## Bind\n")[0], section(DRIVE, "Bind")
    folder = next(ln for ln in head.splitlines() if ln.startswith("- **About this folder**"))
    assert "no failed probe" in folder and "Check's step 3" in folder and "goes on with the other folders" in folder
    other = next(ln for ln in head.splitlines() if ln.startswith("- **Anything else**"))
    assert "or unclear" in other and "isn't enabled" in other and "a failed Check" in other
    choice = next(ln for ln in bind.splitlines() if ln.startswith("**The order is the choice.**"))
    assert "recommending Google's server" in choice and "under about 37 KB" in choice
    assert "recommend the connector instead" in choice and "hasn't been seen" in choice


@each
def test_bind_default(svc):
    """The bind question recommends the owner's default per source."""
    choice = next(ln for ln in section(svc, "Bind").splitlines() if ln.startswith("**The order is the choice.**"))
    assert "ask which one this source uses, recommending %s, and say the trade-off" % svc.default in choice


def test_gmail_attachment_text():
    """Gmail: Google's server downloads nothing, so a Google-first instance
    drops the connector's download item; the bind question says the cost."""
    bind = section(GMAIL, "Bind")
    choice = next(ln for ln in bind.splitlines() if ln.startswith("**The order is the choice.**"))
    assert "no attachment can be fetched" in choice and "falls back to the connector, such as a cloud one" in choice
    assert "With Google's server first, leave out the connector's **download attachment** item" in choice
    assert "draft `reader_allow` with `Edit(~/.cache/wiki-sources/*/*/**)`" in choice
    assert "**no attachment download** in any client" in bind
    assert "otherwise ask the user to save it to `raw/`" in section(GMAIL, "Fetch")
    assert con_both(DRIVE) == con_names(DRIVE)
    assert set(con_names(GMAIL)) - set(con_both(GMAIL)) == {"download attachment"}


def test_gmail_labels_every_ingest():
    """Gmail: a renamed or deleted label finds nothing without an error, so
    every ingest, not only one that runs Check, compares the labels with the
    probe's list before it lists anything."""
    head = GMAIL.text.split("\n## Bind\n")[0]
    probe = next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))
    assert "every error is a failed Check" in probe
    assert "**Every ingest** compares the instance's labels with this list as Check's step 3 says" in probe
    assert "missing or differs, do that step and list nothing until it is settled" in probe
    assert "unattended: the source fails" in probe and "audit or clarify re-read goes on" in probe
    assert "If a name is missing or differs" in section(GMAIL, "Check")


def test_gmail_already_held_text():
    """Gmail: a new thread is never taken for a known one by its subject,
    sender and day; the comparison is only for rows of another or an unnamed
    reader, so each row names its reader before the thread IDs."""
    head, new = GMAIL.text.split("\n## Bind\n")[0], section(GMAIL, "List new")
    lines = new.splitlines()
    held = next(ln for ln in lines if ln.startswith("**Already held.**"))
    assert "only if they cite it **and** already state its facts" in held
    assert "same subject, sender and day is not enough" in held and "When in doubt, it is new" in held
    rows = next(ln for ln in lines if ln.startswith("- **Another reader's rows:**"))
    assert "only where any row of this key that names threads came through another reader, or doesn't say which" in rows
    assert "read again, once" in rows and "12 threads checked" in rows and "Never skip reading it" in rows
    assert "read it, and all of it is new, but for the two cases below" in new
    assert "rows that read threads but name no thread IDs and the citation is older than its first row with them" in new
    assert "1 skipped (reader: claude.ai connector); thread IDs: 18f0a1b2c3d4e5f6" in head
    assert "`(reader: google_gmail)`" in head


def test_gmail_list_new_text():
    """Gmail: paging by token with the connector's split kept as the
    default; message dates and row dates are compared in one time zone."""
    head, new = GMAIL.text.split("\n## Bind\n")[0], section(GMAIL, "List new")
    assert "A missing line means `next page: no` and `newest dates: thread dates`" in head
    for note in ("next page: yes", "newest dates: search threads"):
        assert "`%s`" % note in section(GMAIL, "Bind") and "`%s`" % note in new, note
    assert "first page is full and has no next-page field is split" in new and "halve its date range" in new
    assert "Compare the two in one time zone" in new and "if the row is only one day later" in new


def test_gmail_cloud_takes_connector(tmp_path):
    """A cloud session has the connector only, under its cloud names: it
    reads through it in either order, without downloads where Google's server is first."""
    w = wiki_of(tmp_path, google_first(GMAIL))
    cloud_on(tmp_path / "gmw")
    cloud = readers.Session("claude-cloud", False, lambda _: "/bin/x")
    want = {o: n.replace(GMAIL_T, "mcp__Gmail__") for o, n in con_names(GMAIL).items()}
    for draft in (google_first, connector_first, copilot_added):
        write(tmp_path / "gmw" / INST / "g.md", draft(GMAIL))
        sel = found(GMAIL, w, cloud, want.values())
        left = {"download attachment"} if draft is google_first else set()
        assert sel.out is None and dict(sel.picked) == {o: n for o, n in want.items() if o not in left}


# docs/google-setup.md: all four servers.

def reads_rows():
    """{server: its tools} of the data file's Google rows."""
    rows = (contract.READS_ROW.fullmatch(i) for i in
            contract.list_(posix(PLUGIN / "sources" / "copilot-reads.md"), "servers"))
    return {m.group(1): set(m.group(2).split(",")) for m in rows if m and m.group(1) in FIXTURE}


def claude_servers():
    return {k: json.loads(j) for k, j in
            re.findall(r"^ *claude mcp add-json --scope user (\w+) '(.*)' --client-secret$", SETUP, re.M)}


def test_setup_copilot_config():
    """Copilot's entries: every server, its tool filter exactly the read
    tools the wiki uses, read-only scopes, the v1 address."""
    blocks = [json.loads(b)["mcpServers"] for b in re.findall(r"^ *```json\n( *\{.*?\n *\})\n *```", SETUP, re.S | re.M)]
    assert len(blocks) == 1  # one block in step 2, every server
    conf = {k: v for b in blocks for k, v in b.items()}
    assert sum(map(len, blocks)) == len(conf)
    assert {k: set(v["tools"]) for k, v in conf.items()} == reads_rows() and set(conf) == set(FIXTURE)
    for k, v in conf.items():
        assert v["oauthScopes"] and all(s.endswith(".readonly") for s in v["oauthScopes"]), k
        assert v["url"] == "https://%smcp.googleapis.com/mcp/v1" % k.split("_")[1]
        cl = claude_servers()[k]
        assert cl["url"] == v["url"] and cl["oauth"]["scopes"].split() == v["oauthScopes"]
    assert set(claude_servers()) == set(FIXTURE)


def test_setup_denies():
    """The deny lines: every tool of the servers that isn't read-only, and
    the Calendar connector's four writes."""
    rules = re.findall(r'^"(mcp__\w+)",?$', SETUP, re.M)
    want = ["mcp__%s__%s" % (k, t) for k, ts in FIXTURE.items() for t, ro in ts.items() if ro is not True]
    want += ["mcp__claude_ai_Google_Calendar__" + t for t, ro in FIXTURE["google_calendar"].items() if ro is not True]
    assert sorted(rules) == sorted(want)


def test_drive_state_in_repo():
    """Drive: the walk's state is in the repo (`snapshot: repo`, right after
    `cite_prefix`, as onenote's), and List new walks every file and
    compares by file ID instead of filtering by modified time (a file
    copied into a folder keeps its old date: issue #196)."""
    assert re.search(r"^cite_prefix: Google Drive\nsnapshot: repo\nprobe: ", DRIVE.text, re.M)
    assert DRIVE.text.count("\nsnapshot:") == 1
    new = section(DRIVE, "List new")
    assert "`{wiki} file-snapshot <key> clear`" in new and "`{wiki} file-snapshot <key> compare`" in new
    assert "`{wiki} file-snapshot <key> save`" in new and "`git add raw/state/<key>.tsv`" in new
    assert "--merge" not in new and "unfiltered" in new
    assert "**not seen by an earlier ingest**" in new
    # Review decisions: unattended without a state ingests by date and saves none;
    # step 3 needs a saved state; only new and (was ?) can be "already ingested";
    # walk rows are edited by file ID; a first ingest's subset leaves the rest for later.
    assert "the state is **not saved** (step 5): no `raw/state/<key>.tsv` is made unattended" in new
    assert "when the saved state exists" in new and "in place of step 3" in new
    assert "`changed` (the modified time differs from the saved one): always a candidate" in new
    assert "by the file ID from the listing (the first field), never by the path" in new
    assert "the files outside it are left for later (no rows saved)" in new
    assert "modifiedTime >=" not in DRIVE.text
    head = DRIVE.text.split("\n## Bind\n")[0]
    state = next(ln for ln in head.splitlines() if ln.startswith("**State.**"))
    assert "`2026-12-01T09:30:00Z`" in state and "whole seconds" in state
    assert "raw/state/<key>.tsv" in section(DRIVE, "Resolve citation")
    assert "report the citation as ambiguous" in section(DRIVE, "Resolve citation")
