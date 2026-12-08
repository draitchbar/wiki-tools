"""The ms-teams contract's reader selection, cursor groups and probe (T2,
docs/adr.md, 11, 12; plugins/wiki/sources/ms-teams/SOURCE.md): `probe:`
and `cursor_groups:` validate with no required operation; the existing
connector-only instance keeps working unchanged; a both-client instance
(the connector's literals plus Work IQ's `mcp:workiq/...` items and
denies) selects the right names in each client, and a group bound only
for Claude is out in Copilot alone. In-process (docs/adr.md, 6); made-up
ids and server keys."""

import shutil

import contract
import reader_checks
import readers
import sourcelib
from conftest import PLUGIN, TESTS, copytree, git, posix, write
from test_guard_copilot_names import INST, copilot, deciding

TEAMS = posix(PLUGIN / "sources" / "ms-teams" / "SOURCE.md")
CON = "mcp__claude_ai_Microsoft_365__"
CON_TOOLS = {"show scope": "get_granted_scopes", "list channels": "teams_list_channels",
             "list channel posts": "teams_list_channel_messages", "list replies": "teams_list_channel_messages",
             "read message": "read_resource", "list chats": "teams_list_chats",
             "list chat messages": "read_resource", "search chat messages": "chat_message_search",
             "list folder": "read_resource", "read file": "read_resource",
             "search files by name": "sharepoint_search"}
CON_DENY = ("teams_send_channel_message", "teams_reply_channel_message", "teams_send_chat_message",
            "teams_create_chat", "outlook_create_event", "outlook_email_search", "outlook_calendar_search",
            "outlook_find_available_time", "find_meeting_availability", "search_people", "get_me")
WIQ_DENY = ("create_entity", "update_entity", "delete_entity", "do_action", "upload_blob")
MESSAGES = ("list channels", "list channel posts", "list replies", "list chats", "list chat messages",
            "read message")
