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
CLOUD = readers.Session("claude-cloud", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")
CLOUD_CON = "mcp__Microsoft_365__"
CHANNEL_OPS = ("list channels", "list channel posts", "list replies", "read message")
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
    no arguments), allows a bound `fetch` and an unbound read tool
    (guard.copilot_read), and refuses an unbound action tool."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    shutil.rmtree(w / INST)
    write(w / INST / "teams.md", both_client())
    assert deciding(copilot("workiq-create_entity", {}), w) == "source_denies"
    fetch = {"entityUrls": ["/teams/00000000-0000-4000-8000-00000000000a/channels?$select=id,displayName"]}
    assert deciding(copilot("workiq-fetch", fetch), w) == ""
    assert deciding(copilot("workiq-search_paths", {"query": "x"}), w) == ""
    assert deciding(copilot("workiq-call_function", {}), w) != ""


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
                 "/me/chats", "/teams/<teamId>/channels", "filesFolder?$select=id,name,parentReference", "4 MB",
                 "`statusCode`", "**Copilot deny call:** `create_entity`", "workiq(fetch)", "copilot-tool-output",
                 "`folders_checked`", "{wiki} expand-saved <key>"):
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
    assert "skipped this run, not a rebind" in check


def test_uneven_group_puts_it_out(tmp_path):
    """M1: select puts a group out in a session that lacks any operation
    bound in it by either client. (A) the connector binds no chat
    operations but Work IQ binds them: messages out in Claude; (B) the
    reverse: messages out in Copilot. Bound evenly, neither is out; Bind
    says so and Check stops for it."""
    sub = (*CHANNEL_OPS, *FOLDERS)
    params = ("channels", "folders")
    w = wiki_of(tmp_path, {
        "a": instance("a", params, [*literals(sub), *workiq(MESSAGES + FOLDERS)], denies()),
        "b": instance("b", params, [*literals(CON_TOOLS), *workiq(sub)], denies()),
        "even": instance("even", params, [*literals(sub), *workiq(sub)], denies())})
    a = select(w, "a", LOCAL, CON_NAMES)
    assert [(g.name, g.op) for g in a.groups_out] == [("messages", "list chats")]
    assert select(w, "a", COPILOT, WIQ_NAMES).groups_out == []
    b = select(w, "b", COPILOT, WIQ_NAMES)
    assert [(g.name, g.op) for g in b.groups_out] == [("messages", "list chats")]
    assert select(w, "b", LOCAL, CON_NAMES).groups_out == []
    for sess, names in ((LOCAL, CON_NAMES), (COPILOT, WIQ_NAMES)):
        sel = select(w, "even", sess, names)
        assert sel.out is None and sel.groups_out == [] and sel.probe[0] == "list channels"
    bind, check = section("Bind"), section("Check")
    assert "**Within a cursor group, bind for this client every operation the other client binds" in bind
    assert "(an unused parameter's too), no more and no fewer, **or none of the group**" in bind
    assert "a used parameter's cursor group is `out:` and this client binds some operation of that group" in check
    assert "Only when this client binds no operation of the group is it skipped this run, not a rebind" in check


def merged():
    """The guard-wiki connector instance after a Copilot bind: Work IQ for
    the same grouped operations, its denies and `### mcp:workiq` notes."""
    text = (TESTS / "guard-wiki" / INST / "teams.md").read_text(encoding="utf-8")
    items = "".join("  - %s\n" % i for i in workiq((*CHANNEL_OPS, *FOLDERS)))
    text = text.replace("reader_deny:\n", items + "reader_deny:\n", 1)
    text = text.replace("---\n\n## Reader", "".join("  - mcp:workiq/%s @copilot\n" % t for t in WIQ_DENY)
                        + "---\n\n## Reader", 1)
    text = text.replace("  - cursor\n", "  - cursor\n  - folders_checked\n", 1)
    return text + "\n" + "\n".join(WIQ_NOTES) + "\nfolder Team files: /drives/b!made-up-drive/items/made-up-folder-id\n"


