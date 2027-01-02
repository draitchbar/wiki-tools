"""The notion contract (docs/adr.md, 10 and 11;
plugins/wiki/sources/notion/SOURCE.md), its tools and denies read from its
own `## Bind`: an instance bound to the connector under a uuid server name
(all six operations, the denies of a binding older than the contract's list,
the cache rule) and one for Notion's own server validate, select and render
their rules, no tool is both bound and denied, and the guard refuses each
denied one. The finding rules (same-day edit, never-ingested pages, a failed
or incomplete listing) are in **List new**. In-process (docs/adr.md, 6);
made-up ids."""

import re
import shutil

import pytest
from wikiplugin.guard import contract
from wikiplugin.sources import reader_checks, readers

from conftest import PLUGIN, TESTS, copytree, posix, write
from contract_wiki import Instance
from test_guard_copilot_names import INST, claude, copilot, deciding

NOTION = posix(PLUGIN / "sources" / "notion" / "SOURCE.md")
TEXT = (PLUGIN / "sources" / "notion" / "SOURCE.md").read_text(encoding="utf-8")
LIT = "mcp__11111111-2222-3333-4444-555555555555__"
CACHE_RULE = "Edit(~/.cache/wiki-sources/*/*/**)"
LOCAL = readers.Session("claude-local", False, lambda _: "/bin/x")
COPILOT = readers.Session("copilot", False, lambda _: "/bin/x")
# Newer than a binding made before the contract was a standard type.
NEWER_DENY = {"notion-spawn-session", "notion-send-message-to-session", "notion-stop-session",
              "notion-update-enabled-skills"}
NOTES = Instance("notion", "notes", "nw")
section, wiki_of, select = NOTES.section, NOTES.wiki_of, NOTES.select


def bullet(head):
    return next(ln for ln in section("Bind").splitlines() if ln.startswith("- **%s**" % head))


def tools():
    """{operation: tool} from the table in `## Bind`."""
    return dict(re.findall(r"^\| ([a-z ]+) \| `(notion-[a-z-]+)`", section("Bind"), re.M))


def denies():
    """The tools the **Deny** bullet of `## Bind` names."""
    return re.findall(r"`(notion-[a-z-]+)`", bullet("Deny"))


def unbound():
    return re.findall(r"`(notion-[a-z-]+)`", bullet("Never bind"))


def instance(form, deny):
    """All six operations and these denies, form a tool name's item."""
    return ("---\nkey: notes\ntype: notion\npages:\n  - Garden notes (aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee)\n"
            "state:\n  - last_checked\nreader:\n%sreader_deny:\n%sreader_allow:\n  - %s\n---\n\n"
            "## Reader\nMade-up reader notes.\n"
            % ("".join("  - %s: %s\n" % (op, form % t) for op, t in tools().items()),
               "".join("  - %s\n" % (form % t) for t in deny), CACHE_RULE))


def older():
    """A binding from before the contract named the newer write tools."""
    return instance(LIT + "%s", [t for t in denies() if t not in NEWER_DENY])


def own_server(mark=" @copilot"):
    return instance("mcp:notion/%s" + mark, denies())


def errors(w):
    contract._cache.clear()
    return reader_checks.all_instance_errors(w, "notes", posix(PLUGIN))


def settings(cli, w):
    """The allow and the deny rules `sources settings notion --key notes` prints."""
    o = cli("sources", "settings", "notion", "--key", "notes", cwd=w).out.decode("utf-8")
    at = o.index('"deny"')
    return tuple(re.findall(r'^\s*"((?:mcp__|Edit).*?)",?$', part, re.M) for part in (o[:at], o[at:]))


@pytest.mark.checks("notion/contract-valid")
def test_contract_validates():
    """Valid, with what existing instances and citations depend on."""
    assert reader_checks.contract_errors(NOTION) == []
    assert reader_checks.all_contract_errors(NOTION) == []
    assert readers.probe_ops(NOTION) == ["show scope", "search"]
    assert contract.field(NOTION, "cite_prefix") == "Notion"
    assert dict(filter(None, map(contract.operation, contract.list_(NOTION, "operations")))) == {
        "search": "required", "fetch page": "required", "list rows": "recommended", "read file": "recommended",
        "list comments": "optional", "show scope": "optional"}
    assert [p.split(":")[0] for p in contract.list_(NOTION, "parameters")] == ["pages (required)", "skip (optional)"]
    assert [s.split(":")[0] for s in contract.list_(NOTION, "state")] == ["last_checked"]
    assert contract.list_(NOTION, "recommended_tools") == [CACHE_RULE + " (read file)"]
    assert '`"Notion: <root title> > <path below the root> (edited YYYY-MM-DD)"`' in section("Cite")


@pytest.mark.checks("notion/tools-only-in-bind")
def test_no_tool_outside_bind_and_caveats():
    rest = TEXT.replace(section("Bind"), "").replace(section("Caveats"), "")
    assert not re.findall(r"notion-[a-z]|mcp__|has_more|_cursor|page_url|data_source_url|\bsql\b", rest)


