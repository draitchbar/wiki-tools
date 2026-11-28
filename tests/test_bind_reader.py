"""/wiki:bind-reader and the tool-neutral contracts it binds
(docs/plans/reader-binding.md, phase 2): every access: tools contract
has a ## Bind section and sends Check to the skill, and the skill is
model-invocable with only sources.sh pre-allowed."""

import re

import pytest

import contract
import sourcelib
from conftest import GMAIL_DENY, PLUGIN, TESTS, copytree, git, posix, write

SOURCES = PLUGIN / "sources"
SKILL = PLUGIN / "skills" / "bind-reader" / "SKILL.md"
ADD_SOURCE = PLUGIN / "skills" / "add-source" / "SKILL.md"
REPO = TESTS.parent
NOTES = REPO / "plugins" / "teams-reader" / "skills" / "ms-teams" / "SKILL.md"


def _tool_neutral():
    return sorted(p.parent.name for p in SOURCES.glob("*/SOURCE.md")
                  if re.search(r"^access: tools$", p.read_text(encoding="utf-8"), re.M))


def _section(text, name):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(name), text, re.M | re.S)
    return m.group(1) if m else ""


@pytest.mark.checks("bind-reader/tool-neutral-types")
def test_tool_neutral_types():
    assert _tool_neutral() == ["gmail", "google-drive", "jira", "ms-teams", "onenote", "proton-files"]


@pytest.mark.parametrize("t", _tool_neutral(), ids=lambda t: "bind-reader/bind-section-" + t)
def test_bind_section(t):
    text = (SOURCES / t / "SOURCE.md").read_text(encoding="utf-8")
    bind = _section(text, "Bind")
    assert "/wiki:bind-reader" in bind
    assert re.search(r"^1\. ", bind, re.M), "the Bind tests are a numbered list"
    assert "safe" in bind


@pytest.mark.parametrize("t", _tool_neutral(), ids=lambda t: "bind-reader/check-starts-binding-" + t)
def test_check_starts_binding(t):
    check = _section((SOURCES / t / "SOURCE.md").read_text(encoding="utf-8"), "Check")
    first = check.strip().split("\n")[0]
    assert "no `reader` list" in first and "/wiki:bind-reader <key>" in first


@pytest.mark.parametrize("t", _tool_neutral(), ids=lambda t: "bind-reader/operations-in-body-" + t)
def test_operations_named_in_body(t):
    """Each operation the frontmatter lists (what a binding names) is
    one the body describes, in bold."""
    text = (SOURCES / t / "SOURCE.md").read_text(encoding="utf-8")
    body = text.split("\n---\n", 1)[1]
    ops = [contract.operation(o)[0] for o in contract.list_(posix(SOURCES / t / "SOURCE.md"), "operations")]
    assert ops and all("**%s**" % o in body for o in ops), ops


def _frontmatter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, "frontmatter"
    return m.group(1)


@pytest.mark.checks("bind-reader/frontmatter")
def test_skill_frontmatter():
    fm = _frontmatter(SKILL)
    assert re.search(r"^name: bind-reader$", fm, re.M)
    assert "disable-model-invocation" not in fm, "Check starts it (phase 1: no prompt)"
    tools = re.findall(r"^  - (.*)$", fm.split("allowed-tools:", 1)[1], re.M)
    assert tools == ["Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/sources.sh *)"]


@pytest.mark.checks("bind-reader/skill-rules")
def test_skill_rules():
    text = SKILL.read_text(encoding="utf-8")
    deny = text.index("## 4. Deny the write tools first")
    test = text.index("## 5. Test each operation")
    assert deny < test, "write tools are denied before any test call"
    assert "check-settings" in text[deny:test]
    assert "plain Yes" in text
    assert "**stops**" in text