def test_merged_guard_wiki_shape(tmp_path):
    """The realistic merged shape selects in all three surfaces with no
    group out: Work IQ in Copilot, the literals locally, the cloud names
    in a cloud session."""
    text = merged()
    assert "mcp:workiq/fetch_blob @copilot" in text and "mcp:workiq/create_entity @copilot" in text
    w = wiki_of(tmp_path, {"teams": text})
    assert errors(w, "teams") == []
    cp = select(w, "teams", COPILOT, WIQ_NAMES)
    assert cp.out is None and cp.groups_out == [] and cp.probe == ("list channels", "workiq-fetch")
    assert ("read file", "workiq-fetch_blob") in cp.picked
    loc = select(w, "teams", LOCAL, CON_NAMES)
    assert loc.out is None and loc.groups_out == [] and loc.probe == ("list channels", CON + "teams_list_channels")
    cloud = select(w, "teams", CLOUD, [n.replace(CON, CLOUD_CON) for n in CON_NAMES])
    assert cloud.out is None and cloud.groups_out == []
    assert cloud.probe == ("list channels", CLOUD_CON + "teams_list_channels")
    assert "workiq-fetch" not in dict(cloud.picked).values()
    f = inst_file(w, "teams")
    assert readers.reader_notes(f, "mcp:workiq")[-1] == "folder Team files: /drives/b!made-up-drive/items/made-up-folder-id"


def test_review_text():
    """The amendments and review fixes that live in the text only."""
    bind, check, new = section("Bind"), section("Check"), section("List new")
    fetch, mark, resolve, cav = section("Fetch"), section("Mark ingested"), section("Resolve citation"), \
        section("Caveats")
    # Amendment 4: attachments on a download reader, and with folders out.
    assert 'with Work IQ it is "not provided"' in fetch and "With the folders group `out:`, read no attachment" in fetch
    # Amendment 5 and S16: folder mapping, item id first, recorded, Check step 5.
    assert "recorded in the notes as `folder <label>: /drives/<driveId>/items/<id>`" in bind
    assert bind.index("(a folder given as an item id, allowed anywhere") < bind.index("`filesFolder` on that listed channel")
    assert "Walk the segments of `<x>` below the channel folder one at a time" in bind
    assert "one not there is resolved as **Bind** says, for this run, and the report asks the user to rebind" in check
    # Amendment 6, S4, S10, S11: folders_checked.
    assert "the UTC date the folder walk started" in mark and "The snapshot mode leaves it alone" in mark
    assert 'only with "list folder: modified times yes"' in mark
    assert "names the folder labels whose walk reached its end (not skipped or filtered out) and, per ingested file, its citation path and `lastModifiedDateTime`" \
        in mark
    assert "for a listed folder that no earlier history row names as walked to its end, every file is a candidate" in new
    assert "skip a candidate whose path and modified time the `raw/sync-log.md` history already names" in new
    # Amendment 7: the cap and the filter.
    assert "never later than `S`" in mark and "no filter left a listed channel or chat out" in mark
    # Amendment 8, S12, S19, S21: saved results, batches, $select.
    assert "about 10 posts a call" in bind and "retried once without `$select`" in bind
    assert "a `fetch_blob` result goes to `decode-download` unread" in bind
    assert "only once the end of the JSON was read" in bind
    assert "only one whose path has the same prefix as the listing it continues" in bind
    # Amendment 9: privacy-skipped posts out of the reply batches.
    assert "leaving posts skipped under the privacy rule out of the reply batches" in new
    # Amendment 12 and S17: fetch only on these paths, never the unbound tools.
    assert "only the paths in this section (no mail, users, calendars, `$search` or `$expand`)" in bind
    assert "never call `search_paths`" in bind
    # Amendment 15: the snapshot lookup is the connector's.
    assert "- File, Work IQ: walk from the listed folder's recorded id" in resolve
    assert "- File, the connector: first look the cited path" in resolve
    # S5: only the list-channels probe stands for a Check call.
    assert "a list-channels probe stands as this call" in check
    assert "a chats probe doesn't stand" in check and "A folder probe doesn't stand" in check
    # S7, S8, S9, S13, S14, S15, S18, S20.
    assert "for Work IQ one over about 20 KB" in bind.split("\n1. ")[0]
    assert "lines the tests find go into a second draft, installed after the tests" in bind
    assert "take the counts from **List new**'s walk" in check
    assert "under about 4,000 characters" in fetch and "must equal the listed `size`" in fetch
    assert "must equal the `size` step 9 listed" in bind
    assert "one incomplete channel or chat holds the cursor for all" in new
    assert "skip conversations and chat-days the `raw/sync-log.md` history already names" in new
    assert "if its schema has no required argument, `delete_entity`" in bind
    assert "return 404" in cav and "hence `expand-saved`" in cav and "the done run covers them" not in cav
    assert "lastEditedDateTime" in bind and "`lastEditedDateTime` on Work IQ" in new