@pytest.mark.checks("notion/bound-not-denied")
def test_bound_and_denied_apart():
    """Every operation has a tool, and no tool is in two of the three lists."""
    levels = [contract.operation(o)[0] for o in contract.list_(NOTION, "operations")]
    assert sorted(tools()) == sorted(levels)
    lists = [*tools().values(), *denies(), *unbound()]
    assert len(lists) == len(set(lists))
    assert set(denies()) > NEWER_DENY and len(denies()) == 42


@pytest.mark.checks("notion/deny-writes")
def test_every_write_verb_denied():
    """Nothing the contract names for reading is called like a write."""
    write_verb = re.compile(r"-(create|update|delete|restore|move|duplicate|convert|upload|set|resolve|cancel|spawn|"
                            r"send|stop)\b")
    assert [t for t in [*tools().values(), *unbound()] if write_verb.search(t)] == []
    assert bullet("Copilot deny call:").split("`")[1] in denies()


@pytest.mark.checks("notion/older-binding")
def test_uuid_binding(tmp_path, cli):
    """The connector under its uuid name, bound with the older denies: valid
    unchanged, every operation selected, each denied tool a deny rule."""
    w = wiki_of(tmp_path, older())
    assert errors(w) == []
    names = {op: LIT + t for op, t in tools().items()}
    sel = select(w, LOCAL, names.values())
    assert sel.out is None and dict(sel.picked) == names
    assert sel.probe == ("show scope", names["show scope"])
    allow, deny = settings(cli, w)
    assert sorted(allow) == sorted([*names.values(), "Edit(~/.cache/wiki-sources/nw/notes/**)"])
    assert sorted(deny) == sorted(LIT + t for t in denies() if t not in NEWER_DENY)
    assert select(w, COPILOT, names.values()).out is not None


@pytest.mark.checks("notion/required-only")
def test_required_operations_only(tmp_path):
    """Search and fetch page alone are a binding; the probe is then search."""
    text = "".join(ln for ln in older().splitlines(True)
                   if not re.match(r"  - (list rows|read file|list comments|show scope): ", ln))
    w = wiki_of(tmp_path, text)
    assert errors(w) == []
    sel = select(w, LOCAL, [LIT + t for t in tools().values()])
    assert sel.out is None and set(dict(sel.picked)) == {"search", "fetch page"}
    assert sel.probe == ("search", LIT + tools()["search"])


@pytest.mark.checks("notion/own-server-copilot")
def test_own_server_in_copilot(tmp_path):
    w = wiki_of(tmp_path, own_server())
    assert errors(w) == []
    names = {op: "notion-" + t for op, t in tools().items()}
    sel = select(w, COPILOT, names.values())
    assert sel.out is None and dict(sel.picked) == names
    assert select(w, LOCAL, ["mcp__notion__" + t for t in tools().values()]).out is not None


@pytest.mark.checks("notion/own-server-both")
def test_own_server_in_both(tmp_path, cli):
    """Without `@copilot`: both clients select it, and every deny is a rule."""
    w = wiki_of(tmp_path, own_server(""))
    assert errors(w) == []
    assert select(w, COPILOT, ["notion-" + t for t in tools().values()]).out is None
    assert select(w, LOCAL, ["mcp__notion__" + t for t in tools().values()]).out is None
    assert sorted(settings(cli, w)[1]) == sorted("mcp__notion__" + t for t in denies())


@pytest.mark.parametrize("text, payload, prefix, left", [
    pytest.param(older, claude, LIT, NEWER_DENY, id="notion/guard-uuid"),
    pytest.param(own_server, copilot, "notion-", set(), id="notion/guard-copilot"),
])
def test_guard(text, payload, prefix, left, tmp_path):
    """The guard passes the bound reads and refuses each denied tool."""
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    shutil.rmtree(w / INST)
    write(w / INST / "notes.md", text())
    for t in tools().values():
        assert deciding(payload(prefix + t, {}), w) == "", t
    for t in set(denies()) - left:
        assert deciding(payload(prefix + t, {}), w) == "source_denies", t


def row(head):
    """The cells of the **List new** table's row that says head."""
    line = next(ln for ln in section("List new").splitlines() if ln.startswith("   | ") and head in ln)
    return line.strip().strip("|").split(" | ")


@pytest.mark.checks("notion/same-day")
def test_same_day_rule():
    """An already named page is skipped only when edited before the day it
    was read; on that day it is read again, unattended reported and kept
    for the next attended run."""
    assert row("edited before the day it was last read")[1].startswith("already read: skipped")
    _, attended, unattended = row("edited **on the day** it was last read, or that day isn't known")
    assert "**read it again** and compare it with the pages citing it" in attended
    assert unattended.startswith("not read: reported and left")
    assert "whatever its edited date" in row("the newest row naming it says left")[0]
    assert '`; left: "<…>"`' in section("Mark ingested") and '`; read: "' in section("Mark ingested")


@pytest.mark.checks("notion/day-boundary")
def test_day_boundary():
    """Both dates are the day the walk began, and an unsure time zone gives
    the row's date and last_checked the same day of slack."""
    assert "The row's date and `last_checked_<key>` are the day the run's walk **began**" in section("Mark ingested")
    days = next(ln for ln in section("List new").splitlines() if ln.startswith("   - **Days:**"))
    assert "convert it first" in days
    assert "an edit the day before the row's date counts as on that day" in days
    assert "one the day before `last_checked_<key>` as on or after it" in days


