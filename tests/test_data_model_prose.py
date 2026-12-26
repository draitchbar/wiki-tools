"""The data-model procedure (skills/init/data-model.md) and the skills and
schema text around it: its example is a valid model, every plugin file the
prose sends an agent to exists, no text names what isn't shipped, and a
model changes only with a user who answers."""

from __future__ import annotations

import re

import ontology
import pytest

from conftest import TESTS

PLUGIN = TESTS.parent / "plugins" / "wiki"
INIT = PLUGIN / "skills" / "init" / "SKILL.md"
DATA_MODEL = PLUGIN / "skills" / "init" / "data-model.md"
PROSE = sorted([*(PLUGIN / "skills").glob("*/*.md"), *(PLUGIN / "schema").glob("*.md")])
PLUGIN_FILE = re.compile(r"\{plugin\}/((?:skills|schema)/[\w./-]+\.md)")


def _text(path):
    return path.read_text(encoding="utf-8")


def _section(path, heading):
    """The text below `## <heading>`, up to the next `## `."""
    m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", _text(path), re.MULTILINE | re.DOTALL)
    assert m, f"{path.name} has no section {heading}"
    return m.group(1)


@pytest.mark.checks("data-model/example-parses")
def test_example_parses():
    """The file's one ```json block is a model `load` takes, and shows what
    the text explains: a deprecated term and a renamed enum value."""
    model = ontology.parse(_text(DATA_MODEL))
    assert model.deprecated
    assert any(f.replaced_values for f in model.fields.values())


@pytest.mark.checks("data-model/sections")
def test_sections():
    """The names the skills send an agent to."""
    assert re.findall(r"^## (.*)$", _text(DATA_MODEL), re.MULTILINE) == [
        "Format", "Drafting", "Derive", "Change procedure", "Review"]


@pytest.mark.checks("data-model/plugin-files-exist")
def test_plugin_files_exist():
    named = {(path.name, file) for path in PROSE for file in PLUGIN_FILE.findall(_text(path))}
    assert ("wiki-layout.md", "skills/init/data-model.md") in named
    assert [n for n in sorted(named) if not (PLUGIN / n[1]).is_file()] == []


@pytest.mark.checks("data-model/nothing-unshipped")
def test_nothing_unshipped():
    assert [p.name for p in PROSE if re.search(r"drift\s+signal", _text(p), re.IGNORECASE)] == []


@pytest.mark.checks("data-model/needs-a-user")
def test_needs_a_user():
    """Init's non-interactive rule (accept every recommended answer) covers
    neither derive, nor finishing a migration, nor review."""
    rules = " ".join(_text(INIT).split("## 0.")[0].split())
    assert "accept every recommended answer" in rules
    assert "never covers **Derive** and finishing a migration (check mode), nor **Review mode**" in rules
    assert "reports the offer and changes nothing" in rules
    assert "With nobody to answer" in _section(INIT, "Review mode")
    who = _text(DATA_MODEL).split("## Format")[0]
    assert "Only a session with a user who answers" in who
    assert "never edits `ontology.md` and never runs `{wiki} ontology migrate --apply`" in who
    assert "a non-interactive run reports the offer and changes nothing" in who


@pytest.mark.checks("data-model/init-modes")
def test_init_modes():
    """Check mode offers derive, review mode follows the procedure; both
    check the git identity before anything is written."""
    for mode, section in (("Check mode", "Derive"), ("Review mode", "Review")):
        text = _section(INIT, mode)
        assert "`{plugin}/skills/init/data-model.md`" in text, mode
        assert f"follow its **{section}**" in text, mode
        assert "git identity" in text, mode


@pytest.mark.checks("data-model/optional")
def test_optional():
    """A new wiki may go without `ontology.md`. The line init writes then, and
    after a "no" in check mode, is the one check mode looks for."""
    grill, check = _section(INIT, "2. Grill"), _section(INIT, "Check mode")
    assert "First settle whether the wiki gets an `ontology.md`" in grill
    without = grill.split("### Without an `ontology.md`\n")[1]
    note = "No `ontology.md`, by choice"
    written = f"{note} (YYYY-MM-DD): `/wiki:init` doesn't offer one again; `/wiki:init review` does."
    assert written in without
    assert written in check
    assert f'says "{note}"**: don\'t offer one' in check
    assert 'On "not now", change nothing.' in check
    assert note in _section(DATA_MODEL, "Derive")


@pytest.mark.checks("data-model/procedure-order")
def test_procedure_order():
    """Migrate refuses changed pages, so it runs before the edits by hand;
    the commit names no paths, so a moved page's old one leaves with it."""
    text = _section(DATA_MODEL, "Change procedure")
    steps = [text.index(s) for s in ("**Edit `ontology.md`", "**Migrate, before any page is edited by hand.**",
                                     "**Then the edits by hand:**", "**Check:**", "**Log:**", "**Commit.**")]
    assert steps == sorted(steps)
    assert '`git commit -m "Schema: ontology v<N>: <summary>"` **without paths**' in text
