"""The teams-reader prototype (spike check 2, docs/plans/teams-reader-plugin.md):
its manifest, its plugin.json dependency on wiki, the marketplace listing
both, and the guard ignoring an instance's reader_plugin. Validation of
reader_plugin is in test_reader_binding.py; the one-way dependency and
prose-only checks are in test_source_neutral.py."""

import json

import pytest

import contract
from conftest import TESTS, copytree, posix, write

REPO = TESTS.parent
READER = REPO / "plugins" / "teams-reader"
WIKI = REPO / "plugins" / "wiki"
M365 = "mcp__claude_ai_Microsoft_365__"
ORDINARY = (TESTS / "fixtures" / "guard" / "pass-ordinary-bash.json").read_text()


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.checks("reader-plugin/manifest-dependencies")
def test_plugin_json():
    """teams-reader depends on wiki from this marketplace, with no version
    range; neither plugin has a version (no semver for wiki)."""
    p = _json(READER / ".claude-plugin" / "plugin.json")
    assert p["name"] == "teams-reader" and p["description"]
    assert p["author"] == {"name": "draitchbar"}
    assert p["dependencies"] == [{"name": "wiki", "marketplace": "wiki-tools"}]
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
    check and its stop message, at the start of its Reader step (which
    test_bind_reader requires to be step 1)."""
    text = (WIKI / "sources" / "ms-teams" / "SOURCE.md").read_text(encoding="utf-8")
    check = text.split("\n## Check\n", 1)[1].split("\n## ", 1)[0]
    first = check.split("\n", 1)[0]
    assert first.startswith("1. **Reader.** If the instance has `reader_plugin`, load that plugin's notes skill")
    assert "`<reader_plugin>:ms-teams`" in first
    assert "\"the reader plugin this instance names isn't loaded; see `reader_plugin`\"" in first
    assert "go on with the other sources" in first


def _inst(wiki, key, typ, *lines):
    write(wiki / ".claude/sources/instances" / (key + ".md"),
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
