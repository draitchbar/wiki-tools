"""The teams-reader plugin (docs/adr.md, 21): its
manifest, its plugin.json dependency on wiki, the marketplace listing both,
the ms-teams contract's Check step for a reader plugin, and the guard
ignoring an instance's reader_plugin. Validation of reader_plugin is in
test_reader_binding.py; the one-way dependency and prose-only checks are in
test_source_neutral.py; the notes' parity with a binding in
test_bind_reader.py."""

import json

import pytest

import contract
import install_source
import sources
from conftest import PLUGIN_BASH, TESTS, call_main, copytree, git, posix, write

REPO = TESTS.parent
READER = REPO / "plugins" / "teams-reader"
WIKI = REPO / "plugins" / "wiki"
STD = WIKI / "sources"
M365 = "mcp__claude_ai_Microsoft_365__"
INST = ".claude/sources/instances"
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


@pytest.mark.checks("reader-plugin/interface-matches")
def test_reader_md_matches():
    """The repo's reader plugin is written for the interface its type's
    contract expects, and serves a type that requires a reader plugin."""
    r = posix(READER / "READER.md")
    c = posix(STD / contract.field(r, "serves") / "SOURCE.md")
    assert contract.field(c, "reader_plugin") == "required"
    assert contract.field(r, "interface") == contract.field(c, "reader_interface") != ""


NOTES_SECTIONS = "`## Bind`, `## List new`, `## Fetch`, `## Resolve citation` and `## Caveats`"


@pytest.mark.checks("reader-plugin/sections-in-interface")
def test_sections_in_interface():
    """The notes' section names are part of the reader interface, written
    down in READER.md and in the contract: renaming one raises interface.
    They are exactly the notes' sections."""
    notes = (READER / "skills" / "ms-teams" / "SKILL.md").read_text(encoding="utf-8")
    names = [ln[3:] for ln in notes.split("\n") if ln.startswith("## ")]
    assert NOTES_SECTIONS == ", ".join("`## %s`" % n for n in names[:-1]) + " and `## %s`" % names[-1]
    reader = (READER / "READER.md").read_text(encoding="utf-8")
    assert ("The notes' section names, %s, are part of the reader interface" % NOTES_SECTIONS) in reader
    assert "raises `interface` here and `reader_interface` in the `ms-teams` contract" in reader
    cav = _part((STD / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8"), "Caveats")
    assert ("the reader plugin's notes have one section per contract section they serve, %s, and the wiki "
            "plugin names them, so their names are part of the interface" % NOTES_SECTIONS) in cav, cav
    assert "raises `reader_interface` here and `interface` in the reader plugin's `READER.md`" in cav
    assert "teams-reader" not in cav


@pytest.mark.checks("reader-plugin/notes-skill")
def test_notes_skill():
    """The notes skill the ingest's Reader plugin step loads as
    <reader_plugin>:ms-teams (before Check): named after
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
    part of its Reader step (which test_bind_reader requires to be step 1):
    a binding without a reader plugin stops. It neither loads the notes nor
    runs reader-check: `show` has checked the reader plugin and the ingest's
    Reader plugin step has loaded the notes, both before Check. The
    reader-list check follows whether reader_plugin is set or not."""
    text = (STD / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    check = text.split("\n## Check\n", 1)[1].split("\n## ", 1)[0]
    first = check.split("\n", 1)[0]
    plug, sep, rest = first.partition(" Then, whether the instance has `reader_plugin` or not: ")
    assert sep, first
    without, sep, plug = plug.partition(" For an instance with `reader_plugin`, ")
    assert sep, first
    assert without == ("1. **Reader.** First, if `show` printed that this instance is bound without a reader plugin "
                       "(a **Check needed** line naming `reader_plugin: required`), stop the ingest and show the "
                       "user that line.")
    assert plug == ("`show` has checked the reader plugin before Check (it refuses one that isn't installed beside "
                    "this wiki plugin, isn't the one this instance names, doesn't serve this type, or was written "
                    "for another version of the wiki plugin), and the ingest's **Reader plugin** step has loaded "
                    "its notes skill, `<reader_plugin>:ms-teams`: follow the notes where this contract points to "
                    "them, and don't load them or check the plugin again here."), plug
    # Check loads nothing and runs no reader check of its own (3a).
    assert "reader-check" not in check and "Skill tool" not in check, check
    assert "<root>" not in check and "two levels above" not in check and "--reader" not in check, check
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
        # The repo's own plugins/teams-reader fits: show checks it (3a).
        assert r.rc == 0 and "Source teams: valid" in out, out
        assert "reader plugin: teams-reader ok" in out, out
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
    bound tool still passes. A reader plugin that doesn't fit or isn't
    loaded is `show`'s or the ingest's stop, not the guard's."""
    gw = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    _inst(gw, "x", "ms-teams", "reader:", "  - read file: %sread_resource" % M365, "reader_plugin: " + value)
    assert guard_run(ORDINARY, str(gw)).rc == 0
    assert guard_run(_mcp(M365 + "read_resource", uri="teams:///x"), str(gw)).rc == 0


def _part(text, title):
    return text.split("\n## %s\n" % title, 1)[1].split("\n## ", 1)[0]


@pytest.mark.checks("reader-plugin/notes-drop-rule")
def test_notes_resolve_citation_drop_rule():
    """The notes' Resolve citation defines the drop rule it uses, since audit's
    subagent gets neither the contract's intro nor the notes' List new."""
    text = (READER / "skills" / "ms-teams" / "SKILL.md").read_text(encoding="utf-8")
    sec = _part(text, "Resolve citation")
    assert ("The drop rule: keep only results whose chat URI (`chatUri`) is one of the instance's listed chats or channels "
            "(for a cited chat message, that chat's), and for files only those under a listed folder's `driveId` and path; drop every other result "
            "unread.") in sec, sec
    assert sec.index("The drop rule:") < sec.index("under the drop rule")
