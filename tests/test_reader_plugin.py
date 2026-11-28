"""The teams-reader prototype (spike check 2, docs/plans/teams-reader-plugin.md):
its manifest, its plugin.json dependency on wiki, the marketplace listing
both, and the guard ignoring an instance's reader_plugin. Validation of
reader_plugin is in test_reader_binding.py; the one-way dependency and
prose-only checks are in test_source_neutral.py."""

import json
import re

import pytest

import contract
import install_source
import sources
from conftest import PLUGIN_BASH, TESTS, call_main, copytree, git, posix, write

REPO = TESTS.parent
READER = REPO / "plugins" / "teams-reader"
WIKI = REPO / "plugins" / "wiki"
M365 = "mcp__claude_ai_Microsoft_365__"
INST = ".claude/sources/instances"
SKILLS = WIKI / "skills"
# A core skill names no type, server or reader (docs/adr.md, 2).
NAMED = re.compile(r"teams|outlook|Microsoft", re.I)
# The neutral load of a reader plugin's notes, the same in ingest, audit and clarify.
LOAD = ("load `<reader_plugin>:<type>` with the Skill tool (already loaded is fine) and run "
        "`bash ${CLAUDE_PLUGIN_ROOT}/scripts/sources.sh reader-check <key>` as one plain call")
# Check's message when the notes skill can't load, the same at every load.
NOT_LOADED = "\"the reader plugin this instance names isn't loaded; see `reader_plugin`\""
ORDINARY = (TESTS / "fixtures" / "guard" / "pass-ordinary-bash.json").read_text()


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.checks("reader-plugin/manifest-dependencies")
def test_plugin_json():
    """teams-reader depends on wiki from its own marketplace (the documented
    same-marketplace form), with no version range; neither plugin has a
    version (no semver for wiki)."""
    p = _json(READER / ".claude-plugin" / "plugin.json")
    assert p["name"] == "teams-reader" and p["description"]
    assert p["author"] == {"name": "draitchbar"}
    assert p["dependencies"] == [{"name": "wiki"}]  # same marketplace: no "marketplace" key
    assert "version" not in p
    assert "version" not in _json(WIKI / ".claude-plugin" / "plugin.json")


@pytest.mark.checks("reader-plugin/marketplace")
def test_marketplace_lists_both():
    m = _json(REPO / ".claude-plugin" / "marketplace.json")
    assert m["name"] == "wiki-tools"
    assert {p["name"]: p["source"] for p in m["plugins"]} == {
        "wiki": "./plugins/wiki", "teams-reader": "./plugins/teams-reader"}
    assert all("version" not in p for p in m["plugins"])


@pytest.mark.checks("reader-plugin/reader-md")
def test_reader_md():
    """READER.md's frontmatter, in the contracts' flat format."""
    f = posix(READER / "READER.md")
    assert contract.has_fm(f)
    assert contract.field(f, "serves") == "ms-teams"
    assert contract.field(f, "interface") == "1"
    assert (WIKI / "sources" / contract.field(f, "serves") / "SOURCE.md").is_file()


@pytest.mark.checks("reader-plugin/notes-skill")
def test_notes_skill():
    """The notes skill Check loads as <reader_plugin>:ms-teams: named after
    the type it serves, model-invocable, not in the user's / menu."""
    f = posix(READER / "skills" / "ms-teams" / "SKILL.md")
    assert contract.field(f, "name") == "ms-teams"
    assert contract.field(f, "description")
    fm = contract.fm(f)
    assert "user-invocable: false" in fm
    assert not any(ln.startswith("disable-model-invocation:") for ln in fm)


