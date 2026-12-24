"""/wiki:bind-reader and the tool-neutral contracts it binds
(docs/plans/reader-binding.md, phase 2): every access: tools contract
has a ## Bind section and sends Check to the skill, and the skill is
model-invocable, runs the call form and names no script allow rule."""

import re

import pytest

import contract
import sourcelib
from conftest import GMAIL_DENY, PLUGIN, TESTS, cloud_on, copytree, git, posix, write

SOURCES = PLUGIN / "sources"
SKILL = PLUGIN / "skills" / "bind-reader" / "SKILL.md"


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
    # The call form needs no allow rule; no script is named in the frontmatter.
    assert "allowed-tools" not in fm and "${CLAUDE_PLUGIN_ROOT}" not in fm
    assert "{wiki} sources show $ARGUMENTS" in SKILL.read_text(encoding="utf-8")


@pytest.mark.checks("bind-reader/skill-rules")
def test_skill_rules():
    """One order in both clients (owner decision 1, docs/adr.md 11): draft
    and install, denies included, then verify, then test; Copilot's deny
    call comes last."""
    text = SKILL.read_text(encoding="utf-8")
    install = text.index("## 4. Draft and install, denies included")
    test = text.index("## 6. Test each operation")
    deny_call = text.index("## 7. Copilot CLI: the deny call, last")
    hand = text.index("## 8. Hand over")
    assert install < test < deny_call < hand, "write tools are denied before any test call; the deny call is last"
    assert "check-settings" in text[install:test]
    assert "plain Yes" in text
    assert "**stops**" in text


@pytest.mark.checks("bind-reader/one-word-key")
def test_one_word_key():
    """Extra words after the key are not part of it and not dropped
    silently: the skill stops before any command and asks for one key
    (issue 257)."""
    text = SKILL.read_text(encoding="utf-8")
    rule = next(line for line in text.splitlines() if line.startswith("- `$ARGUMENTS` must be"))
    assert "exactly one word" in rule and "more than one word" in rule
    assert "stop before any command and ask for one instance key" in rule
    assert text.index(rule) < text.index("{wiki} sources show $ARGUMENTS")


