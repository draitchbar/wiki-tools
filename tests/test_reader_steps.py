"""The core skills' reader plugin steps (docs/plans/teams-reader-plugin.md,
Build, 3a and T4): `sources.sh show` checks the reader plugin at every use,
so no skill calls reader-check but /wiki:bind-reader; /wiki:ingest loads the
notes in one named step, Reader plugin, before Check, and List new lists
with the notes' paging and limits, not Check's test calls; audit and clarify
handle a show refusal and load the notes themselves. The skills stay
neutral: no type, reader or reader plugin named."""

import re

import pytest

from conftest import PLUGIN

SKILLS = PLUGIN / "skills"
SOURCES = PLUGIN / "sources"
# A core skill names no type, server or reader (docs/adr.md, 2).
NAMED = re.compile(r"teams|outlook|Microsoft", re.I)
# The neutral load of a reader plugin's notes, the same in ingest, audit and clarify.
LOAD = "load `<reader_plugin>:<type>` with the Skill tool"
# The message when the notes skill can't load, the same at every load.
NOT_LOADED = "\"the reader plugin this instance names isn't loaded; see `reader_plugin`\""
REFUSAL = "`sources: reader plugin:`"
RULE = ("Check's test calls are not the listing: **List new** lists with the paging and limits the reader "
        "plugin's notes give, even for an item Check just listed.")


def _skill(name):
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    assert m, name
    return m.group(1), m.group(2)


def _part(text, title):
    return text.split("\n## %s\n" % title, 1)[1].split("\n## ", 1)[0]


def _step(text, n):
    """Numbered step n of a section, up to the next step."""
    return re.split(r"\n%d\. " % (n + 1), re.split(r"(?:^|\n)%d\. " % n, text, maxsplit=1)[1], maxsplit=1)[0]


def _tools(fm):
    return re.findall(r"^  - (.*)$", fm.split("allowed-tools:", 1)[1], re.M) if "allowed-tools:" in fm else []


@pytest.mark.checks("reader-steps/ingest-one-load")
def test_ingest_loads_notes_once():
    """/wiki:ingest loads the notes in exactly one step, Reader plugin, in
    Before you start, right after show and before the Check step; it stops
    the source when they can't load, and never runs reader-check (show
    did)."""
    _, body = _skill("ingest")
    before = _part(body, "Before you start")
    assert re.findall(r"^(\d+)\. ", before, re.M) == [str(n) for n in range(1, 9)]
    assert "sources.sh show <key>" in _step(before, 3)
    step = _step(before, 4)
    assert step.startswith("**Reader plugin.** If the instance has `reader_plugin`"), step
    assert LOAD + " now, once for this source (already loaded is fine)" in step
    assert "If it can't be loaded, stop this source and show the user " + NOT_LOADED in step
    assert "**Check the source**" in _step(before, 7)
    assert body.count("with the Skill tool") == 2, "the load, and show's Reader notes line it quotes"
    assert body.count(LOAD) == 1 and body.index(LOAD) > body.index(step[:40])
    assert "reader-check" not in body


@pytest.mark.checks("reader-steps/ingest-show-refusal")
def test_ingest_show_refusal():
    """A reader plugin that doesn't fit is a show refusal: step 3 stops the
    source; Ingest all and Unattended count both failures, the refusal and
    the notes not loading, as a failing source."""
    _, body = _skill("ingest")
    assert REFUSAL.rstrip("`") in _step(_part(body, "Before you start"), 3)
    for part, n in (("Ingest all", 5), ("Unattended", 4)):
        step = _step(_part(body, part), n)
        assert "`show`" in step and "starting `sources: reader plugin:`" in step, part
        assert "the reader plugin's notes not loading (**Before you start** step 4)" in step, part
    assert "a reader plugin that doesn't fit" in _step(_part(body, "Ingest all"), 2)
    # The steps after the new one keep their references.
    assert "Questions (step 8)" in _step(_part(body, "Ingest all"), 3)
    assert "an unclear fact (step 8)" in _step(_part(body, "Unattended"), 6)
    assert "When something in the material is unclear" in _step(_part(body, "Before you start"), 8)


@pytest.mark.checks("reader-steps/ingest-listing-rule")
def test_ingest_reading_points_to_notes():
    """Reading the material step 1 follows the notes where the contract
    points to them, loads nothing itself, and says Check's test calls are
    not the listing, before List new."""
    _, body = _skill("ingest")
    reading = _part(body, "Reading the material")
    assert re.findall(r"^(\d+)\. ", reading, re.M) == ["1", "2", "3", "4", "5"]
    step1 = _step(reading, 1)
    assert step1.startswith("For an instance with `reader_plugin`, follow the reader plugin's notes where the "
                            "contract points to them (loaded at **Before you start** step 4; don't load them "
                            "again). " + RULE + " Then **List new** items as the contract says"), step1
    assert "Skill tool" not in reading and "reader-check" not in reading


@pytest.mark.checks("reader-steps/contract-check-points-to-step")
def test_contract_check_points_to_step():
    """A contract with reader_plugin: required points its Check to the
    ingest's Reader plugin step and to show's check, and loads nothing."""
    found = 0
    for p in sorted(SOURCES.glob("*/SOURCE.md")):
        text = p.read_text(encoding="utf-8")
        if not re.search(r"^reader_plugin: required$", text, re.M):
            continue
        found += 1
        check = text.split("\n## Check\n", 1)[1].split("\n## ", 1)[0]
        assert "the ingest's **Reader plugin** step has loaded its notes skill" in check, p
        assert "`show` has checked the reader plugin" in check, p
        assert "don't load them or check the plugin again here" in check, p
        assert "Skill tool" not in text and "reader-check" not in text, p
    assert found