@pytest.mark.checks("bind-reader/ms-teams-contract")
def test_ms_teams_contract():
    """ms-teams (docs/adr.md 10): Check stops for a parameter's unbound
    operation; Bind hands over the snapshot script's allow. The
    connector's denies are in the reader plugin's notes
    (test_teams_notes_denies)."""
    text = (SOURCES / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    check, bind = _section(text, "Check"), _section(text, "Bind")
    assert "every operation it needs (the table above) must be bound" in check
    assert "`Bash(bash */scripts/file-snapshot.sh *)`" in bind
    assert "reader_allow" in bind
    assert "can't verify" not in text
    assert "sources/ms-teams/snapshot" not in text
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/file-snapshot.sh <key> compare" in _section(text, "List new")
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/file-snapshot.sh <key> save" in _section(text, "Mark ingested")


@pytest.mark.checks("bind-reader/gmail-contract")
def test_gmail_contract():
    """gmail (docs/adr.md 10), the fixes it locks: read-only, no Gmail write
    at all; Bind names the connector's denies (writes, label writes, draft
    reads) on both surfaces; List new searches with no old-label exclusion
    (issue #87: it hid new replies in threads labelled before the move) and
    drops threads by the thread IDs in the sync-log history, which Mark
    ingested writes in the same form."""
    text = (SOURCES / "gmail" / "SOURCE.md").read_text(encoding="utf-8")
    bind = _section(text, "Bind")
    new, mark = _section(text, "List new"), _section(text, "Mark ingested")
    for tool in GMAIL_DENY:
        assert "`%s`" % tool in bind, tool
    assert "`mcp__claude_ai_Gmail__`" in bind and "`mcp__Gmail__`" in bind
    form = "`; thread IDs: <id>, <id>`"
    assert form in text.split("## Bind", 1)[0]
    assert "Nothing is written at Gmail" in mark and form in mark and "`raw/sync-log.md`" in mark
    assert "after:2026/08/29" in new and "-label:wiki-ingested" not in new
    for name in ("Check", "List new", "Fetch", "Mark ingested", "Cite", "Resolve citation"):
        assert "mcp__" not in _section(text, name), name
    assert "label_thread" not in text.split("## Bind", 1)[0] and "create_label" not in mark


@pytest.mark.checks("bind-reader/bind-extras")
def test_skill_carries_bind_extras():
    """A contract's `## Bind` may add denies, `## Reader` lines and settings
    lines (ms-teams: Outlook and people tools, the folder mode, the
    snapshot allow); the skill carries them, in words that name no source."""
    text = SKILL.read_text(encoding="utf-8")
    deny = text[text.index("## 4. Deny the write tools first"):text.index("## 5. Test each operation")]
    hand = text[text.index("## 6. Hand over"):]
    assert "any other tools the contract's `## Bind` section says to deny" in deny
    assert "plus any the `## Bind` section says to deny" in hand
    assert "plus any lines the `## Bind` section says to record" in hand
    assert "plus any settings lines the `## Bind` section names" in hand
    body = text.split("\n---\n", 1)[1]
    assert not re.search(r"teams|outlook|Microsoft", body, re.I)


def _check(t):
    return _section((SOURCES / t / "SOURCE.md").read_text(encoding="utf-8"), "Check")


TOOL_NAMED = ["gmail", "jira", "ms-teams", "google-drive"]
# What a contract or the skill quotes from `sources.sh show`, with the contracts that quote it.
QUOTED = {
    "this session: cloud": TOOL_NAMED,
    "Reader tools and their cloud names": TOOL_NAMED,
    "cloud: denied": TOOL_NAMED,
    "cloud: unknown": TOOL_NAMED,
    "cloud rules missing from .claude/settings.json": TOOL_NAMED,
}


def _show_cloud(tmp_path):
    """`sources.sh show` of a gmail, a jira and a google-drive instance in a cloud session."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    git(w, "init", "-q")
    g = "mcp__claude_ai_Google_Drive__"
    write(w / ".claude/sources/instances/drive.md",
          "---\nkey: drive\ntype: google-drive\nfolders:\n  - Receipts (1AbCdEf)\nstate:\n  - last_checked\nreader:\n"
          + "".join("  - %s\n" % r for r in ("get item: %sget_file_metadata" % g, "list folder: %ssearch_files" % g,
                                             "search by name: %ssearch_files" % g,
                                             "read file: %sread_file_content" % g,
                                             "download file: %sdownload_file_content" % g))
          + "reader_deny:\n  - %strash_file\n---\n" % g)
    return w


def test_contracts_quote_show_output(tmp_path, cli):
    """Each string the contracts and the skill quote from `sources.sh show`
    in a cloud session is in its real output, and in the contracts."""
    w = _show_cloud(tmp_path)
    out, heads = "", []
    # proton is unbound: the session line comes for it too.
    for k in ("gmail", "tracker", "drive", "proton"):
        r = cli("sources", "show", k, cwd=w, env={"CLAUDE_CODE_REMOTE": "true"}, launcher="e2e")
        assert r.rc == 0, r
        out += r.out.decode("utf-8", "surrogateescape")
        heads.append(r.out.decode("utf-8", "surrogateescape").split("=====")[0])
    assert len(heads) == 4 and all("this session: cloud" in h for h in heads), heads
    assert "bind it in a local session" in heads[3], heads
    skill = SKILL.read_text(encoding="utf-8")
    assert "this session: cloud" in skill
    for quoted, types in QUOTED.items():
        assert quoted in out, quoted
        for t in types:
            assert quoted in (SOURCES / t / "SOURCE.md").read_text(encoding="utf-8"), (t, quoted)


@pytest.mark.parametrize("t", TOOL_NAMED, ids=lambda t: "bind-reader/name-rule-outside-check-" + t)
def test_name_rule_outside_check(t):
    """The cloud-name rule is in the contract's intro, which every ingest
    follows (Check runs only on a first ingest), and Check refers to it."""
    text = (SOURCES / t / "SOURCE.md").read_text(encoding="utf-8")
    outside = text.replace(_section(text, "Check"), "")
    assert "call each bound tool under its bound name" in outside
    assert "this session: cloud" in outside and "cloud: unknown" in outside
    assert "this session: cloud" in _section(text, "Check")


def test_jira_denied_in_fetch():
    text = (SOURCES / "jira" / "SOURCE.md").read_text(encoding="utf-8")
    assert "cloud: denied" in _section(text, "Fetch") and "cloud: denied" in _section(text, "Check")


# Google Drive's cloud name hasn't been seen, so it is not in connectors.md.
UNPAIRED = {"claude_ai_Google_Drive"}
_SERVER = re.compile(r"mcp__([A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*)__")


def _bind_notes():
    """Where a binding's notes live: each tool-neutral contract's ## Bind
    and each reader plugin's notes skill."""
    notes = {t: _section((SOURCES / t / "SOURCE.md").read_text(encoding="utf-8"), "Bind")
             for t in _tool_neutral()}
    for p in sorted(REPO.glob("plugins/*-reader/skills/*/SKILL.md")):
        notes[p.relative_to(REPO).as_posix()] = p.read_text(encoding="utf-8")
    return notes


def test_connector_pairs_in_bind_notes():
    """Each pair's local and cloud server appear, backticked, in some
    tool-neutral contract's ## Bind or a reader plugin's notes."""
    notes = " ".join(_bind_notes().values())
    for local, cloud in sourcelib.connector_pairs(posix(PLUGIN)).items():
        assert "`mcp__%s__`" % local in notes, local
        assert "`mcp__%s__`" % cloud in notes, cloud


def test_bind_servers_paired():
    pairs = sourcelib.connector_pairs(posix(PLUGIN))
    known = set(pairs) | set(pairs.values())
    assert not UNPAIRED & known, "a connector in connectors.md is no longer unpaired"
    for t, bind in _bind_notes().items():
        for srv in _SERVER.findall(bind.replace("mcp__<server>__", "")):
            assert srv in known | UNPAIRED, (t, srv)


# The ms-teams reader notes (docs/plans/teams-reader-plugin.md):
# the Known reader block moved from the contract's ## Bind into the
# teams-reader plugin's notes skill, which /wiki:bind-reader finds by name.
TEAMS_DENY = ("teams_send_channel_message", "teams_reply_channel_message", "teams_send_chat_message",
              "teams_create_chat", "outlook_create_event", "outlook_email_search", "outlook_calendar_search",
              "outlook_find_available_time", "find_meeting_availability", "search_people", "get_me")
TEAMS_MAPPED = ("get_granted_scopes", "teams_list_channels", "teams_list_channel_messages", "read_resource",
                "teams_list_chats", "chat_message_search", "sharepoint_search")
M365 = "mcp__claude_ai_Microsoft_365__"
GUARD_TEAMS = posix(TESTS / "guard-wiki" / ".claude" / "sources" / "instances" / "teams.md")


def _notes():
    return NOTES.read_text(encoding="utf-8").split("\n---\n", 1)[1]


@pytest.mark.checks("bind-reader/teams-notes-denies")
def test_teams_notes_denies():
    """The connector's write, Outlook and people tools to deny are in the
    notes skill, where the binding gets them."""
    notes = _notes()
    for tool in TEAMS_DENY:
        assert "`%s`" % tool in notes, tool
    assert "Deny (`reader_deny`), always:" in notes


@pytest.mark.checks("bind-reader/teams-notes-parity")
def test_teams_notes_parity():
    """The binding as of today (guard-wiki's teams.md) is what the notes
    give: its reader_deny is exactly the notes' deny-always lists, and each
    operation it binds has that tool in the notes' mapping line."""
    notes = _notes()
    deny = notes.split("Deny (`reader_deny`), always:\n", 1)[1].split("\n## ", 1)[0]
    deny = "\n".join(ln for ln in deny.split("\n") if ln.startswith("- "))
    listed = set(re.findall(r"`([a-z_]+)`", deny))
    bound = contract.list_(GUARD_TEAMS, "reader_deny")
    assert all(t.startswith(M365) for t in bound)
    assert listed == {t[len(M365):] for t in bound} == set(TEAMS_DENY)
    reader = contract.list_(GUARD_TEAMS, "reader")
    assert reader
    for item in reader:
        op, tool = item.split(": ", 1)
        assert tool.startswith(M365), item
        line = re.search(r"^- \*\*%s\*\*: (.*)$" % re.escape(op), notes, re.M)
        assert line and "`%s`" % tool[len(M365):] in line.group(1), item
    assert "not used; bind and deny neither" in notes
    head = notes.split("**Known reader", 1)[0]
    assert ("its steps for the parameters the instance uses decide which operations to bind and test: "
            "bind only those, not every operation mapped here") in head


@pytest.mark.checks("bind-reader/teams-notes-cloud-pair")
def test_teams_notes_cloud_pair():
    """The notes name the connector's local and cloud servers, a pair in
    the wiki plugin's connectors.md, and point there by the wiki plugin's
    name: ${CLAUDE_PLUGIN_ROOT} in the notes would be teams-reader's root."""
    notes = _notes()
    pairs = sourcelib.connector_pairs(posix(PLUGIN))
    assert pairs["claude_ai_Microsoft_365"] == "Microsoft_365"
    assert "`mcp__claude_ai_Microsoft_365__`" in notes and "`mcp__Microsoft_365__`" in notes
    assert "from the wiki plugin's `sources/connectors.md`" in notes
    assert "${CLAUDE_PLUGIN_ROOT}" not in notes
    assert ("the ms-teams contract's rule (only this instance's channels, chats and folders) "
            "applies to it in particular") in notes
    assert "the rule above" not in notes


@pytest.mark.checks("bind-reader/teams-notes-loaded-by")
def test_teams_notes_loaded_by():
    """The notes say who loads them: /wiki:bind-reader, /wiki:ingest once
    per source in its Reader plugin step before Check (not Check itself, not
    at a second point of the ingest), /wiki:audit and /wiki:clarify; and that
    their sections follow the contract's of the same names."""
    desc = contract.field(posix(NOTES), "description")
    assert "/wiki:bind-reader" in desc and "later" not in desc
    assert "/wiki:ingest once per source before Check (its Reader plugin step)" in desc
    for who in ("/wiki:audit", "/wiki:clarify"):
        assert who in desc, who
    assert "stub" not in _notes()
    lead = _notes().split("\n## Bind\n", 1)[0]
    assert "`/wiki:ingest` loads them once per source, in its **Reader plugin** step before the contract's Check" in lead
    assert "`sources.sh show` checks this plugin's manifest at every use" in lead
    for who in ("/wiki:bind-reader", "`/wiki:audit`", "`/wiki:clarify`"):
        assert who in lead, who
    for gone in ("every ingest", "Check loads", "reader-check"):
        assert gone not in desc and gone not in lead, gone
    for sec in ("**List new**", "**Fetch**", "**Resolve citation**", "**Caveats**"):
        assert sec in lead and "\n## %s\n" % sec.strip("*") in _notes(), sec


@pytest.mark.checks("bind-reader/ms-teams-bind-names-no-tool")
def test_ms_teams_bind_names_no_tool():
    """The contract's ## Bind names no tool of the connector; it says, with
    no plugin named, that a reader plugin's notes give them. Its Caveats
    point to those notes for the operation names and denies."""
    text = (SOURCES / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    bind, cav = _section(text, "Bind"), _section(text, "Caveats")
    assert "mcp__" not in bind
    for tool in TEAMS_DENY + TEAMS_MAPPED + ("teams_list_teams", "sharepoint_folder_search"):
        assert tool not in bind, tool
    assert "Known reader" not in bind
    assert ("For a known reader, a reader plugin's notes skill gives the operation mapping, the fixed "
            "arguments and the tools to deny") in bind
    assert "reader_allow" in bind
    assert "the tools to deny are under **Bind**" not in cav
    assert "The readers seen working and their quirks are in the reader plugin's notes." in cav
    assert "Readers seen working" not in cav
    assert "its operation names and the tools to deny are under **Bind**" in _notes_section("Caveats")
    assert "deny them anyway (see **Bind**)" in _notes_section("Caveats")


def _step(text, n):
    start = text.index("\n## %d. " % n)
    end = text.find("\n## ", start + 1)
    return text[start:end if end >= 0 else len(text)]


@pytest.mark.checks("bind-reader/finds-notes-by-name")
def test_finds_notes_by_name():
    """Step 1 finds the reader plugin by name: the instance's reader_plugin
    (unless show refused it), else a loaded <plugin>:<type> skill the user
    confirms, never by a description; loads it, and checks it with
    reader-check --reader before going on (docs/plans/teams-reader-plugin.md,
    Build, 3a)."""
    one = _step(SKILL.read_text(encoding="utf-8"), 1)
    assert "the instance's `reader_plugin`, if it has the line and `show` didn't refuse it" in one
    assert "`reader_plugin: required` or `show` refused the instance's `reader_plugin`" in one
    assert "named `<plugin>:<type>`" in one
    assert "never by a skill's description" in one
    assert "the Skill tool" in one
    # The root comes from the name, never from the model.
    assert "<root>" not in one and "two levels above" not in one, one
    # One path: always --reader, the plugin the binding will name, whether the
    # instance names it already or another one.
    call = "bash ${CLAUDE_PLUGIN_ROOT}/scripts/sources.sh reader-check $ARGUMENTS --reader <plugin>"
    assert "`%s`" % call in one and "one plain call" in one
    assert "the plugin's name written out, whether the instance names it already or not" in one
    assert "reader-check $ARGUMENTS`" not in one, "no call without --reader"
    assert "never from a path you give it" in one
    assert "(after a yes from the user, it may prompt now)" in one
    assert "Unless it prints `reader ok`, stop" in one
    assert ("If it also prints `this instance names <x>; the binding will name <plugin>`, tell the user: the draft "
            "replaces the instance's `reader_plugin`.") in one
    assert "no reader plugin is found (none is named or listed, or the user said no), say so and stop" in one
    assert "if there are several, ask which one" in one
    assert "If the user says no to each, none is found" in one
    assert "If a reader plugin was found: load its notes skill" in one
    assert one.index("If the contract has `reader_plugin: required`, or `show` refused") < one.index(
        "If a reader plugin was found: load")
    two = _step(SKILL.read_text(encoding="utf-8"), 2)
    assert "take it without asking. If that reader isn't available in this session, say so and stop" in two


@pytest.mark.checks("bind-reader/goes-on-after-reader-refusal")
def test_goes_on_after_reader_refusal():
    """A show refusal starting `sources: reader plugin:` doesn't stop the
    skill: it keeps show's output (the session surface) and goes on to find
    the reader plugin, so a rebind fixes a missing, skewed or misspelled
    reader_plugin. Any other refusal stops it, as before."""
    one = _step(SKILL.read_text(encoding="utf-8"), 1)
    show = one.index("sources.sh show $ARGUMENTS")
    went_on = one.index("If it refuses with a message starting `sources: reader plugin:`")
    assert show < went_on < one.index("**Find the reader plugin**")
    assert "don't stop: keep its output above the message (the session surface, the instance, the contract) and go on" in one
    assert "Any other refusal: stop and show the user the message." in one


@pytest.mark.checks("bind-reader/notes-before-mapping")
def test_notes_before_mapping():
    """The notes are loaded (step 1) before any mapping, deny or test, and
    the steps that read the contract's ## Bind read the notes too."""
    text = SKILL.read_text(encoding="utf-8")
    assert text.index("reader-check") < text.index("## 2. Pick the reader") < text.index("## 3. Map the operations")
    either = "the contract's `## Bind` section or the reader plugin's notes"
    for n in (3, 4, 6):
        assert either in _step(text, n), n
    three = _step(text, 3)
    assert "they say which tool, with which fixed arguments, does an operation" in three
    assert ("Which operations to bind and test is still the contract's: its `## Bind` steps for the parameters "
            "the instance uses; don't bind an operation only because the notes map it") in three
    assert "For an operation that neither the `## Bind` section nor the notes map" in three
    assert "every operation they map" not in three and "For an operation it doesn't map" not in three
    # The readers seen working may be in a reader plugin's notes too.
    assert "a reader the contract's Caveats, or a reader plugin's notes, list under readers seen working" in _step(text, 2)


@pytest.mark.checks("bind-reader/drafts-reader-plugin")
def test_drafts_reader_plugin():
    """The draft names the plugin reader-check --reader checked, and
    replaces a reader_plugin line that names another."""
    hand = _step(SKILL.read_text(encoding="utf-8"), 6)
    assert "**`reader_plugin`**" in hand and "`reader_plugin: <plugin>`" in hand
    assert "the one step 1 checked with `reader-check --reader`" in hand
    assert "It replaces a `reader_plugin` line that names another plugin." in hand
    assert "Keep an existing `reader_plugin` line as it is." not in hand


@pytest.mark.checks("add-source/reader-plugin-line")
def test_add_source_reader_plugin_line():
    text = ADD_SOURCE.read_text(encoding="utf-8")
    drafts = text[text.index("## 4. Show the drafts"):text.index("## 5. Write")]
    settings = drafts[drafts.index("\n2. **Settings**"):drafts.index("\n3. **CLAUDE.md**")]
    assert "if the user names a reader plugin as the reader, draft `reader_plugin: <plugin>`" in settings
    assert ("the contract's **Caveats** list readers seen working, or, for a type with `reader_plugin: required`, "
            "a reader plugin's notes do") in settings


@pytest.mark.checks("bind-reader/ms-teams-reader-through-plugin")
def test_ms_teams_reader_through_plugin():
    """For a type with reader_plugin: required, a reader is used through a
    reader plugin that serves the type: the contract's Caveats and
    docs/sources.md say so, and connectors.md compares the connector's
    short names with the reader plugin's notes, not the contract."""
    text = (SOURCES / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    cav = _section(text, "Caveats")
    assert "Any tool will do" not in cav
    assert ("Any reader will do, through a reader plugin that serves this type (its notes map the reader's tools "
            "to the operations; the instance names it in `reader_plugin`)") in cav
    assert "A change of reader is still a new instance file, not a new contract." in cav
    conn = (SOURCES / "connectors.md").read_text(encoding="utf-8")
    assert "match the ms-teams contract" not in conn
    assert "match the ms-teams reader plugin's notes for this connector" in conn
    docs = (REPO / "docs" / "sources.md").read_text(encoding="utf-8")
    assert ("for a type with `reader_plugin: required` (`ms-teams`), a reader that a reader plugin serving the "
            "type maps in its notes") in docs
    assert ("A new connector or reader is therefore a new instance file, not a new contract (for a type with "
            "`reader_plugin: required`, used through a reader plugin whose notes map its tools).") in docs


# The Teams reader notes in an ingest (docs/plans/teams-reader-plugin.md): the
# connector's quirks are in the reader plugin's notes, under the contract
# section they serve; the contract names no connector.
NEUTRAL_CONNECTOR_SPANS = ("`${CLAUDE_PLUGIN_ROOT}/sources/connectors.md`",
                           "attach the connector to the session or routine")
CONTRACT_BARRED = ("nextCursor", "startPage", "endPage", "chatUri", "hostedContents", ".drawio",
                   "unknownFutureValue", "groupId", "50 most", "200 entries", "1000", "teams:///",
                   "afterDateTime", "beforeDateTime", "milliseconds", "offset")


def _notes_section(name):
    return _section(_notes(), name)


@pytest.mark.checks("bind-reader/ms-teams-contract-names-no-connector")
def test_ms_teams_contract_names_no_connector():
    """The whole ms-teams contract names no MCP tool, no connector tool and
    no connector quirk; "connector" stays only in the connectors.md
    reference (the cloud-name pair rule) and in "attach the connector to
    the session or routine" (Check, shared with the other tool types)."""
    text = (SOURCES / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    assert "mcp__" not in text
    for tool in TEAMS_DENY + TEAMS_MAPPED + ("teams_list_teams", "sharepoint_folder_search"):
        assert tool not in text, tool
    for word in CONTRACT_BARRED:
        assert word not in text, word
    rest = text
    for span in NEUTRAL_CONNECTOR_SPANS:
        assert rest.count(span) == 1, span
        rest = rest.replace(span, "")
    assert "connector" not in rest.lower()


@pytest.mark.checks("bind-reader/teams-notes-sections")
def test_teams_notes_sections():
    """The notes have a section per contract section they serve, each with
    the quirks moved out of the contract (and their dates)."""
    notes = _notes()
    assert re.findall(r"^## (.*)$", notes, re.M) == ["Bind", "List new", "Fetch", "Resolve citation", "Caveats"]
    bind = _notes_section("Bind")
    for marker in ("`nextCursor`", "1000-character", "Known reader", "Deny (`reader_deny`), always:",
                   "no filter narrows it to one chat", "`.md`"):
        assert marker in bind, marker
    lst = _notes_section("List new")
    for marker in ("50 most recently updated", "200 entries", "`chatUri`", "`afterDateTime`", "`.drawio`",
                   "`startPage`", "no modified", "(milliseconds)"):
        assert marker in lst, marker
    fetch = _notes_section("Fetch")
    for marker in ("`teams:///`", "1000 characters", "`startPage`", "`endPage`", "`.drawio`",
                   "`application/octet-stream`", "`hostedContents`"):
        assert marker in fetch, marker
    resolve = _notes_section("Resolve citation")
    for marker in ("`beforeDateTime`", "`afterDateTime`", "`file:///<driveId>/<path>`"):
        assert marker in resolve, marker
    cav = _notes_section("Caveats")
    for marker in ("Readers seen working", "`teams_list_teams`", "`groupId=`", "unknownFutureValue",
                   "(verified 2026-10-29)", "(2026-11-22)", "deny them anyway"):
        assert marker in cav, marker
    assert "${CLAUDE_PLUGIN_ROOT}" not in notes


@pytest.mark.checks("bind-reader/ms-teams-points-to-notes")
def test_ms_teams_points_to_notes():
    """Where a reader's specifics matter, the contract says so neutrally
    and points to the reader plugin's notes."""
    text = (SOURCES / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    lst, fetch = _section(text, "List new"), _section(text, "Fetch")
    resolve, cav = _section(text, "Resolve citation"), _section(text, "Caveats")
    assert "follow the reader plugin's notes for this reader's paging and limits" in lst
    assert "follow the reader plugin's notes for its arguments" in fetch
    assert "follow the reader plugin's notes for its arguments" in resolve
    assert "The readers seen working and their quirks are in the reader plugin's notes." in cav
    assert "the reader plugin's notes say why" in _section(text, "Bind")
    assert "may not narrow it to one chat" in text