@pytest.mark.checks("bind-reader/ms-teams-contract")
def test_ms_teams_contract():
    """ms-teams (docs/adr.md 10): Check stops for a parameter's unbound
    operation; Bind names the connector's denies (write, Outlook, people)
    and hands over no snapshot allow (the call form needs none)."""
    text = (SOURCES / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    check, bind = _section(text, "Check"), _section(text, "Bind")
    assert "every operation it needs (the table above) must be bound" in check
    for tool in ("teams_send_channel_message", "teams_reply_channel_message", "teams_send_chat_message",
                 "teams_create_chat", "outlook_create_event", "outlook_email_search", "outlook_calendar_search",
                 "outlook_find_available_time", "find_meeting_availability", "search_people", "get_me"):
        assert "`%s`" % tool in bind, tool
    assert "scripts/file-snapshot.sh" not in text and "reader_allow" in bind
    assert "can't verify" not in text
    assert "sources/ms-teams/snapshot" not in text
    assert "`{wiki} file-snapshot <key> compare`" in _section(text, "List new")
    assert "`{wiki} file-snapshot <key> save`" in _section(text, "Mark ingested")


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


@pytest.mark.checks("bind-reader/onenote-contract-neutral")
def test_onenote_contract_names_no_reader_outside_caveats():
    """onenote (docs/adr.md 10): the reader seen working is a note in
    Caveats; the procedure sections name neither its script nor its commands."""
    text = (SOURCES / "onenote" / "SOURCE.md").read_text(encoding="utf-8")
    for name in ("Check", "List new", "Fetch", "Cite", "Resolve citation"):
        sec = _section(text, name)
        assert "onenote.sh" not in sec and "section-export" not in sec, name


@pytest.mark.checks("bind-reader/proton-contract-neutral")
def test_proton_contract_names_no_reader_outside_caveats():
    """proton-files (docs/adr.md, 10): the reader
    seen working is a note in Caveats and Bind; the procedure sections name
    neither its script, its skill, its server nor its input names."""
    text = (SOURCES / "proton-files" / "SOURCE.md").read_text(encoding="utf-8")
    words = ("drive.sh", "drive.py", "proton:drive", "--root", "--to", "--base", "mcp__", "mcp:proton",
             "`root`", "`base`", "`since`")
    for name in ("Check", "List new", "Fetch", "Cite", "Resolve citation"):
        sec = _section(text, name)
        assert sec, name
        for w in words:
            assert w not in sec, (name, w)


@pytest.mark.checks("bind-reader/bind-extras")
def test_skill_carries_bind_extras():
    """A contract's `## Bind` may add denies, `## Reader` lines and settings
    lines (ms-teams: Outlook and people tools, the folder mode, the
    snapshot allow); the skill carries them, in words that name no source."""
    text = SKILL.read_text(encoding="utf-8")
    # The denies, the drafts and the settings lines are one install round (J3).
    install = text[text.index("## 4. Draft and install, denies included"):text.index("## 5. Verify the install")]
    assert "any other tools the contract's `## Bind` section says to deny" in install
    assert "plus any the `## Bind` section says to deny" in install
    assert "plus any lines the `## Bind` section says to record" in install
    assert "plus any settings lines the `## Bind` section names" in install
    body = text.split("\n---\n", 1)[1]
    assert not re.search(r"teams|outlook|Microsoft", body, re.I)


def test_skill_reader_allow_as_written():
    """A contract's recommended rule goes in reader_allow exactly as written
    (issue #260): `sources settings` narrows it, never the item."""
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    assert "copied exactly as the contract writes it, stars included" in text
    assert "never narrow it by hand; `{wiki} sources settings <type> --key <key>` narrows it" in text


def test_step4_does_not_run_settings_key_before_install():
    """`sources settings <type> --key` reads the installed instance file, so
    before the install it prints the previous binding's rules (#258): step 4
    drafts the `reader_allow` lines from the draft and says not to run it;
    step 5, after the install, is where it confirms them."""
    text = SKILL.read_text(encoding="utf-8")
    step4 = text[text.index("## 4. Draft and install, denies included"):text.index("## 5. Verify the install")]
    cmd = "`{wiki} sources settings <type> --key $ARGUMENTS`"
    assert cmd in step4
    assert "Don't run " + cmd in step4
    assert "reads the installed instance file" in step4
    assert "run it after the install (step 5)" in step4
    assert "$ARGUMENTS` prints it" not in step4
    assert "Edit(~/.cache/wiki-sources/<wiki>/$ARGUMENTS/<path>)" in step4


# Names of sources, servers and tools the skill must not carry: they belong
# in each contract's `## Bind` (docs/adr.md, 2).
_SOURCE_WORDS = re.compile(r"jira|atlassian|rovo|confluence|gmail|google|drive|onenote|proton|teams|outlook|"
                           r"microsoft|workiq|work iq|executeRead|executeWrite|listJira", re.I)


@pytest.mark.checks("bind-reader/merged-bind")
def test_skill_merged_bind():
    """The merged bind (J3): either client binds, keeping the other's items;
    `@copilot` by default in Copilot, dropped by a later Claude bind of the
    same server; the plugin copy's commit and the other client's update
    line; the select self-test first; the deny call never under --allow-all;
    no source, server or tool named."""
    text = SKILL.read_text(encoding="utf-8")
    assert "**The other client's items stay.**" in text
    assert "recommending `@copilot`" in text and "drop `@copilot`" in text
    assert "Wiki guard: active (<commit>)" in text
    assert "claude plugin marketplace update wiki-tools" in text
    assert "claude plugin update wiki@wiki-tools --scope project" in text
    assert "copilot plugin marketplace update wiki-tools" in text
    assert "copilot plugin update wiki@wiki-tools" in text
    assert "Claude Code's copy (its plugin root under `.claude/plugins/cache/`" in text  # Copilot may run it
    test = text[text.index("## 6. Test each operation"):text.index("## 7. Copilot CLI: the deny call, last")]
    assert "{wiki} sources select $ARGUMENTS" in test and "reader-selection.md" in test
    deny_call = text[text.index("## 7. Copilot CLI: the deny call, last"):text.index("## 8. Hand over")]
    assert "--allow-all" in deny_call and "**no** arguments" in deny_call
    assert not _SOURCE_WORDS.search(text), _SOURCE_WORDS.search(text)


@pytest.mark.checks("bind-reader/state-field")
def test_skill_adds_state_field(tmp_path):
    """Step 4 has the bind add a state field the contract's Bind section asks
    for and never remove one; an instance with such a field added validates."""
    text = SKILL.read_text(encoding="utf-8")
    step = text[text.index("## 4. Draft and install"):text.index("## 5. Verify the install")]
    bullets = [b for b in step.splitlines() if b.startswith("- **`state`**")]
    assert len(bullets) == 1
    assert "`## Bind` section says a binding needs" in bullets[0] and "never remove one" in bullets[0]
    assert not _SOURCE_WORDS.search(bullets[0])
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    inst = w / ".claude/sources/instances/teams.md"
    body = inst.read_text(encoding="utf-8")
    assert "  - cursor\n" in body
    inst.write_bytes(body.replace("  - cursor\n", "  - cursor\n  - folders_checked\n").encode("utf-8"))
    ok, errs = sourcelib.quietly(sourcelib.validate_instance, str(w), "teams", str(PLUGIN))
    assert ok, errs


@pytest.mark.checks("bind-reader/uneven-group")
def test_skill_uneven_group_redraft():
    """Step 6: an `out:` line for a cursor group this bind changed means the
    group is bound unevenly between the clients, and the draft is redone;
    naming no source."""
    text = SKILL.read_text(encoding="utf-8")
    step = text[text.index("## 6. Test each operation"):text.index("## 7. ")]
    para = next(p for p in step.split("\n\n") if "bound unevenly between the clients" in p)
    assert "every operation the other client binds in it, or none" in para and "redraft" in para
    assert not _SOURCE_WORDS.search(para)


@pytest.mark.checks("bind-reader/other-instance-file")
def test_skill_other_instance_file():
    """A refusal or note naming another instance's file: the skill tells
    the installer's two markers apart and has that file fixed through the
    same install flow, naming no source."""
    text = SKILL.read_text(encoding="utf-8")
    verify = text[text.index("## 5. Verify the install"):text.index("## 6. Test each operation")]
    assert "**Another instance's file.**" in verify
    assert "`caused by this file`" in verify and "`already there`" in verify
    assert "step 4's command, with that file's target" in verify
    assert not _SOURCE_WORDS.search(verify)


def _check(t):
    return _section((SOURCES / t / "SOURCE.md").read_text(encoding="utf-8"), "Check")


TOOL_NAMED = ["gmail", "jira", "ms-teams", "google-drive"]
# What a contract or the skill quotes from `sources show`, with the contracts that quote it.
QUOTED = {
    "this session: cloud": TOOL_NAMED,
    "Reader tools and their cloud names": TOOL_NAMED,
    "cloud: denied": TOOL_NAMED,
    "cloud: unknown": TOOL_NAMED,
    "cloud rules missing from .claude/settings.json": TOOL_NAMED,
}


def _show_cloud(tmp_path):
    """`sources show` of a gmail, a jira and a google-drive instance in a
    cloud session, cloud sessions on for the wiki."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    git(w, "init", "-q")
    cloud_on(w)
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
    """Each string the contracts and the skill quote from `sources show`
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
    return {t: _section((SOURCES / t / "SOURCE.md").read_text(encoding="utf-8"), "Bind")
            for t in _tool_neutral()}


def test_connector_pairs_in_bind_notes():
    """Each pair's local server and each of its cloud servers appear,
    backticked, in some tool-neutral contract's ## Bind."""
    notes = " ".join(_bind_notes().values())
    for local, clouds in sourcelib.connector_pairs(posix(PLUGIN)).items():
        assert "`mcp__%s__`" % local in notes, local
        for cloud in clouds:
            assert "`mcp__%s__`" % cloud in notes, cloud


def test_bind_servers_paired():
    pairs = sourcelib.connector_pairs(posix(PLUGIN))
    known = set(pairs) | {c for cs in pairs.values() for c in cs}
    assert not UNPAIRED & known, "a connector in connectors.md is no longer unpaired"
    for t, bind in _bind_notes().items():
        for srv in _SERVER.findall(bind.replace("mcp__<server>__", "")):
            assert srv in known | UNPAIRED, (t, srv)


@pytest.mark.checks("bind-reader/reader-plugin")
def test_skill_reader_plugin():
    """A reader plugin binds through the MCP tools it ships, found in the
    session's tool list (docs/adr.md, 2 and 11): the Claude
    literal and the `@copilot` item per operation, the contract's shell
    denies; never a clone or a script path; a plugin with no MCP server
    can't be bound from its install. No source, server or tool named."""
    text = SKILL.read_text(encoding="utf-8")
    pick = text[text.index("## 2. Pick the reader"):text.index("## 3. Map the operations")]
    para = next(ln for ln in pick.splitlines() if ln.startswith("- a reader plugin"))
    assert "found in this session's tool list" in para
    assert "`mcp__plugin_<plugin>_<server>__<tool>`" in para and "`<server>-<tool>`" in para
    assert "Never search for a clone, a plugin folder or a script path" in para
    assert "can't be bound from its install" in para
    draft = text[text.index("## 4. Draft and install"):text.index("## 5. Verify the install")]
    form = next(ln for ln in draft.splitlines() if ln.startswith("- a reader plugin's MCP server"))
    assert "`mcp__plugin_<plugin>_<server>__<tool>`" in form and "`mcp:<server>/<tool> @copilot`" in form
    assert "one item per operation in each client" in form and "keeps the other client's items" in form
    assert "shell rules the `## Bind` section names" in form
    assert not _SOURCE_WORDS.search(para + form), _SOURCE_WORDS.search(para + form)


@pytest.mark.checks("bind-reader/search-before-no-reader")
def test_skill_searches_before_no_reader():
    """Clients load MCP tools on demand: a reader whose tools aren't listed
    is looked up by tool search, in each client's way, before the candidates
    are judged, and once more before the bind stops with no reader."""
    text = SKILL.read_text(encoding="utf-8")
    pick = text[text.index("## 2. Pick the reader"):text.index("## 3. Map the operations")]
    para = next(ln for ln in pick.splitlines() if ln.startswith("**Search before you rule a reader out.**"))
    assert pick.index(para) < pick.index("Candidates for this session, in this order:")
    assert "`## Bind` or its Caveats name for this client" in para
    assert "ToolSearch" in para and "`tool_search_tool`" in para
    assert "counts as in this session's tool list" in para and "Call none of them yet" in para
    stop = next(ln for ln in pick.splitlines() if "If none can do the contract's **required** operations" in ln)
    assert "repeat the search once" in stop and "with the names you searched for" in stop
    assert "load none yet" not in pick
    assert not _SOURCE_WORDS.search(para + stop), _SOURCE_WORDS.search(para + stop)


@pytest.mark.checks("bind-reader/unheaded-notes")
def test_skill_unheaded_reader_notes():
    """Merging a second reader moves the first reader's unheaded notes under
    its heading, and lists notes that contradict the contract for the user to
    drop; no source, server or tool named."""
    text = SKILL.read_text(encoding="utf-8")
    draft = text[text.index("## 4. Draft and install"):text.index("## 5. Verify the install")]
    assert "**Unheaded notes.**" in draft
    para = draft[draft.index("**Unheaded notes.**"):].split("\n")[0]
    assert "no per-reader heading" in para and "move those notes under the heading" in para
    assert "in the draft the user reviews" in para and "ask the user" in para
    assert "contradicts it in the hand-over" in para and "Never drop or reword one yourself" in para
    hand = text[text.index("## 8. Hand over"):]
    assert "contradicts the contract, for the user to drop" in hand
    assert not _SOURCE_WORDS.search(para), _SOURCE_WORDS.search(para)


@pytest.mark.checks("bind-reader/settings-valid-json")
def test_skill_settings_must_parse():
    """Issue #337: a pasted settings file that no longer parses is ignored
    whole, denies included. Step 4 tells the user the file must stay valid
    JSON; step 5 names invalid JSON as the cause and check-settings as the
    check (it reports NOT valid JSON)."""
    text = " ".join(SKILL.read_text(encoding="utf-8").split())
    step4 = text[text.index("## 4. Draft and install"):text.index("## 5. Verify the install")]
    step5 = text[text.index("## 5. Verify the install"):text.index("## 6. Test each operation")]
    assert "must still be valid JSON after the paste" in step4
    assert "denied tools leave the session only once it parses" in step4
    assert "invalid JSON, such as a trailing comma" in step5
    assert "`check-settings` prints `NOT valid JSON`" in step5
    assert "but only for the wiki's own file" in step5
    assert "Don't test anything until both are clean" in step5