@pytest.mark.checks("reader-steps/audit")
def test_audit_show_refusal_and_notes():
    """Audit marks the claims of a source whose show refuses source-missing
    with the message, loads the notes for an instance with reader_plugin,
    and hands the notes' Resolve citation, Fetch and Caveats to the subagent
    with the contract's (they carry the rule that a tool which reads more
    than the source is called only on its own items). No reader-check."""
    fm, body = _skill("audit")
    assert not NAMED.search(body), NAMED.search(body)
    own = _part(body, "3. Verify the claims").split("**A source of this wiki**", 1)[1].split("**Local file**", 1)[0]
    refused = ("If `show` refuses (for an instance whose reader plugin doesn't fit, after its usual output, with a "
               "message starting " + REFUSAL + "), mark the claims `source-missing` with its message, and don't "
               "read that source or dispatch a subagent for it.")
    assert refused in own, own
    load = ("If the instance has `reader_plugin` (as `show` printed it), " + LOAD + " (already loaded is fine); "
            "if it can't be loaded, mark the claims `source-missing` with " + NOT_LOADED + " the same way.")
    assert load in own, own
    hand = own.index("Give the subagent the contract's **Resolve citation**, **Fetch** and **Caveats** sections verbatim")
    assert own.index("sources.sh show <key>") < own.index(refused) < own.index(load) < hand
    assert ("and for such an instance the notes' `## Resolve citation`, `## Fetch` and `## Caveats` sections "
            "verbatim with them") in own[hand:]
    assert "a tool that reads more than this source is called only on the instance's own items" in own
    assert "Whoever reads the source, you or a subagent, follows the notes' sections with the contract's." in own
    assert "reader-check" not in body
    assert not [t for t in _tools(fm) if t.startswith("Skill(")]


@pytest.mark.checks("reader-steps/clarify")
def test_clarify_show_refusal_and_notes():
    """Clarify's re-read of a source (step 1, also used for a suspicious
    item) shows a show refusal and reads nothing, loads the notes for an
    instance with reader_plugin, and reads the notes' Resolve citation with
    the contract's. No reader-check."""
    fm, body = _skill("clarify")
    assert not NAMED.search(body), NAMED.search(body)
    step1 = _step(_part(body, "Each question, oldest first"), 1)
    refused = ("If `show` refuses (for an instance whose reader plugin doesn't fit, after its usual output, with a "
               "message starting " + REFUSAL + "), show the user its message and don't read the source.")
    assert refused in step1, step1
    load = ("If the instance has `reader_plugin` (as `show` printed it), first " + LOAD + " (already loaded is "
            "fine); if it can't be loaded, show the user " + NOT_LOADED + " and don't read the source.")
    assert load in step1, step1
    assert step1.index("**Resolve citation**") < step1.index(refused) < step1.index(load)
    assert "Then read the notes' `## Resolve citation` alongside the contract's, and follow both." in step1
    assert "as in step 1" in _step(_part(body, "Each question, oldest first"), 3)
    assert "reader-check" not in body
    assert not [t for t in _tools(fm) if t.startswith("Skill(")]


@pytest.mark.checks("reader-steps/bind-reader-rebinds")
def test_bind_reader_goes_on_after_refusal():
    """/wiki:bind-reader goes on after a show refusal starting `sources:
    reader plugin:` (so a wrong reader_plugin can be fixed by a rebind),
    stops on any other, and always checks with reader-check --reader."""
    _, body = _skill("bind-reader")
    one = body.split("\n## 1. ", 1)[1].split("\n## 2. ", 1)[0]
    assert ("If it refuses with a message starting " + REFUSAL + " (the reader plugin the instance names isn't "
            "installed, is another plugin, doesn't serve the type or was written for another version of the wiki "
            "plugin), don't stop: keep its output above the message") in one, one
    assert "Any other refusal: stop and show the user the message." in one
    call = "`bash ${CLAUDE_PLUGIN_ROOT}/scripts/sources.sh reader-check $ARGUMENTS --reader <plugin>`"
    assert call in one and "whether the instance names it already or not" in one
    assert body.count("reader-check $ARGUMENTS") == 1
    assert "It replaces a `reader_plugin` line that names another plugin." in body


@pytest.mark.checks("reader-steps/neutral")
@pytest.mark.parametrize("name", ["ingest", "audit", "clarify", "bind-reader", "add-source"])
def test_skills_neutral(name):
    """The skills with reader plugin steps name no reader plugin, and no
    type's reader (add-source names types in its examples)."""
    fm, body = _skill(name)
    assert "teams-reader" not in fm + body
    if name != "add-source":
        assert not NAMED.search(body), NAMED.search(body)


@pytest.mark.checks("reader-steps/no-skill-rule")
def test_no_skill_rule():
    """Loading a reader plugin's notes needs no Skill(...) rule: no core
    skill pre-allows the Skill tool."""
    skills = sorted(SKILLS.glob("*/SKILL.md"))
    assert len(skills) > 10
    for p in skills:
        fm, _ = _skill(p.parent.name)
        assert not [t for t in _tools(fm) if t.startswith("Skill(")], p
