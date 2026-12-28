"""The data-model procedure (skills/init/data-model.md) and the skills and
schema text around it: its example is a valid model, every plugin file the
prose sends an agent to exists, no text names what isn't shipped, and a
model changes only with a user who answers."""

from __future__ import annotations

import json
import re

import merge_rules
import ontology
import ontology_rules
import pytest
import sync_status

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
        "Format", "Drafting", "Drawing", "Derive", "Change procedure", "Review"]


@pytest.mark.checks("data-model/drawing")
def test_drawing():
    """Every plan of the data model shows its picture too, and drawing it is
    all that is written before the go."""
    drawing = _section(DATA_MODEL, "Drawing")
    for said in ("`{wiki} ontology graph --draft`", "`~/.cache/wiki-sources/<wiki>/_ontology/draft.md`",
                 "Ask whether you may run `git init`", "On a no, skip the drawing", "never instead of it",
                 "With nobody to answer, skip it", "a go counts without it",
                 "After a change to the types, fields or relations", "say so and go on with the text"):
        assert said in drawing, said
    assert "its picture (**Drawing**)" in _section(DATA_MODEL, "Derive")
    for heading in ("Change procedure", "Review"):
        assert "when **Drawing** calls for it, the new model's picture" in _section(DATA_MODEL, heading), heading
    assert "but **Drawing**'s draft and picture" in _section(DATA_MODEL, "Review")
    assert "but **Drawing**'s draft and picture" in _section(INIT, "Review mode")
    assert "the draft and picture of **Drawing**" in _section(INIT, "Check mode")
    assert "no `ontology.md` and no picture" in _text(INIT)
    assert "**Drawing**" in _section(INIT, "5. The plan (show it all, then wait for go)")
    rules = _text(INIT).split("## 0.")[0]
    assert ("**Drawing**): its draft, in the cache outside the wiki; the picture, which the command puts in "
            "`.git/`; and `git init` when the user agrees to it.") in rules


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
    """A new wiki gets an `ontology.md`, waits with one, or goes without. The
    line init writes after a "no", there and in check mode, is the one check
    mode looks for."""
    grill, check = _section(INIT, "2. Grill"), _section(INIT, "Check mode")
    assert "First settle whether the wiki gets an `ontology.md`" in grill
    assert "not by page types you picture yourself" in grill
    assert "gets an `ontology.md`: yes, later or no" in grill
    answers = [grill.index(s) for s in ("- **No** for a small subject", "- **Yes** when ingests will run unattended",
                                        "- **Later** for every other wiki")]
    assert answers == sorted(answers)
    asked = grill.index("If the user hasn't said, ask first, as one question: will ingests run unattended from the start, "
                        "and is there a similar wiki whose `ontology.md` works well?")
    assert asked < answers[0]
    assert "(ask the user for that `ontology.md` and draft from it)" in grill
    without = grill.split("### Without an `ontology.md`\n")[1]
    note = "No `ontology.md`, by choice"
    written = f"{note} (YYYY-MM-DD): `/wiki:init` doesn't offer one again; `/wiki:init review` does."
    assert ("only when the answer was no (a recommended no accepted in a non-interactive run counts), "
            f'as its last line, "{written}"') in without
    assert written in check
    assert f'says "{note}"**: don\'t offer one' in check
    assert '(a "No `ontology.md`, by choice" or "No `ontology.md` yet" line goes)' in _section(DATA_MODEL, "Derive")


def _notes(text):
    """The CLAUDE.md notes the text quotes, as init writes them at 43 pages."""
    return [q.replace("YYYY-MM-DD", "2026-01-02").replace("N pages", "43 pages")
            for q in re.findall(r'"(No `ontology\.md`[^"]*\(YYYY-MM-DD[^"]*)"', text)]


@pytest.mark.checks("data-model/notes-parse")
def test_notes_parse():
    """The two notes check mode writes are the ones the session start reads,
    and a new wiki's plan has the same two."""
    notes = _notes(_section(INIT, "Check mode"))
    assert [sync_status.offer_from(n, False) for n in notes] == [86, None]
    assert sorted(_notes(_section(INIT, "2. Grill"))) == sorted(notes)
    for section in ("2. Grill", "Check mode"):
        assert "exactly as quoted, in English and without markup, whatever the wiki's language" in _section(INIT, section)


@pytest.mark.checks("data-model/offer-thresholds")
def test_offer_thresholds():
    """Init names the page counts of the session start's offer."""
    grill, check = _section(INIT, "2. Grill"), _section(INIT, "Check mode")
    ingested, anyway = sync_status.OFFER_INGESTED, sync_status.OFFER_ANYWAY
    assert f"from {ingested} pages when every source has had its first ingest, from {anyway} regardless" in grill
    assert (f"at least {anyway} of the files become pages, or {ingested} when no source but `raw/` and research "
            "sources is planned") in grill
    assert f"in adopt mode, when {ingested} or more files become pages" in grill
    assert f"Below {ingested}, don't ask" in check
    assert f"From {ingested}, offer once" in check


@pytest.mark.checks("data-model/review-offers-always")
def test_review_offers_always():
    """Review mode asks where check mode wouldn't: a small wiki, a declined one."""
    review = _section(INIT, "Review mode")
    assert ("with **Check mode** step 4's question and answers, whatever the number of pages, also when CLAUDE.md "
            "says the wiki has none by choice") in review