@pytest.mark.checks("reader-plugin/check-step")
def test_contract_check_step():
    """The ms-teams contract's Check opens with the neutral reader-plugin
    checks, at the start of its Reader step (which test_bind_reader
    requires to be step 1): a binding without a reader plugin stops; else
    the notes skill is loaded (its stop message) and reader-check compares
    the plugin's manifest (one plain call without a path: it finds the
    plugin by name; its message on exit 1). The reader-list check follows whether
    reader_plugin is set or not, not only when it is unset."""
    text = (WIKI / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    check = text.split("\n## Check\n", 1)[1].split("\n## ", 1)[0]
    first = check.split("\n", 1)[0]
    plug, sep, rest = first.partition(" Then, whether the instance has `reader_plugin` or not: ")
    assert sep, first
    without, sep, plug = plug.partition(" Otherwise, if the instance has `reader_plugin`, load that plugin's notes skill")
    assert sep, first
    assert without == ("1. **Reader.** First, if `show` printed that this instance is bound without a reader plugin "
                       "(a **Check needed** line naming `reader_plugin: required`), stop the ingest and show the "
                       "user that line.")
    assert "`<reader_plugin>:ms-teams`" in plug
    assert ("stop the ingest and show the user \"the reader plugin this instance names isn't loaded; "
            "see `reader_plugin`\"") in plug
    load, sep, cmp = plug.partition(" Once it is loaded, ")
    assert sep and "reader-check" not in load, plug
    assert ("run `bash ${CLAUDE_PLUGIN_ROOT}/scripts/sources.sh reader-check <key>` as one plain call (it finds "
            "the reader plugin by its name beside this wiki plugin); unless it prints `reader ok`, stop the "
            "ingest and show the user its output or the guard's refusal (the reader plugin isn't installed "
            "beside this wiki plugin, isn't the one this instance names, doesn't serve this type, or was "
            "written for another version of the wiki plugin).") in cmp
    assert "exits 1" not in cmp, cmp
    # The root comes from the name, never from the model (teams-reader-ingest, decision 3).
    assert "<root>" not in check and "two levels above" not in check and "--reader" not in check, check
    assert "other sources" not in plug and "Otherwise" not in plug
    assert rest.startswith("if it has no `reader` list, stop the ingest and start `/wiki:bind-reader <key>`")


@pytest.mark.parametrize("line,want", [
    pytest.param("reader_plugin: teams-reader", None, id="reader-plugin/cli-valid"),
    pytest.param("reader_plugin: ../evil", "reader_plugin '../evil' must be a kebab-case plugin name",
                 id="reader-plugin/cli-bad"),
    pytest.param("reader_plugin: teams-reader\nreader_plugin: ../evil", "reader_plugin is given more than once",
                 id="reader-plugin/cli-twice"),
    pytest.param(" reader_plugin: ../evil", "' reader_plugin: ../evil' looks like reader_plugin",
                 id="reader-plugin/cli-indented"),
    pytest.param("Reader_Plugin: ../evil", "'Reader_Plugin: ../evil' looks like reader_plugin",
                 id="reader-plugin/cli-case"),
    pytest.param("reader_plugin: teams-reader ", "must be a kebab-case plugin name", id="reader-plugin/cli-nbsp"),
])
def test_reader_plugin_cli(line, want, tmp_path, pydata):
    """A bad reader_plugin is refused by install-source-file.sh's check and
    reported by sources.sh show (both in-process, as their launchers call
    them); a valid one passes both."""
    sw = copytree(TESTS / "guard-wiki", tmp_path / "sw")
    git(sw, "init", "-q")
    write(sw / "CLAUDE.md", "# W\n")
    text = (sw / INST / "teams.md").read_text(encoding="utf-8")
    assert "\nstate:" in text
    content = text.replace("\nstate:", "\n%s\nstate:" % line, 1)
    write(tmp_path / "scratch" / "pasted", content)
    r = call_main(install_source.main, ["--plugin", PLUGIN_BASH, "check", "instances/teams.md",
                                        posix(tmp_path / "scratch")],
                  cwd=sw, env={"HOME": posix(write(tmp_path / "home" / ".keep", "").parent)})
    out = r.merged.decode("utf-8", "surrogateescape")
    if want is None:
        assert r.rc == 0, out
    else:
        assert r.rc == 1 and want in out, out
    write(sw / INST / "teams.md", content)
    r = call_main(sources.main, ["--plugin", PLUGIN_BASH, "show", "teams"], cwd=sw,
                  env={"CLAUDE_PLUGIN_DATA": pydata})
    out = r.merged.decode("utf-8", "surrogateescape")
    if want is None:
        assert "Source teams: valid" in out, out
    else:
        assert "Source teams: valid" not in out and want in out, out


def _inst(wiki, key, typ, *lines):
    write(wiki / INST / (key + ".md"),
          "---\nkey: %s\ntype: %s\n%sstate:\n  - last_checked\n---\n"
          % (key, typ, "".join(ln + "\n" for ln in lines)))


def _mcp(tool, **ti):
    return json.dumps({"session_id": "t", "cwd": "/home/u/wikis/mywiki", "hook_event_name": "PreToolUse",
                       "tool_name": tool, "tool_input": ti, "tool_use_id": "x"})


@pytest.mark.parametrize("value", [
    pytest.param("teams-reader", id="guard/reader-plugin-ignored-valid"),
    pytest.param("Teams_Reader", id="guard/reader-plugin-ignored-bad"),
])
def test_reader_plugin_ignored(value, tmp_path, guard_run):
    """The guard ignores reader_plugin, as it does reader_allow (docs/adr.md,
    11), even a value that validation refuses: the wiki isn't broken and a
    bound tool still passes. A reader plugin that isn't loaded is Check's
    stop, not the guard's."""
    gw = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    _inst(gw, "x", "ms-teams", "reader:", "  - read file: %sread_resource" % M365, "reader_plugin: " + value)
    assert guard_run(ORDINARY, str(gw)).rc == 0
    assert guard_run(_mcp(M365 + "read_resource", uri="teams:///x"), str(gw)).rc == 0


def _skill(name):
    """A wiki skill's frontmatter and body."""
    fm, body = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)
    return fm, body


