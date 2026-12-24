"""How the skills read a source's contract (issues #165, #228): `sources show`
ends with the contract's section names, not its body, so the ingest, audit
and clarify skills read the sections a step needs with
`sources contract <type> --section <name>`, research reads its contract in
full, and no skill, contract or doc still says `show` prints the contract. Text checks
only; the CLI's behaviour is tested in test_sources.py."""

from __future__ import annotations

import re

import pytest

from conftest import TESTS

REPO = TESTS.parent
SKILLS = REPO / "plugins" / "wiki" / "skills"
BY_SECTION = "`{wiki} sources contract <type> --section"
IN_FULL = "`{wiki} sources contract <type>`"

# Wordings that say `show` prints the contract.
OLD = [re.compile(p) for p in (
    r"sources show[^.]*prints the contract",
    r"prints the instance and its contract",
    r"`sources show` prints the contract",
    r"sources show <key>`[^.]*(prints|and) (the|its) contract",
    r"and the type's contract \(`SOURCE\.md`\)",
    # Looser: show, then within the sentence a verb with the contract as
    # its object ("prints the whole contract"; not "a read of the contract").
    r"(sources )?show`?(?:[^\n,;.]|\.md\b){0,80}\b(prints|gives|read)(?: (?!of\b)[a-z]+){0,3} contract\b",
)]

# The wordings from before the change, each of which must be caught.
OLD_TEXT = [
    # research/SKILL.md, setup step 2
    "2. Run `{wiki} sources show <key>`. It prints the instance and its contract. If it refuses, "
    "or the contract isn't `mode: research`, stop and tell the user",
    # ingest/SKILL.md, step 3
    "run `{wiki} sources show <key>`. It prints the instance file (parameters, agreed state fields) "
    "and the type's contract (`SOURCE.md`).",
    # clarify/SKILL.md, step 1
    "(`{wiki} sources show <key>` prints the contract; for an `access: tools` source",
    # .claude/skills/new-source-type/SKILL.md
    "the guard allows exactly the wrappers `scripts:` lists, and `sources show` prints the contract as written",
    # Other ways to say it
    "`show` prints the contract.",
    "`{wiki} sources show <key>` (see `SOURCE.md`) prints the contract.",
    "`{wiki} sources show <key>` prints the whole contract.",
    "`{wiki} sources show <key>` gives the contract too.",
    "run `{wiki} sources show <key>` and read the contract it prints.",
]
OLD_IDS = ["research", "ingest", "clarify", "new-source-type", "show-prints", "see-source-md", "whole", "gives", "read-it-prints"]

# The type's own sections, as the skills that read by section define them.
OWN = ("plus `--section <name>` for each of the type's own sections (any `show` lists other than `top` and "
       "the standard **Bind**, **Check**, **List new**, **Fetch**, **Mark ingested**, **Cite**, "
       "**Resolve citation**, **Caveats** and **Research**)")
NEEDS = {
    "ingest": [BY_SECTION, OWN, "--section 'List new' --section Fetch --section 'Mark ingested' --section Cite`",
               "--section Bind`", "if `show` lists **Bind**", "**Pointers.**"],
    "audit": [BY_SECTION, OWN, "--section 'Resolve citation'", "--section Caveats", "--section Bind`", "if `show` lists it"],
    "clarify": [BY_SECTION, OWN, "--section 'Resolve citation'", "--section Caveats", "--section Bind`", "if `show` lists it"],
}


def _docs():
    files = sorted((REPO / "plugins").rglob("*.md")) + sorted((REPO / ".claude" / "skills").rglob("*.md"))
    plans = REPO / "docs" / "plans"
    files += [p for p in sorted((REPO / "docs").rglob("*.md")) if plans not in p.parents]
    return files + [REPO / "README.md"]


def _old_wording(text):
    return [m.group(0) for r in OLD for m in r.finditer(text)]


@pytest.mark.parametrize("text", OLD_TEXT, ids=["skill-contract-reads/old-" + n for n in OLD_IDS])
def test_old_wording_is_caught(text):
    assert _old_wording(text)


@pytest.mark.parametrize("skill", sorted(NEEDS), ids=lambda s: "skill-contract-reads/by-section-" + s)
def test_reads_by_section(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert [n for n in NEEDS[skill] if n not in text] == []


@pytest.mark.parametrize("skill", ["research", "bind-reader", "add-source"],
                         ids=lambda s: "skill-contract-reads/in-full-" + s)
def test_reads_in_full(skill):
    assert IN_FULL in (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.checks("skill-contract-reads/no-show-prints-contract")
def test_no_doc_says_show_prints_the_contract():
    files = _docs()
    assert SKILLS / "ingest" / "SKILL.md" in files
    found = {}
    for p in files:
        hits = _old_wording(p.read_text(encoding="utf-8"))
        if hits:
            found[p.relative_to(REPO).as_posix()] = hits
    assert not found


@pytest.mark.checks("skill-contract-reads/roadmap-item-gone")
def test_roadmap_item_gone():
    text = (REPO / "docs" / "roadmap.md").read_text(encoding="utf-8")
    assert "#165" not in text and "#228" not in text


# A sync-log history row goes in as the table's last row (issue #338): the
# skills that tell a session to add one say so, and ingest's State rule says
# why (`/wiki:save` merges the table by itself only oldest first).
ROW_SKILLS = ["ingest", "research", "add-source"]


@pytest.mark.parametrize("skill", ROW_SKILLS)
def test_history_row_is_last(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "as the table's last row" in text


def test_ingest_state_says_oldest_first():
    text = (SKILLS / "ingest" / "SKILL.md").read_text(encoding="utf-8")
    assert "below every other row (oldest first" in text