@pytest.mark.checks("data-model/procedure-order")
def test_procedure_order():
    """Migrate refuses changed pages, so it runs before the edits by hand;
    the commit names no paths, so a moved page's old one leaves with it."""
    text = _section(DATA_MODEL, "Change procedure")
    steps = [text.index(s) for s in ("**Edit `ontology.md`", "**Migrate, before any page is edited by hand.**",
                                     "**Then the edits by hand:**", "**Check:**", "**Log:**", "**Commit.**")]
    assert steps == sorted(steps)
    assert '`git commit -m "Schema: ontology v<N>: <summary>"` **without paths**' in text


@pytest.mark.checks("data-model/go-after-the-plan")
def test_go_after_the_plan():
    """A go given before the whole plan was shown doesn't count, in init and
    in the plans of the data-model file, which other skills read alone."""
    init = _text(INIT).split("## 0.")[0]
    assert "A go counts only once the whole plan has been shown to the user in this conversation" in init
    assert "**Hard rules**" in _section(INIT, "5. The plan (show it all, then wait for go)").split('Ask: "Go?"')[1]
    model = _text(DATA_MODEL).split("## Format")[0]
    assert "**Derive**, the **Change procedure** and **Review**" in model
    assert "only once everything the step lists has been shown to the user in this conversation" in model
    for text in (init, model):
        assert "in full, not as a summary or a file path" in text
        assert "by showing the plan and asking again" in text
        assert "show the changed part again" in text


@pytest.mark.checks("data-model/questions-as-a-list")
def test_questions_as_a_list():
    """The competency questions are shown whole before any is settled."""
    for text in (_section(INIT, "2. Grill"), _section(DATA_MODEL, "Drafting")):
        assert "then settle it all together or one by one, as the user prefers" in text
    assert "The questions (**Drafting**, 1)" in _section(DATA_MODEL, "Derive")


@pytest.mark.checks("data-model/derive-reviewer")
def test_derive_reviewer():
    """A derived draft is reviewed before its plan is shown, for filters that
    miss pages too; the note about one is no problem of the draft."""
    derive = _section(DATA_MODEL, "Derive")
    steps = [derive.index(s) for s in ("**Draft** version 1", "**Reviewer:** one subagent", "**Plan,** shown in full",
                                       "On the yes to this plan")]
    assert steps == sorted(steps)
    assert "filters that miss pages (**Drafting**, 1)" in derive
    assert "leaves out every page without it" in _section(DATA_MODEL, "Drafting")
    assert "A `Note:` line about a question's filter is not one" in _section(DATA_MODEL, "Drawing")


@pytest.mark.checks("data-model/related-or-relation")
def test_related_or_relation():
    """A link is in a relation or in `related`, never both, on one page."""
    assert "its entry in `related` of the same page goes" in _section(DATA_MODEL, "Format")
    assert "The target page's own `related` entry back stays" in _section(DATA_MODEL, "Format")
    assert "`related` entries that are now in a relation of the same page" in _section(DATA_MODEL, "Change procedure")


@pytest.mark.checks("data-model/lookups-first")
def test_lookups_first():
    """Research looks names up also for pages the agent knows, and the query
    workflow says which questions start with `query` and which with a search."""
    setup = " ".join(_section(PLUGIN / "skills" / "research" / "SKILL.md", "1. Setup").split())
    assert "also when you already know the relevant pages" in setup
    assert "note in `plan.md` what they returned" in setup
    query = _section(PLUGIN / "schema" / "wiki-layout.md", "Query workflow")
    assert "A question naming a thing, type or field value starts with `{wiki} query`, not Grep" in query
    assert "A free-text subject: Grep `wiki/`, then `--page` the names found." in query


@pytest.mark.checks("data-model/history-table")
def test_history_table():
    """The sync-log table init writes is one a save can merge."""
    plan = _section(INIT, "5. The plan (show it all, then wait for go)")
    m = re.search(r"`## History` table with the header `(.*?)` and the row `(.*?)`", plan)
    assert m
    row = m.group(2).replace("YYYY-MM-DD", "2026-01-02")
    side = merge_rules.side_info(f"{m.group(1)}\n|---|---|---|\n{row}\n")
    assert side.ok
    assert side.newest == {"init": "2026-01-02"}


@pytest.mark.checks("data-model/key-named-as-a-type")
def test_key_named_as_a_type():
    """What **Names** says of a key with a type's name: it can be neither a
    field nor a deprecated name while the type has it."""
    assert "can't be in `deprecated` while the type has it" in _section(DATA_MODEL, "Format")
    block = re.search(r"^```json\n(.*?)^```", _text(DATA_MODEL), re.MULTILINE | re.DOTALL)
    assert block
    old = {"kind": "field", "replaced_by": "role", "since": 1, "reason": "a type has the name"}
    for table, value in (("fields", {"kind": "text"}), ("deprecated", old)):
        data = json.loads(block.group(1))
        data[table]["person"] = value
        assert [p for p in ontology_rules.problems(data) if "'person' is already used by types.person" in p], table