def test_t3_workiq_text():
    """T3: Work IQ reaches folders by `filesFolder` and children walks, never
    by path; chat messages without `$select`; page caps; saved listings via
    `expand-saved`; a folder it can't reach puts the folders group out in
    Copilot. The connector route unchanged."""
    bind, check, new, resolve = section("Bind"), section("Check"), section("List new"), section("Resolve citation")
    wiq = bind.split("**Known reader in GitHub Copilot CLI: Work IQ**", 1)[1].split("**Settings lines", 1)[0]
    wiq_file = next(ln for ln in resolve.splitlines() if ln.startswith("- File, Work IQ:"))
    for form in ("/root:/", "root/children", "<folder>:/"):
        assert form not in wiq and form not in wiq_file, form
    rows = {ln.split("|")[1].strip(): ln for ln in wiq.splitlines() if ln.startswith("| ")}
    assert "/chats/<chatId>/messages?$top=20` (no `$select`: 500 with it" in rows["list chat messages"]
    assert "$select=<M>" not in rows["list chat messages"] and "?$top=20` (no `$select`" in rows["list channel posts"]
    assert "$top=50&$select=<M>" in rows["list replies"] and "file&$top=100`" in rows["list folder"]
    assert "/filesFolder?$select=id,name,parentReference" in rows["list folder"]
    assert "at most 20 channel posts or chat messages a page whatever `$top` asks" in wiq
    assert "at most 100 folder entries; no cap seen on replies" in wiq
    assert "A folder page of exactly 100 entries without `@odata.nextLink` isn't shown to be the end" in wiq
    assert "chat messages refuse it with 500, so they are listed without it" in wiq
    assert "no `root:` path addressing, and never list the drive root to find a folder (out of scope)" in wiq
    assert "`filesFolder` on that listed channel" in wiq and "Step 9 resolves every listed folder" in wiq
    assert "a segment missing from a page of exactly 100 entries without `@odata.nextLink` is unknown" in wiq
    assert "the drive root is out of scope" in section("Caveats")
    # Review amendment A5: every listed folder; unlist it or the group's "none", not a Stop.
    assert "ask the user whether to unlist it from the instance or to bind no Work IQ item" in wiq
    assert "the folders group is out in Copilot (Claude unaffected; the group's \"none\", not a **Stop**)" in wiq
    assert "With nothing at all bound for Copilot, the instance isn't usable in Copilot" in wiq
    assert "One exception: a listed folder Work IQ can't reach is not a stop" in bind
    assert "and the two fixes (unlist it, or bind no Work IQ item for the folders group)" in check
    assert "(none recorded: first resolve the folder as **Bind** says)" in wiq_file
    assert "that the walk is incomplete" in wiq_file
    # Probe, scope and safe item for Work IQ.
    head = (PLUGIN / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8").split("\n## Bind\n")[0]
    probe = next(ln for ln in head.splitlines() if ln.startswith("**Probe.**"))
    assert "its recorded `/drives/<driveId>/items/<id>` with the **list folder** query and `$top=1`" in probe
    assert "never `/root/children`" in probe and "or recorded as `/root`, is first resolved as **Bind** says" in probe
    assert "one Work IQ can't reach is no failed probe: the folders group is out for this run" in probe
    assert "the probe moves to the next probe operation the instance binds, or, with none, stops" in probe
    assert "plus the reads **Check** and **Bind** name to find them (a listed team's channel list, the user's chat " \
        "list, a listed channel's files folder and the folders between it and a listed folder)" in head
    assert "(for `folders`; for Work IQ a listed channel's files folder or below it, or a folder given as an item id)" \
        in bind.split("\n1. ")[0]
    # A4, A8: case-insensitive names, walked with the list folder query.
    assert "(ignoring case)" in wiq and "**list folder** on the current id to its last page" in wiq
    # A6, A7: lines shown cut, expanded copies kept a day.
    assert "(`expand-saved: wrote <path> (<n> lines, longest <m> characters)`; copies older than a day are deleted by the next run for the key)" in wiq
    assert "never guess the rest; read the message alone with **read message**" in wiq
    assert "keep the cursor below its time this run" in wiq
    assert "below any item left unread because its line was cut" in section("Mark ingested")
    assert "Never parse a saved result with a shell command or a script" in wiq
    assert "a recorded `/drives/<driveId>/root` is not used" in check
    assert "puts the folders group out for this run" in check and "leave `folders_checked` as it is" in check
    assert "Work IQ: up to 100 entries a page, `@odata.nextLink` for more" in new
    assert "read_resource` on the folder's `file:///` URI (200 entries per page" in bind


def test_t4_workiq_text():
    """T4, from step T's re-run after T3: a batch that fails whole is fetched
    again one path at a time; replies retry once without `$select` on any
    status but 200; an expired Work IQ sign-in stops the run with the fix;
    the Caveats record `filesFolder` as seen and the fetching ingest as
    confirmed for a saved download, the inline case still unseen."""
    wiq = section("Bind").split("**Known reader in GitHub Copilot CLI: Work IQ**", 1)[1].split("**Settings lines", 1)[0]
    cav = section("Caveats")
    # D1: a whole-batch error, never parsed; expand-saved stays source-neutral.
    assert "a `fetch` whose result is an error for the whole batch (one failed path; a result that isn't JSON, " \
        "e.g. one starting `MCP server 'workiq':`, which `expand-saved` refuses) is fetched again one path at a time, " \
        "and the failing path is then handled on its own" in wiq
    assert "never parse the error text" in wiq
    # D2: replies, any status other than 200 with $select.
    assert "on a replies path, any status other than 200 with `$select=<M>` is retried once without `$select`" in wiq
    assert "if refused, drop `$select`" not in wiq and "accepted on replies" not in wiq
    # D3: an expired sign-in stops, with nothing changed, and names the fix.
    sign = wiq.split("**Sign-in expired:**", 1)[1].split("\n", 1)[0]
    for need in ("`AuthenticationRequired`", "`Reauthenticate`", "a failed Check", "with nothing changed",
                 "`/mcp auth workiq`", "Copilot's MCP settings", "run the ingest again"):
        assert need in sign, need
    # D5: the Caveats.
    assert "a fetching ingest to be confirmed" not in cav and "`filesFolder` itself not yet seen" not in cav
    assert "a fetching ingest confirmed for a saved download" in cav
    assert "`filesFolder` seen (2026-12-09)" in cav and "a result that came back inline is still unseen" in cav
    assert "on replies, `$select` is refused for some posts" in cav
    assert "are accepted as on par with the connector (the owner, 2026-12-09)" in cav