def _part(text, title):
    return text.split("\n## %s\n" % title, 1)[1].split("\n## ", 1)[0]


def _step(text, n):
    """Numbered step n of a section, up to the next step."""
    return re.split(r"\n%d\. " % (n + 1), re.split(r"(?:^|\n)%d\. " % n, text, maxsplit=1)[1], maxsplit=1)[0]


@pytest.mark.checks("ingest/reader-plugin-every-ingest")
def test_ingest_loads_notes_every_ingest():
    """For an instance with reader_plugin, every ingest (not only Check)
    loads the notes and runs reader-check before List new, and stops that
    source unless it prints reader ok; Ingest all and Unattended count that
    as a failing source. Neutral: no type or reader named; no renumbering
    (step 7 of Before you start is referred to)."""
    fm, body = _skill("ingest")
    assert not NAMED.search(body), NAMED.search(body)
    reading = _part(body, "Reading the material")
    assert re.findall(r"^(\d+)\. ", reading, re.M) == ["1", "2", "3", "4", "5"]
    step1 = _step(reading, 1)
    assert step1.startswith("If the instance file has `reader_plugin` (as `show` printed it), before listing: "
                            + LOAD + ", at every ingest, even when **Check** just ran. If the skill can't load, stop and "
                            "show the user " + NOT_LOADED + "; unless `reader-check` prints `reader ok`, stop and "
                            "show the user its output."), step1
    assert "Skill tool's answer" not in body
    assert step1.index("reader-check") < step1.index("**List new**")
    fail = "the reader plugin's notes not loading or `reader-check` not printing `reader ok` (**Reading the material** step 1)"
    assert fail in _step(_part(body, "Ingest all"), 5)
    assert fail in _step(_part(body, "Unattended"), 4)
    assert "Skill(" not in fm


@pytest.mark.checks("audit/reader-plugin-notes")
def test_audit_hands_over_notes():
    """Audit loads the notes and runs reader-check for an instance with
    reader_plugin, and hands the notes' Resolve citation, Fetch and Caveats
    to the subagent with the contract's (they carry the rule that a tool
    which reads more than the source is called only on its own items)."""
    fm, body = _skill("audit")
    assert not NAMED.search(body), NAMED.search(body)
    own = _part(body, "3. Verify the claims").split("**A source of this wiki**", 1)[1].split("**Local file**", 1)[0]
    load = ("If the instance has `reader_plugin` (as `show` printed it), " + LOAD
            + "; unless it prints `reader ok`, mark the claims `source-missing` with its output, and don't "
            "read that source or dispatch a subagent for it; the same with " + NOT_LOADED + " if the skill "
            "can't load.")
    assert load in own, own
    hand = own.index("Give the subagent the contract's **Resolve citation**, **Fetch** and **Caveats** sections verbatim")
    assert own.index(load) < hand
    assert ("and for such an instance the notes' `## Resolve citation`, `## Fetch` and `## Caveats` sections "
            "verbatim with them") in own[hand:]
    assert "a tool that reads more than this source is called only on the instance's own items" in own
    assert "Skill tool's answer" not in body
    assert "Whoever reads the source, you or a subagent, follows the notes' sections with the contract's." in own
    assert "Skill(" not in fm


@pytest.mark.checks("clarify/reader-plugin-notes")
def test_clarify_reads_notes():
    """Clarify's re-read of a source (step 1, also used for a suspicious
    item) loads the notes and runs reader-check for an instance with
    reader_plugin, and reads the notes' Resolve citation with the contract's."""
    fm, body = _skill("clarify")
    assert not NAMED.search(body), NAMED.search(body)
    step1 = _step(_part(body, "Each question, oldest first"), 1)
    load = ("If the instance has `reader_plugin` (as `show` printed it), first " + LOAD
            + "; if the skill can't load, show the user " + NOT_LOADED + "; unless `reader-check` prints "
            "`reader ok`, show the user its output. Either way, don't read the source.")
    assert load in step1, step1
    assert step1.index("**Resolve citation**") < step1.index(load)
    assert "Then read the notes' `## Resolve citation` alongside the contract's, and follow both." in step1
    assert "Skill tool's answer" not in body
    assert "as in step 1" in _step(_part(body, "Each question, oldest first"), 3)
    assert "Skill(" not in fm


@pytest.mark.checks("reader-plugin/notes-drop-rule")
def test_notes_resolve_citation_drop_rule():
    """The notes' Resolve citation defines the drop rule it uses, since audit's
    subagent gets neither the contract's intro nor the notes' List new."""
    text = (READER / "skills" / "ms-teams" / "SKILL.md").read_text(encoding="utf-8")
    sec = _part(text, "Resolve citation")
    assert ("The drop rule: keep only results whose chat URI (`chatUri`) is one of the instance's listed chats or channels, "
            "and for files only those under a listed folder's `driveId` and path; drop every other result "
            "unread.") in sec, sec
    assert sec.index("The drop rule:") < sec.index("under the drop rule")