FOLDERS = ("list folder", "read file")
LOCAL = readers.Session("claude-local", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")
WIQ_NAMES = ["workiq-fetch", "workiq-fetch_blob"]
CON_NAMES = sorted({CON + t for t in CON_TOOLS.values()})
PARAMS = {"channels": "Team > General | 00000000-0000-4000-8000-00000000000a | 19:abc@thread.tacv2",
          "chats": "Planning | 19:made-up-chat@thread.v2",
          "folders": "Team files | file:///b!made-up-drive/"}
WIQ_NOTES = ("### mcp:workiq", "channel posts in activity order: no", "chat messages: modified times yes",
             "list folder: modified times yes")
CON_NOTES = ("### mcp__claude_ai_Microsoft_365", "channel posts in activity order: yes",
             "list folder: modified times no")


def lst(key, items):
    return "%s:\n%s" % (key, "".join("  - %s\n" % i for i in items))


def instance(key, params, reader, deny, notes=()):
    """An ms-teams instance with these parameters (names of PARAMS),
    reader and deny items, and `## Reader` body lines."""
    head = "".join(lst(p, [PARAMS[p]]) for p in params)
    state = ["last_checked", "cursor"] + (["folders_checked"] if "folders" in params else [])
    return ("---\nkey: %s\ntype: ms-teams\n%s%s%s%s---\n\n## Reader\nMade-up readers.\n%s"
            % (key, head, lst("state", state), lst("reader", reader), lst("reader_deny", deny),
               "".join(n + "\n" for n in notes)))


def literals(ops):
    return ["%s: %s%s" % (op, CON, CON_TOOLS[op]) for op in ops]


def workiq(ops, mark=" @copilot"):
    return ["%s: mcp:workiq/%s%s" % (op, "fetch_blob" if op == "read file" else "fetch", mark) for op in ops]


def denies(wiq=True):
    return [CON + t for t in CON_DENY] + (["mcp:workiq/%s @copilot" % t for t in WIQ_DENY] if wiq else [])


def both_client(params=("channels", "chats", "folders"), wiq_ops=MESSAGES + FOLDERS):
    """The connector's literals for every operation, Work IQ's items for
    wiq_ops, both readers' denies and notes."""
    return instance("teams", params, [*literals(CON_TOOLS), *workiq(wiq_ops)], denies(),
                    [*CON_NOTES, "", *WIQ_NOTES])


def wiki_of(tmp_path, files):
    w = tmp_path / "tw"
    git(tmp_path, "init", "-q", "tw")
    write(w / "CLAUDE.md", "# W\n")
    for k, text in files.items():
        write(w / INST / (k + ".md"), text)
    return posix(w)


def inst_file(w, key):
    return "%s/%s.md" % (contract.instance_dir(w), key)


def select(w, key, sess, present):
    contract._cache.clear()
    c = contract.contract(w, "ms-teams", posix(PLUGIN))
    return readers.select(w, posix(PLUGIN), inst_file(w, key), c, sess, set(present))


def errors(w, key):
    contract._cache.clear()
    return reader_checks.instance_errors(w, key, posix(PLUGIN))


def ops(sel):
    return [o for o, _ in sel.picked]


def section(name):
    text = (PLUGIN / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    return text.split("\n## %s\n" % name, 1)[1].split("\n## ", 1)[0]


def test_contract_validates(capsys):
    """probe and cursor_groups are valid with no required operation (the
    probe rule relaxed in task A), and the full contract validation passes."""
    assert reader_checks.contract_errors(TEAMS) == []
    assert reader_checks.validate_contract(TEAMS)
    assert capsys.readouterr().err == ""
    assert readers.probe_ops(TEAMS) == ["list channels", "list chats", "list folder"]
    assert readers.cursor_groups(TEAMS) == [("messages", list(MESSAGES), "cursor"),
                                            ("folders", list(FOLDERS), "folders_checked")]
    assert "folders_checked" in sourcelib.names(contract.list_(TEAMS, "state"))
    levels = dict(filter(None, map(contract.operation, contract.list_(TEAMS, "operations"))))
    assert "required" not in levels.values() and levels["search chat messages"] == "recommended"


def test_connector_only_legacy_instance(tmp_path):
    """The guard-wiki's connector-only instance (flat `## Reader` notes, no
    folders_checked) stays valid and selects as before in Claude: no group
    out, probe list channels with its literal (no migration)."""
    text = (TESTS / "guard-wiki" / INST / "teams.md").read_text(encoding="utf-8")
    assert "folders_checked" not in text and "### " not in text
    w = wiki_of(tmp_path, {"teams": text})
    assert errors(w, "teams") == []
    sel = select(w, "teams", LOCAL, CON_NAMES)
    assert sel.out is None and sel.groups_out == []
    assert sel.probe == ("list channels", CON + "teams_list_channels")
    assert ("read file", CON + "read_resource") in sel.picked
    # Its notes are flat: no subsection for the connector, so its missing
    # lines take the connector's values from Bind (amendment 1).
    assert readers.reader_notes(inst_file(w, "teams"), "mcp__claude_ai_Microsoft_365") == []


def test_legacy_notes_keep_early_stop():
    """A missing notes line takes the known reader's value from Bind: the
    connector's is activity order yes, which keeps List new's early stop."""
    head = (PLUGIN / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8").split("\n## Bind\n")[0]
    assert "directly under `## Reader` in an instance bound before subsections" in head
    assert "A missing line takes that reader's value under **Bind**" in head
    bind = section("Bind")
    con = next(ln for ln in bind.splitlines() if ln.startswith("Its notes (`### mcp__claude_ai_Microsoft_365`"))
    assert "flat notes take these values" in con
    for line in ("channel posts in activity order: yes", "chat messages: modified times no",
                 "chat messages: paged to the end no", "list folder: modified times no"):
        assert line in con, line
    new = section("List new")
    yes = new.split("  - **yes** (the connector):", 1)[1].split("\n  - **no**", 1)[0]
    assert "**Stop at the first conversation that has nothing after `C`**" in yes


def test_both_client_instance(tmp_path):
    """Literals plus Work IQ alternatives: valid; Copilot picks the dashed
    Work IQ names (no show scope or search item), Claude the literals."""
    w = wiki_of(tmp_path, {"teams": both_client()})
    assert errors(w, "teams") == []
    sel = select(w, "teams", COPILOT, WIQ_NAMES)
    assert sel.out is None and sel.groups_out == []
    assert sel.probe == ("list channels", "workiq-fetch")
    assert dict(sel.picked) == {**dict.fromkeys(MESSAGES, "workiq-fetch"), "list folder": "workiq-fetch",
                                "read file": "workiq-fetch_blob"}
    sel = select(w, "teams", LOCAL, CON_NAMES)
    assert sel.out is None and sel.groups_out == []
    assert dict(sel.picked) == {o: CON + t for o, t in CON_TOOLS.items()}
    assert sel.probe == ("list channels", CON + "teams_list_channels")


def test_claude_only_search_keeps_messages_in_copilot(tmp_path):
    """search chat messages is in no cursor group: bound only for Claude, it
    doesn't put the messages group out in Copilot."""
    w = wiki_of(tmp_path, {"teams": both_client()})
    assert "search chat messages: %schat_message_search" % CON in both_client()
    sel = select(w, "teams", COPILOT, WIQ_NAMES)
    assert "search chat messages" not in ops(sel) and sel.groups_out == []
    assert set(MESSAGES) <= set(ops(sel))


def test_only_messages_for_copilot(tmp_path):
    """Work IQ bound only for the message operations: in Copilot the folders
    group is out alone; the probe is list channels."""
    w = wiki_of(tmp_path, {"teams": both_client(wiq_ops=MESSAGES)})
    assert errors(w, "teams") == []
    sel = select(w, "teams", COPILOT, WIQ_NAMES)
    assert sel.out is None and [g.name for g in sel.groups_out] == ["folders"]
    assert "out: folders (list folder)" in readers.select_lines(sel)
    assert sel.probe == ("list channels", "workiq-fetch") and not set(FOLDERS) & set(ops(sel))
    assert select(w, "teams", LOCAL, CON_NAMES).groups_out == []


def test_only_folders_for_copilot(tmp_path):
    """Work IQ bound only for the folder operations: messages out, probe list folder."""
    w = wiki_of(tmp_path, {"teams": both_client(wiq_ops=FOLDERS)})
    sel = select(w, "teams", COPILOT, WIQ_NAMES)
    assert sel.out is None and [g.name for g in sel.groups_out] == ["messages"]
    assert "out: messages (list channels)" in readers.select_lines(sel)
    assert sel.probe == ("list folder", "workiq-fetch")


def test_chats_only_instance(tmp_path):
    """A chats-only instance probes list chats; one that also binds list
    channels gets list channels from select, and the contract's Probe
    paragraph moves on to the next probe operation whose parameter the
    instance uses instead of stopping (amendment 2)."""
    chat_ops = ("list chats", "list chat messages", "read message")
    w = wiki_of(tmp_path, {"chat": instance("chat", ["chats"], workiq(chat_ops), denies(False)),
                           "wide": instance("wide", ["chats"], workiq(MESSAGES), denies(False))})
    assert errors(w, "chat") == [] and errors(w, "wide") == []
    assert select(w, "chat", COPILOT, WIQ_NAMES).probe == ("list chats", "workiq-fetch")
    assert select(w, "wide", COPILOT, WIQ_NAMES).probe == ("list channels", "workiq-fetch")
    head = (PLUGIN / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8").split("\n## Bind\n")[0]
    probe = next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))
    assert "isn't in the instance, don't stop" in probe
    assert "next of them that has a `select` line and whose parameter the instance uses" in probe
    assert "if none, no probe call" in probe and "/me/chats?$top=1&$select=id" in probe


def test_guard_workiq_items(tmp_path):
    """In Copilot the guard refuses a denied Work IQ write (the deny call,
    no arguments), allows a bound `fetch`, and refuses an unbound tool."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    shutil.rmtree(w / INST)
    write(w / INST / "teams.md", both_client())
    assert deciding(copilot("workiq-create_entity", {}), w) == "source_denies"
    fetch = {"entityUrls": ["/teams/00000000-0000-4000-8000-00000000000a/channels?$select=id,displayName"]}
    assert deciding(copilot("workiq-fetch", fetch), w) == ""
    assert deciding(copilot("workiq-search_paths", {"query": "x"}), w) != ""


def test_show_lines_per_client(tmp_path):
    """sources show prints the notes of this session's reader only."""
    w = wiki_of(tmp_path, {"teams": both_client()})
    c = contract.contract(w, "ms-teams", posix(PLUGIN))
    f = inst_file(w, "teams")
    cp = readers.show_lines(w, posix(PLUGIN), f, c, COPILOT)
    assert "Reader notes (### mcp:workiq):" in cp and "channel posts in activity order: no" in cp
    assert "Reader notes (### mcp__claude_ai_Microsoft_365):" not in cp
    assert "channel posts in activity order: yes" not in cp
    loc = readers.show_lines(w, posix(PLUGIN), f, c, LOCAL)
    assert "Reader notes (### mcp__claude_ai_Microsoft_365):" in loc and "channel posts in activity order: yes" in loc
    assert "Reader notes (### mcp:workiq):" not in loc


def test_contract_text():
    """The Work IQ route and the generalised sections (spec decisions 1-7)."""
    text = (PLUGIN / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    bind, new, fetch, mark = section("Bind"), section("List new"), section("Fetch"), section("Mark ingested")
    for need in ("mcp:workiq/<tool> @copilot", "`fetch` and `fetch_blob`", '{"entityUrls": [', "@odata.nextLink",
                 "/me/chats", "/teams/<teamId>/channels", "/drives/<driveId>/root:/", "4 MB", "`statusCode`",
                 "**Copilot deny call:** `create_entity`", "workiq(fetch)", "copilot-tool-output",
                 "`folders_checked`"):
        assert need in bind, need
    deny = bind.split("Deny, as `mcp:workiq/<tool> @copilot`:", 1)[1].split("**Copilot deny call:**")[0]
    for tool in WIQ_DENY:
        assert "`%s`" % tool in deny, tool
    for tool in ("search_paths", "get_schema", "retrieve", "ask", "list_agents", "call_function"):
        assert "`%s`" % tool in bind, tool
    assert "channel posts in activity order" in new and "`<folders_checked_<key>>T00:00:00Z`" in new
    assert "<last_checked_<key>>T00:00:00Z" not in text and "never fall back to `last_checked`" in new
    assert "decode-download" in fetch and "reading-files.md" in fetch
    assert "nothing to download or cache" in fetch.split("A downloading reader", 1)[0]
    assert "`folders_checked_<key>`" in mark and "never later than `S`" in mark
    assert "Only the folders' \"modified times yes\" mode reads `last_checked_<key>`" not in mark
    assert "\n**Probe.** " in text and "can't verify" not in text
    check = section("Check")
    assert "every operation it needs (the table above) must be bound" in check
    assert "is skipped this run, not a rebind" in check