@pytest.mark.checks("notion/walk-in-parts")
def test_walk_in_parts():
    """last_checked waits for the last part; one place says when it moves."""
    mark = section("Mark ingested")
    assert "stays where it is" in mark and "while a part of a walk in parts is still to come" in mark
    assert "after the last part, it becomes the day the first part's walk began" in mark
    parts = next(ln for ln in section("List new").splitlines() if ln.startswith("A large subtree"))
    assert "those still to come" in parts and parts.endswith("When `last_checked_<key>` moves: **Mark ingested**.")


@pytest.mark.checks("notion/same-path")
def test_same_path():
    """Two pages with one path are told apart by id, never by the name."""
    several = next(ln for ln in section("List new").splitlines() if ln.startswith("   - **Several pages with one path**"))
    assert "for an older row, one title" in several and "none is known by the name alone" in several
    assert "only by its page id in a row" in several and "unattended, only report them" in several
    assert '`"<root title> > <path>" (<page id>)`' in section("Mark ingested")


@pytest.mark.checks("notion/renamed-or-moved")
def test_renamed_or_moved():
    """A page the walk only missed isn't a renamed one, and unattended a
    likely rename changes no citation."""
    moved = next(ln for ln in section("List new").splitlines() if ln.startswith("   - **Renamed or moved:**"))
    assert "A known page is gone only when the walk no longer finds it" in moved
    assert "every listing that could hold it was complete (step 2) and walked in this run" in moved
    assert "as **Resolve citation** requires before `source-missing`" in moved
    assert "a page under a `skip` rule isn't gone" in moved
    assert moved.endswith("Unattended, only report it: change no citation.")


@pytest.mark.checks("notion/unreadable-page")
def test_unreadable_page():
    """A known page that couldn't be read is left; a new one isn't recorded
    as read, so the never-ingested report has it."""
    mark = section("Mark ingested")
    assert "a page that couldn't be read)" in mark
    assert "A new page that couldn't be read is in neither, but named as not read" in mark


@pytest.mark.checks("notion/never-ingested")
def test_never_ingested_rule():
    """Older pages neither the history nor a citation names are reported;
    a row that calls a page left or not read yet doesn't make it known."""
    _, attended, unattended = row("edited before `last_checked_<key>`, not known")
    assert "**never ingested**" in attended and "the user picks" in attended and "`skip` rule" in attended
    assert unattended.startswith("only reported")
    known = next(ln for ln in section("List new").splitlines() if ln.startswith("3. **Known pages.**"))
    assert "`raw/sync-log.md` history row" in known and "`sources:`" in known
    assert "names it as read or `held back:`" in known  # ingest's Suspicious items
    assert "names it as left, skipped or not read yet doesn't make it known" in known


@pytest.mark.checks("notion/failed-listing", "notion/incomplete-listing")
def test_listing_rules():
    """A failed listing isn't an empty one, nor a partial one complete, and
    either keeps last_checked where it is."""
    rule = next(ln for ln in section("List new").splitlines() if ln.startswith("2. **Every listing"))
    assert "**not listed** if the call failed or was refused" in rule
    assert "gives no way to go on" in rule and "split the listing with the reader's filters" in rule
    assert "**not fully listed** if no split makes it complete" in rule
    assert "Never take one for empty or complete" in rule
    assert "`last_checked_<key>` stays where it is" in rule
    assert "isn't a failed source, unattended either" in rule and "A root that can't be opened is a failed Check" in rule
    assert "if anything was **not listed** or **not fully listed**" in section("Mark ingested")
    more = bullet("More rows:")
    assert "`has_more: true` without one means that the listing is incomplete" in more and "10,000" in more


@pytest.mark.checks("notion/unattended")
def test_unattended_rules():
    assert "unattended, leave it out and report it" in section("List new")
    assert "Unattended, only list them in the report" in section("Fetch")


@pytest.mark.checks("notion/base64")
def test_base64_only_from_a_saved_file():
    """As the core rule: a file whose base64 came back inline isn't read."""
    fetch = section("Fetch")
    assert "Never retype base64" in fetch and "{wiki} decode-download <key>" in fetch
    assert "Write the base64" not in TEXT


@pytest.mark.checks("notion/attachment-path")
def test_attachment_path_has_no_title():
    """A title may hold characters Windows refuses in a path: the folder is
    the page's id, and the file's name is cleaned."""
    fetch = section("Fetch")
    assert "'<input file>' '<page id>/<file name>'" in fetch
    assert """in the file name each of `: ? " * < > | \\ /`, which Windows doesn't allow, replaced by `-`""" in fetch


@pytest.mark.checks("notion/unseen-named")
def test_caveats_name_what_is_unseen():
    unseen = next(ln for ln in section("Caveats").splitlines() if ln.startswith("- **Not seen working yet:**"))
    assert "**read file**, **list comments**" in unseen and "Notion's own server" in unseen
