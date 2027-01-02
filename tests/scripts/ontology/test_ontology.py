"""ontology.py and ontology/rules.py: what a well-formed ontology.md is, every
malformed one a list of named problems, the model's lookups, and `ontology
show` on the made-up wiki in tests/ontology-wiki, recorded byte for byte."""

import copy
import dataclasses
import json
import re

import pytest
from wikiplugin.ontology import ontology
from wikiplugin.ontology import rules as ontology_rules
from wikiplugin.ontology.ontology import OntologyError
from wikiplugin.shared import frontmatter, pagelib, sourcelib, wikitext

from conftest import PLUGIN, TESTS, copytree, git, posix, recorded, write

WIKI = TESTS / "ontology-wiki"
RECORDS = TESTS / "fixtures" / "ontology"
TEXT = (WIKI / "ontology.md").read_text(encoding="utf-8")
DATA = json.loads(TEXT.split("```json\n")[1].split("```")[0])
FENCE_LINE = TEXT.split("\n").index("```json") + 1


def _type(folder, required, *optional):
    return {"def": "d", "folder": folder, "required": required, "optional": list(optional)}


# A made-up garden's model with every form of format 2.
GARDEN = {
    "format": 2, "version": 4,
    "fields": {"plant_status": {"kind": "enum", "values": ["sown", "growing", "gone"]},
               "task_status": {"kind": "enum", "values": ["open", "done"], "replaced_values": {"pending": "open"}},
               "season": {"kind": "list", "values": ["spring", "summer", "autumn"], "replaced_values": {"fall": "autumn"}},
               "tools": {"kind": "list"}, "remark": {"kind": "text"}},
    "relations": {"supersedes": {"def": "d", "to": "same", "inverse": "superseded_by"},
                  "applies_to": {"def": "d", "to": ["bed"], "inverse": "ruled_by"}},
    "types": {"plant": _type("plants", ["plant_status"], "season", "remark"),
              "task": _type("tasks", ["task_status", "season"], "tools"),
              "rule": _type("rules", ["applies_to"], "supersedes"),
              "bed": _type("beds", [])},
    "deprecated": {
        "status": {"kind": "field", "replaced_by": {"plant": "plant_status", "task": "task_status"}, "since": 4,
                   "reason": "a plant and a task have different statuses"},
        "state": {"kind": "field", "replaced_by": "status", "since": 2, "reason": "r"},
        "job": {"kind": "type", "replaced_by": "task", "since": 4, "reason": "r"},
        "memo": {"kind": "type", "replaced_by": None, "since": 3, "reason": "r"}},
    "cqs": [
        {"id": "bed-rules", "q": "Which rules hold for the north bed?",
         "query": {"type": "rule", "where": {"applies_to": ["north-bed", "all-beds"]}}},
        {"id": "spring-work", "q": "What needs attention in spring?",
         "query": {"type": ["plant", "task"], "where": {"season": "spring"}}},
        {"id": "unfinished", "q": "What isn't finished?",
         "query": {"type": ["plant", "job"], "where": {"status": ["growing", "pending"]}}},
        {"id": "autumn", "q": "What happens in autumn?", "query": {"where": {"season": ["fall", "summer"]}}},
        {"id": "why", "q": "Why this bed?"}]}


def document(block):
    return "# Ontology\n\n```json\n%s\n```\n" % block


def changed(*edits, of=DATA):
    """The example's data (or of) with edits applied: (path, value) sets the
    value at a dotted path, (path,) removes it."""
    data = copy.deepcopy(of)
    for path, *value in edits:
        *parents, last = [int(p) if p.isdigit() else p for p in path.split(".")]
        at = data
        for p in parents:
            at = at[p]
        if value:
            at[last] = value[0]
        else:
            del at[last]
    return data


def garden(*edits):
    return changed(*edits, of=GARDEN)


def problems(text):
    with pytest.raises(OntologyError) as e:
        ontology.parse(text)
    return list(e.value.problems)


def deprecated(kind="field", by=None, since=3, reason="r"):
    return {"kind": kind, "replaced_by": by, "since": since, "reason": reason}


# --- the text around the JSON --------------------------------------------------

@pytest.mark.parametrize("text,want", [
    pytest.param("# Ontology\n", ["must hold exactly one ```json block, not 0"], id="ontology/no-block"),
    pytest.param(TEXT + "\n```json\n{}\n```\n",
                 ["must hold exactly one ```json block, not 2 (lines %d, %d)" % (FENCE_LINE, TEXT.count("\n") + 2)],
                 id="ontology/two-blocks"),
    pytest.param("```json\n{}\n", ["line 1: the ```json block is not closed"], id="ontology/block-not-closed"),
    pytest.param(TEXT.replace('  "version": 3,', '<<<<<<< HEAD\n  "version": 3,\n=======\n  "version": 4,\n>>>>>>> x'),
                 ["holds a merge conflict; resolve it first"], id="ontology/merge-conflict"),
    pytest.param(document('{\n  "format" 1\n}'), ["line 5, column 12: not JSON: Expecting ':' delimiter"],
                 id="ontology/syntax-line-column"),
    pytest.param(document("").replace("\n", "\r\n"), ["line 4, column 1: not JSON: Expecting value"],
                 id="ontology/empty-block-crlf"),
    pytest.param(TEXT.replace('"version": 3,', '"version": 3, "version": 0,'),
                 ["the key 'version' is in one object twice", "version: must be a whole number of 1 or more, not 0"],
                 id="ontology/duplicate-key"),
    pytest.param(document("[" * 100000), ["the JSON block is nested too deep"], id="ontology/too-deep"),
    pytest.param(document('{"\\ud800": 1}'), ["the JSON block holds half of a surrogate pair (\\ud800 to \\udfff)"],
                 id="ontology/lone-surrogate"),
])
def test_malformed_text(text, want):
    assert problems(text) == want


@pytest.mark.checks("ontology/huge-number")
def test_huge_number():
    [problem] = problems(document('{"format": %s}' % ("9" * 5000)))
    assert problem.startswith("the JSON block can't be read: ")


@pytest.mark.parametrize("text", [
    pytest.param(TEXT, id="ontology/example"),
    pytest.param("\ufeff" + TEXT.replace("\n", "\r\n"), id="ontology/bom-crlf"),
    pytest.param(TEXT + "\n=======\n", id="ontology/lone-separator-line"),
    pytest.param("<<<<<<< a start alone\n" + TEXT, id="ontology/lone-conflict-start"),
    pytest.param("```text\nx\n```\n\n~~~\n```json\n~~~\n" + TEXT, id="ontology/other-blocks"),
    pytest.param(TEXT.replace("```", "````"), id="ontology/longer-fence"),
])
def test_accepted_text(text):
    assert ontology.parse(text) == ontology.validate(DATA)


# --- the format ----------------------------------------------------------------

MALFORMED = [
    ("not-an-object", [], ["the JSON block: must be an object, not []"]),
    ("newer-format", changed(("format", 3), ("types", [])),
     ["format: 3 is newer than this plugin reads (2); update the plugin"]),
    ("format-true", changed(("format", True)), ["format: must be 1 or 2, not true"]),
    ("missing-keys", changed(("version",), ("types.topic.folder",)), ["version: missing", "types.topic.folder: missing"]),
    ("unknown-keys", changed(("typos", 1), ("relations.about.from", [])),
     ["typos: unknown key (known: format, version, fields, relations, types, deprecated, cqs)",
      "relations.about.from: unknown key (known: def, to, inverse)"]),
    ("version-true", changed(("version", True)), ["version: must be a whole number of 1 or more, not true"]),
    ("version-float", changed(("version", 3.0)), ["version: must be a whole number of 1 or more, not 3.0"]),
    ("version-nan", changed(("version", float("nan"))), ["version: must be a whole number of 1 or more, not NaN"]),
    ("version-zero", changed(("version", 0), ("deprecated", {})), ["version: must be a whole number of 1 or more, not 0"]),
    # Wrong types, at every depth.
    ("fields-not-object", changed(("fields", None)), None),
    ("field-number", changed(("fields.role", 1)), ["fields.role: must be an object, not 1"]),
    ("types-list", changed(("types", [])), None),
    ("types-empty", changed(("types", {})), None),
    ("required-item-list", changed(("types.topic.required", [["a"], {}])),
     ['types.topic.required[0]: must be the name of a field or relation, not ["a"]',
      "types.topic.required[1]: must be the name of a field or relation, not {}"]),
    ("required-text", changed(("types.topic.required", "role")), ["types.topic.required: must be a list, not 'role'"]),
    ("inverse-list", changed(("relations.about.inverse", ["x"])), None),
    ("cq-text", changed(("cqs.0", "why")), ["cqs[0]: must be an object, not 'why'"]),
    ("cq-id-list", changed(("cqs.0.id", [])), ["cqs[0].id: must be kebab-case, not []"]),
    # Fields.
    ("field-kind", changed(("fields.role.kind", "number")),
     ["fields.role.kind: must be one of text, date, list, enum, not 'number'"]),
    ("enum-without-values", changed(("fields.status", {"kind": "enum"})),
     ["fields.status.values: missing (an enum lists its values)"]),
    ("enum-no-values", changed(("fields.status", {"kind": "enum", "values": []}), ("cqs.0.query",), ("cqs.1.query",)),
     ["fields.status.values: is empty"]),
    ("enum-value-twice", changed(("fields.status.values", ["open", "open", 1])),
     ["fields.status.values[2]: must be text, not 1", "fields.status.values: 'open' is listed twice"]),
    ("values-on-text", changed(("fields.role.values", ["a"])), ["fields.role.values: only for kind enum"]),
    ("replaced-value-live", changed(("fields.status.replaced_values", {"open": "decided", "new": "gone"})),
     ["fields.status.replaced_values.open: 'open' is still in values",
      "fields.status.replaced_values.new: 'gone' is not in values"]),
    ("replaced-values-list", changed(("fields.status.replaced_values", [])),
     ["fields.status.replaced_values: must be an object, not []"]),
    # Names, one namespace.
    ("key-hyphen", changed(("fields.due-date", {"kind": "date"})),
     ["fields.due-date: a name here must match [a-z][a-z_]*"]),
    ("type-upper", changed(("types.Memo", dict(DATA["types"]["topic"], folder="memos"))),
     ["types.Memo: a name here must match [a-z][a-z0-9_-]*"]),
    ("inverse-digit", changed(("relations.about.inverse", "in2")),
     ["relations.about.inverse: must be a name matching [a-z][a-z_]*, not 'in2'"]),
    ("deprecated-space", changed(("deprecated.due date", deprecated())),
     ["deprecated['due date']: a name here must match [A-Za-z0-9_-]+"]),
    ("builtin-declared", changed(("fields.aliases", {"kind": "list"})),
     ["fields.aliases: the name 'aliases' is already used by a built-in field"]),
    ("builtin-inverse", changed(("relations.about.inverse", "related")),
     ["relations.about.inverse: the name 'related' is already used by a built-in field"]),
    ("builtin-deprecated", changed(("deprecated.type", deprecated())),
     ["deprecated.type: the name 'type' is already used by a built-in field"]),
    ("name-field-and-type", changed(("fields.topic", {"kind": "text"})),
     ["fields.topic: the name 'topic' is already used by types.topic"]),
    ("name-live-and-deprecated", changed(("deprecated.valid_until", deprecated())),
     ["types.offer.optional[0]: 'valid_until' is deprecated; name a live field or relation",
      "deprecated.valid_until: the name 'valid_until' is already used by fields.valid_until"]),
    ("inverse-twice", changed(("relations.works_for.inverse", "offers")),
     ["relations.works_for.inverse: the name 'offers' is already used by relations.offered_by.inverse"]),
    # Relations.
    ("to-unknown", changed(("relations.about.to", ["offer", "event"])),
     ["relations.about.to[1]: 'event' is not a type of this ontology"]),
    ("to-deprecated", changed(("relations.about.to", ["meeting_note"])),
     ["relations.about.to[0]: 'meeting_note' is deprecated; name a live type"]),
    ("to-text", changed(("relations.about.to", "offer")),
     ["relations.about.to: must be a list of types or \"same\", not 'offer'"]),
    ("to-empty", changed(("relations.about.to", [])), ['relations.about.to: must be a list of types or "same", not []']),
    ("supersedes-missing", changed(("relations.supersedes",), ("types.offer.optional", []), ("types.decision.optional", [])),
     ["relations.supersedes: missing (every ontology has it)"]),
    ("supersedes-changed", changed(("relations.supersedes.to", ["offer"]), ("relations.supersedes.inverse", "replaced")),
     ['relations.supersedes.to: must be "same", not ["offer"]',
      "relations.supersedes.inverse: must be \"superseded_by\", not 'replaced'"]),
    # Types.
    ("type-misc", changed(("types.misc", dict(DATA["types"]["topic"], folder="misc"))),
     ["types.misc: a type says what its pages are; no catch-all type"]),
    ("type-same", changed(("types.same", dict(DATA["types"]["topic"], folder="same"))),
     ["types.same: is the word a relation's `to` uses for the page's own type; pick another name"]),
    ("types-sixteen", changed(*(("types.t%d" % i, DATA["types"]["topic"]) for i in range(10))),
     ["types: must hold 1 to 15 types, not 16"]),
    ("def-two-lines", changed(("types.topic.def", "a\nb"), ("types.offer.def", " ")),
     ["types.offer.def: is empty", "types.topic.def: must be one line without control characters"]),
    ("field-listed-twice", changed(("types.meeting.optional", ["held_on", "about"])),
     ["types.meeting: 'held_on' is listed twice"]),
    ("field-builtin", changed(("types.topic.optional", ["aliases"])),
     ["types.topic.optional[0]: 'aliases' is built in, on every type; don't list it"]),
    ("field-is-inverse", changed(("types.topic.optional", ["discussed_in"])),
     ["types.topic.optional[0]: 'discussed_in' is not a field or relation of this ontology"]),
    # Deprecated terms.
    ("deprecated-without-kind", changed(("deprecated.date.kind",)), ["deprecated.date.kind: missing"]),
    ("deprecated-since", changed(("deprecated.date.since", 4)), ["deprecated.date.since: 4 is above the ontology's version 3"]),
    ("deprecated-to-other-kind", changed(("deprecated.date.replaced_by", "meeting")),
     ["deprecated.date.replaced_by: 'meeting' is not a field, live or deprecated"]),
    ("deprecated-to-nothing", changed(("deprecated.date.replaced_by", "gone")),
     ["deprecated.date.replaced_by: 'gone' is not a field, live or deprecated"]),
    ("deprecated-by-list", changed(("deprecated.date.replaced_by", ["held_on"])),
     [('deprecated.date.replaced_by: must be a name, an object from page types to names, or null, '
       'not ["held_on"]')]),
    ("deprecated-cycle", changed(("deprecated.a", deprecated(by="b")), ("deprecated.b", deprecated(by="c")),
                                 ("deprecated.c", deprecated(by="b"))),
     ["deprecated.b.replaced_by: a cycle: b -> c -> b"]),
    ("deprecated-cycle-control", changed(("deprecated.a\nb", deprecated(by="a\nb"))),
     ["deprecated['a\\nb']: a name here must match [A-Za-z0-9_-]+",
      "deprecated['a\\nb'].replaced_by: a cycle: ['a\\nb'] -> ['a\\nb']"]),
    # Competency questions.
    ("cqs-four", changed(("cqs.4",)), ["cqs: must hold 5 to 15 questions (none only at version 1), not 4"]),
    ("cqs-none-later", changed(("cqs", [])), ["cqs: must hold 5 to 15 questions (none only at version 1), not 0"]),
    ("cqs-sixteen", changed(("cqs", [dict(DATA["cqs"][4], id="q-%d" % i) for i in range(16)])),
     ["cqs: must hold 5 to 15 questions (none only at version 1), not 16"]),
    ("cq-id", changed(("cqs.0.id", "Open_decisions"), ("cqs.1.id", "why-chosen")),
     ["cqs[0].id: must be kebab-case, not 'Open_decisions'", "cqs ids: 'why-chosen' is listed twice"]),
    ("query-unknown-term", changed(("cqs.0.query", {"type": "task", "where": {"owner": "x"}, "has": ["offers"]})),
     ["cqs[0].query.type: 'task' is not a type of this ontology",
      "cqs[0].query.where.owner: 'owner' is not a field or relation of this ontology",
      "cqs[0].query.has[0]: 'offers' is not a field or relation of this ontology"]),
    ("query-deprecated-other-kind", changed(("cqs.0.query", {"type": "date", "has": ["meeting_note"]})),
     ["cqs[0].query.type: 'date' is not a type of this ontology",
      "cqs[0].query.has[0]: 'meeting_note' is not a field or relation of this ontology"]),
    ("query-enum-value", changed(("cqs.0.query.where.status", "gone")),
     ["cqs[0].query.where.status: 'gone' is not a value of status"]),
    ("query-where-type", changed(("cqs.0.query.where", {"type": "nosuch"})),
     ["cqs[0].query.where.type: 'nosuch' is not a type of this ontology"]),
    ("query-empty", changed(("cqs.0.query", {})), ["cqs[0].query: names no type, where or has"]),
    ("query-command-line", changed(("cqs.0.query", "--type decision")),
     ["cqs[0].query: must be an object, not '--type decision'"]),
]


def _split(by):
    """The garden with status replaced by it; its questions don't ask for status."""
    return garden(("deprecated.status.replaced_by", by), ("cqs.2.query",))


def _asking(**query):
    return garden(("cqs.0.query", query))


NEEDS_2 = [
    'fields.season.values: a list with fixed values needs "format": 2',
    'deprecated.status.replaced_by: a replacement per type needs "format": 2',
    'cqs[0].query.where.applies_to: any of several values needs "format": 2',
    'cqs[1].query.type: any of several types needs "format": 2',
    'cqs[2].query.type: any of several types needs "format": 2',
    'cqs[2].query.where.status: any of several values needs "format": 2',
    'cqs[3].query.where.season: any of several values needs "format": 2']

MALFORMED_2 = [
    ("new-forms-in-format-1", garden(("format", 1)), NEEDS_2),
    ("new-forms-without-format", garden(("format",)), ["format: missing"]),
    # A replacement per type.
    ("split-empty", _split({}), ["deprecated.status.replaced_by: is empty; write null for a term without a replacement"]),
    ("split-null", _split({"plant": None, "task": "task_status"}),
     [("deprecated.status.replaced_by.plant: must be a name (leave out a type without a replacement), not null")]),
    ("split-list", _split({"plant": ["plant_status"]}),
     [('deprecated.status.replaced_by.plant: must be a name (leave out a type without a replacement), '
       'not ["plant_status"]')]),
    ("split-unknown-type", _split({"tree": "plant_status"}),
     ["deprecated.status.replaced_by.tree: 'tree' is not a type of this ontology"]),
    ("split-field-as-type", _split({"season": "plant_status"}),
     ["deprecated.status.replaced_by.season: 'season' is not a type of this ontology"]),
    ("split-deprecated-type", _split({"job": "task_status"}),
     ["deprecated.status.replaced_by.job: 'job' is deprecated; name a live type"]),
    ("split-unknown-term", _split({"plant": "gone"}),
     ["deprecated.status.replaced_by.plant: 'gone' is not a field, live or deprecated"]),
    ("split-other-kind", _split({"plant": "supersedes"}),
     ["deprecated.status.replaced_by.plant: 'supersedes' is not a field, live or deprecated"]),
    ("split-of-type", garden(("deprecated.memo.replaced_by", {"plant": "task"})),
     ["deprecated.memo.replaced_by: a type has one replacement or null, not one per type"]),
    # Cycles, over names and objects.
    ("cycle-through-object", _split({"plant": "state"}),
     ["deprecated.state.replaced_by: a cycle: state -> status -> state"]),
    ("cycle-to-itself", garden(("deprecated.a", deprecated(by={"plant": "a"}))),
     ["deprecated.a.replaced_by: a cycle: a -> a"]),
    ("cycle-no-type-runs-into", garden(("deprecated.a", deprecated(by={"plant": "b"})),
                                       ("deprecated.b", deprecated(by={"task": "a"}))),
     ["deprecated.a.replaced_by: a cycle: a -> b -> a"]),
    ("cycles-sharing-a-name", garden(("deprecated.b", deprecated(by={"plant": "a", "task": "c"})),
                                     ("deprecated.a", deprecated(by="b")), ("deprecated.c", deprecated(by="b"))),
     ["deprecated.b.replaced_by: a cycle: b -> c -> b", "deprecated.a.replaced_by: a cycle: a -> b -> a"]),
    # Fixed values in a list.
    ("list-no-values", garden(("fields.tools.values", [])), ["fields.tools.values: is empty"]),
    ("list-value-twice", garden(("fields.tools.values", ["rake", "rake"])),
     ["fields.tools.values: 'rake' is listed twice"]),
    ("list-replaced-alone", garden(("fields.tools.replaced_values", {"a": "b"})),
     ["fields.tools.replaced_values: only for a list with values"]),
    ("list-replaced-live", garden(("fields.season.replaced_values", {"spring": "summer", "fall": "winter"}),
                                  ("cqs.3.query",)),
     ["fields.season.replaced_values.spring: 'spring' is still in values",
      "fields.season.replaced_values.fall: 'winter' is not in values"]),
    ("values-on-text", garden(("fields.remark.values", ["a"])),
     ["fields.remark.values: only for kind enum or list"]),
    # Any-of.
    ("any-of-one-type", _asking(type=["rule"]),
     ["cqs[0].query.type: a list here holds two or more types; write a single one as text"]),
    ("any-of-no-type", _asking(type=[], has=["season"]),
     ["cqs[0].query.type: a list here holds two or more types; write a single one as text"]),
    ("any-of-one-value", _asking(where={"remark": ["a"]}),
     ["cqs[0].query.where.remark: a list here holds two or more values; write a single one as text"]),
    ("any-of-twice", _asking(type=["rule", "rule"], where={"remark": ["a", "a"]}),
     ["cqs[0].query.type: 'rule' is listed twice", "cqs[0].query.where.remark: 'a' is listed twice"]),
    ("any-of-wrong-items", _asking(type=["rule", "tree", 1], where={"remark": ["a", ["b"]]}),
     ["cqs[0].query.type[1]: 'tree' is not a type of this ontology",
      "cqs[0].query.type[2]: must be the name of a type, not 1",
      'cqs[0].query.where.remark[1]: must be text, not ["b"]']),
    ("any-of-where-type", _asking(where={"type": ["rule", "tree"]}),
     ["cqs[0].query.where.type[1]: 'tree' is not a type of this ontology"]),
    ("any-of-has", _asking(has=[["season", "tools"]]),
     ['cqs[0].query.has[0]: must be the name of a field or relation, not ["season", "tools"]']),
    ("enum-value", _asking(where={"task_status": ["open", "opne"]}),
     ["cqs[0].query.where.task_status[1]: 'opne' is not a value of task_status"]),
    ("list-value", _asking(where={"season": "winter"}),
     ["cqs[0].query.where.season: 'winter' is not a value of season"]),
    # A question across a split.
    ("split-value", _asking(where={"status": ["growing", "opne"]}),
     ["cqs[0].query.where.status[1]: 'opne' is not a value of plant_status or task_status"]),
    ("split-value-of-other-type", _asking(type="job", where={"status": "growing"}),
     ["cqs[0].query.where.status: 'growing' is not a value of task_status"]),
    ("split-value-where-type", _asking(where={"type": "plant", "status": "open"}),
     ["cqs[0].query.where.status: 'open' is not a value of plant_status"]),
    ("split-value-by-chain", _asking(type=["plant", "rule"], where={"state": "open"}),
     ["cqs[0].query.where.state: 'open' is not a value of plant_status"]),
]


@pytest.mark.parametrize("data,want", [pytest.param(d, w, id="ontology/format-2-" + n) for n, d, w in MALFORMED_2])
def test_malformed_format_2(data, want):
    assert list(ontology.problems(data)) == want


@pytest.mark.parametrize("data,want", [pytest.param(d, w, id="ontology/" + n) for n, d, w in MALFORMED])
def test_malformed(data, want):
    got = problems(document(json.dumps(data)))
    if want is None:  # the wrong table makes every reference to it a problem too
        assert got and all(":" in p for p in got)
    else:
        assert got == want


@pytest.mark.parametrize("folder", [pytest.param(f, id="ontology/folder-%d" % i) for i, f in enumerate(
    ["", "/people", "people/", "../people", "a/../b", "a//b", ".", "C:/x", "a\\b", "a?", "a\nb", "a /b", "wiki/people"])])
def test_folder_refused(folder):
    got = problems(document(json.dumps(changed(("types.topic.folder", folder)))))
    assert len(got) == 1 and got[0].startswith("types.topic.folder: ")


@pytest.mark.parametrize("data", [pytest.param(d, id="ontology/format-2-accepts-" + n) for n, d in (
    ("every-form", GARDEN), ("no-new-form", changed(("format", 2))),
    ("null", _split(None)),
    ("chain-in-object", garden(("deprecated.old_status", deprecated(by="plant_status")),
                               ("deprecated.status.replaced_by.plant", "old_status"))),
    ("misfit", _split({"plant": "task_status", "task": "plant_status"})),
    ("relation-per-type", garden(("deprecated.for", deprecated("relation", {"rule": "applies_to"})))),
    ("split-old-value", _asking(type="task", where={"status": "pending"})),
    ("split-any-type", _asking(where={"status": ["pending", "sown"]})),
    # One of the replacements takes any text; no type asked about has one; the plain name isn't checked, as before.
    ("split-free-text", garden(("deprecated.status.replaced_by.plant", "remark"),
                               ("cqs.0.query", {"where": {"status": "x"}}))),
    ("split-type-not-named", _asking(type="rule", where={"status": "x"})),
    ("split-dropped-type", _asking(type="memo", where={"status": "x"})),
    ("plain-name-unchecked", garden(("deprecated.season_name", deprecated(by="season")),
                                    ("cqs.0.query", {"where": {"season_name": "x"}}))))])
def test_accepted_format_2(data):
    assert ontology.problems(data) == ()


def _paths(value, path=()):
    yield path
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for k, v in items:
        yield from _paths(v, (*path, k))


@pytest.mark.parametrize("example", [pytest.param(DATA, id="ontology/any-value-anywhere"),
                                     pytest.param(GARDEN, id="ontology/any-value-anywhere-format-2")])
def test_any_value_anywhere(example):
    """A value of a wrong type, at every place of the example, is accepted or
    a list of problems, never a crash."""
    for path in _paths(example):
        for value in (None, True, 1.5, -1, "", "x", [], [[]], [{}], {}, {"a": 1}, {"a": []}, {"a": None},
                      ["x", "y"], ["x", 1], {"plant": "status"}, {"plant": "state"}):
            data = {"root": copy.deepcopy(example)}
            at, last = data, "root"
            for p in path:
                at, last = at[last], p
            at[last] = value
            found = ontology.problems(data["root"])
            assert all(isinstance(p, str) and "\n" not in p for p in found)
            if not found:
                m = ontology.validate(data["root"])
                assert ontology.show_model(m) and all(ontology.show_type(m, t) for t in m.types)


@pytest.mark.parametrize("data", [
    pytest.param(changed(("types.meeting-note2", dict(DATA["types"]["topic"], folder="a/b")),
                         ("deprecated.due-date", deprecated(by="held_on")),
                         ("deprecated.Meeting_Note", deprecated("type", "meeting-note2"))), id="ontology/legacy-names"),
    pytest.param(changed(("version", 1), ("deprecated", {}), ("cqs", [])), id="ontology/no-cqs-at-version-1"),
    pytest.param(changed(("cqs.4.query", {"where": {"aliases": "x", "about": "heating"}, "has": ["related"]})),
                 id="ontology/query-builtin-and-relation"),
    # A question that still names an old term is review's to update, not a broken file.
    pytest.param(changed(("cqs.0.query", {"type": "meeting_note", "where": {"status": "pending", "date": "x"}, "has": ["date"]}),
                         ("cqs.1.query", {"where": {"type": "meeting_note"}})), id="ontology/query-deprecated-term"),
])
def test_accepted(data):
    assert ontology.problems(data) == ()


@pytest.mark.checks("ontology/error-text")
def test_error_text():
    assert str(OntologyError(["a: b"])) == "ontology.md: a: b"
    assert str(OntologyError(["a", "b"])) == "ontology.md has 2 problems:\n- a\n- b"
    assert OntologyError(["a", "b"]).listed("/x/draft.md") == "/x/draft.md has 2 problems:\n- a\n- b"


# --- load ----------------------------------------------------------------------

@pytest.mark.checks("ontology/load")
def test_load(tmp_path):
    root = posix(tmp_path)
    assert ontology.load(root) is None
    write(tmp_path / "ontology.md", b"\xef\xbb\xbf" + TEXT.replace("\n", "\r\n").encode())
    assert ontology.load(root) == ontology.parse(TEXT)
    write(tmp_path / "ontology.md", b"# Ontology\n\n\xff\n")
    with pytest.raises(OntologyError, match="line 3: not UTF-8 text"):
        ontology.load(root)


@pytest.mark.checks("ontology/load-folder")
def test_load_folder(tmp_path):
    (tmp_path / "ontology.md").mkdir()
    with pytest.raises(OntologyError, match="can't be read"):
        ontology.load(posix(tmp_path))


# --- the model -----------------------------------------------------------------

@pytest.fixture(scope="module")
def model():
    return ontology.validate(DATA)


@pytest.mark.parametrize("conditions,want", [pytest.param(c, w, id="ontology/types-asked-" + i) for i, c, w in (
    ("nothing", ((), ()), None),
    ("any-of", (("task", "plant"),), {"plant", "task"}),
    ("in-both", (("task", "plant"), ("plant",)), {"plant"}),
    ("in-neither", (("task",), ("plant",)), set()),
    ("unknown", (("shrub",),), set()))])
def test_types_asked(conditions, want):
    model = ontology.validate(GARDEN)
    assert set(model.types_asked(*conditions)) == (set(model.types) if want is None else want)


@pytest.mark.checks("ontology/model-lookups")
def test_lookups(model):
    assert dict(model.inverses) == {"superseded_by": "supersedes", "offers": "offered_by", "decided": "decided_by",
                                    "discussed_in": "about", "staff": "works_for"}
    assert model.domain("about") == ("decision", "meeting") and model.domain("nothing") == ()
    assert model.targets("supersedes", "offer") == ("offer",)
    assert model.targets("about", "meeting") == ("offer", "topic")
    assert model.status_types() == {"offer", "decision"}
    assert model.allowed("meeting") == {*ontology.BUILTIN, "held_on", "about"}
    assert model.fields["status"].replaced_values["pending"] == "open"
    assert model.cqs[0].query.where == {"status": ("open",)} and model.cqs[4].query is None
    assert model.cqs[0].query.type == ("decision",)


@pytest.mark.checks("ontology/replacement-chain")
def test_replacement():
    m = ontology.validate(changed(
        ("deprecated.day", deprecated(by="date")), ("deprecated.gone", deprecated()),
        ("deprecated.older", deprecated(by="gone"))))
    assert [m.replacement(n) for n in ("day", "date", "gone", "older", "held_on")] == [
        "held_on", "held_on", None, None, "held_on"]


@pytest.fixture(scope="module")
def chains():
    """The garden with chains through names and objects in any mix:
    phase -> state -> status -> {plant, task}; late, a second object behind
    the first; ended, dropped for plants behind an object; a swapped object."""
    return ontology.validate(garden(
        ("deprecated.phase", deprecated(by="state")),
        ("deprecated.late", deprecated(by={"plant": "status", "task": "old_remark", "rule": "status"})),
        ("deprecated.old_remark", deprecated(by="remark")),
        ("deprecated.gone_field", deprecated()),
        ("deprecated.ended", deprecated(by={"plant": "gone_field", "bed": "remark"})),
        ("deprecated.swapped", deprecated(by={"plant": "task_status", "task": "plant_status"})),
        ("deprecated.older", deprecated(by="swapped")),
        ("deprecated.plain", deprecated(by="tools"))))


PER_TYPE = [
    # name, page type, the live term
    ("named", "status", "plant", "plant_status"), ("other-named", "status", "task", "task_status"),
    ("deprecated-type", "status", "job", "task_status"), ("not-named", "status", "rule", None),
    ("no-type", "status", None, None), ("empty-type", "status", "", None), ("unknown-type", "status", "tree", None),
    ("dropped-type", "status", "memo", None), ("not-a-type", "status", "state", None),
    ("name-to-object", "phase", "plant", "plant_status"), ("name-to-object-not-named", "phase", "bed", None),
    ("object-to-object", "late", "plant", "plant_status"), ("object-to-name", "late", "job", "remark"),
    ("object-to-object-not-named", "late", "rule", None), ("object-to-dropped", "ended", "plant", None),
    ("plain-any-type", "plain", "bed", "tools"), ("plain-no-type", "plain", None, "tools"),
    ("live", "remark", "bed", "remark"), ("swapped", "swapped", "plant", "task_status")]


@pytest.mark.parametrize("name,page_type,want", [pytest.param(n, t, w, id="ontology/replacement-" + i)
                                                 for i, n, t, w in PER_TYPE])
def test_replacement_per_type(name, page_type, want, chains):
    assert chains.replacement(name, page_type) == want


@pytest.mark.checks("ontology/replacements")
def test_replacements(chains):
    """By live type for a term replaced per type; empty for every other."""
    split = {"plant": "plant_status", "task": "task_status"}
    assert chains.replacements("status") == chains.replacements("phase") == split
    assert chains.replacements("ended") == {"bed": "remark"}
    assert [chains.replacements(n) for n in ("plain", "gone_field", "remark", "job")] == [{}] * 4


@pytest.mark.parametrize("name,page_type,want", [pytest.param(n, t, w, id="ontology/misfit-" + i) for i, n, t, w in (
    ("swapped", "swapped", "plant", ("swapped", "plant", "task_status")),
    ("deprecated-type", "swapped", "job", ("swapped", "task", "plant_status")),
    ("behind-a-name", "older", "plant", ("swapped", "plant", "task_status")),
    ("ends-by-a-name", "late", "task", ("late", "task", "remark")),
    ("fits", "status", "plant", None), ("fits-by-chain", "late", "plant", None),
    ("no-replacement", "swapped", "rule", None), ("dropped", "ended", "plant", None),
    ("unknown-type", "swapped", "tree", None), ("no-type", "swapped", "", None),
    ("plain-name", "plain", "bed", None), ("live", "remark", "bed", None))])
def test_misfit(name, page_type, want, chains):
    assert chains.misfit(name, page_type) == want


@pytest.mark.checks("ontology/misfit-last-entry")
def test_misfit_last():
    """Of two entries per type, the later one on the chain is to correct."""
    m = ontology.validate(garden(("deprecated.a", deprecated(by={"plant": "b"})),
                                 ("deprecated.b", deprecated(by={"plant": "tools"}))))
    assert m.misfit("a", "plant") == ontology.Misfit("b", "plant", "tools")


@pytest.mark.checks("ontology/query-any-of")
def test_any_of():
    """A question's types and values are tuples, one or several."""
    cqs = ontology.validate(GARDEN).cqs
    assert (cqs[0].query.type, dict(cqs[0].query.where)) == (("rule",), {"applies_to": ("north-bed", "all-beds")})
    assert cqs[1].query.type == ("plant", "task") and cqs[3].query.type == ()


@pytest.mark.checks("ontology/model-frozen")
def test_frozen(model):
    with pytest.raises(dataclasses.FrozenInstanceError):
        model.version = 4
    with pytest.raises(TypeError):
        model.types["x"] = None
    assert model == ontology.validate(changed()) != ontology.validate(changed(("types.topic.def", "Other.")))


# --- show ----------------------------------------------------------------------

@pytest.fixture
def wiki(tmp_path):
    w = copytree(WIKI, tmp_path / "wiki")
    git(w, "init", "-q")
    return w


@pytest.mark.parametrize("args,record", [
    pytest.param([], "show.out", id="ontology/show"),
    pytest.param(["offer"], "show-offer.out", id="ontology/show-type"),
    pytest.param(["meeting"], "show-meeting.out", id="ontology/show-type-replacing"),
])
def test_show(args, record, wiki, cli, request):
    r = cli("ontology", "show", *args, cwd=wiki)
    assert (r.rc, r.err) == (0, b"")
    recorded(request, RECORDS / record, r.out.decode("utf-8"))


@pytest.mark.boundary("ontology/call-form", "a new command of wiki.py; non-ASCII output")
@pytest.mark.checks("ontology/show-bare-model")
def test_show_bare(tmp_path, cli):
    """A model with neither deprecated terms nor questions, and a relation
    no type carries."""
    data = changed(("version", 1), ("deprecated", {}), ("cqs", []), ("types.person.optional", []),
                   ("types.topic.def", "Et emne: økonomi."))
    git(tmp_path, "init", "-q")
    write(tmp_path / "ontology.md", document(json.dumps(data)))
    r = cli("ontology", "show", cwd=tmp_path)
    out = r.out.decode("utf-8")
    assert r.rc == 0 and out.endswith("## Questions the wiki must answer\n\nNone.\n\n## Deprecated\n\nNone.\n")
    assert "- `works_for`: no type -> `organisation`" in out and "Et emne: økonomi." in out


@pytest.mark.checks("ontology/show-dropped-term")
def test_show_dropped():
    m = ontology.validate(changed(("deprecated.gone", deprecated(reason="no question needs it"))))
    assert "- `gone` (field, since v3): no replacement; no question needs it" in ontology.show_model(m)


@pytest.mark.checks("ontology/show-split", "ontology/show-type-split")
def test_show_split(chains):
    """The whole model: the replacement on each type; one type: its own only,
    and nothing for a type the split doesn't name or an entry that doesn't fit."""
    line = "- `status` (field, since v4): use %s; a plant and a task have different statuses"
    shown = ontology.show_model(chains)
    assert line % "`plant_status` on `plant`, `task_status` on `task`" in shown
    assert "- `ended` (field, since v3): use `remark` on `bed`; r" in shown
    plant = ontology.show_type(chains, "plant")
    assert line % "`plant_status`" in plant and "- `state` (field, since v2): use `plant_status`; r" in plant
    assert "task_status" not in plant and "swapped" not in plant
    assert "\n## Deprecated, now part of this type\n\nNone.\n" in ontology.show_type(chains, "rule")


@pytest.mark.checks("ontology/show-list-values")
def test_show_list_values():
    task = ontology.show_type(ontology.validate(GARDEN), "task")
    assert "- `season` (required, list: `spring`, `summer`, `autumn`; `fall` is now `autumn`)\n" in task
    assert "task_status: <open | done>\nseason:\n  - <spring | summer | autumn>\ncreated:" in task


@pytest.mark.checks("ontology/show-placeholders")
def test_skeleton():
    """A required list, text and two-type relation, relations first."""
    m = ontology.validate(changed(("fields.tags", {"kind": "list"}),
                                  ("types.meeting.required", ["tags", "role", "about"]), ("types.meeting.optional", [])))
    assert ontology.skeleton(m, "meeting").split("related: []\n")[1].split("created")[0] == (
        'about:\n  - "[[<offer or topic>]]"\ntags:\n  - <tags>\nrole: <role>\n')


@pytest.mark.parametrize("args", [pytest.param(a, id="ontology/usage-" + n) for n, a in (
    ("none", []), ("unknown", ["move"]), ("too-many", ["show", "offer", "meeting"]), ("option", ["show", "--all"]),
    ("other-commands-option", ["check", "--apply"]), ("migrate", ["migrate", "wiki/offers/x.md"]))])
def test_usage(args, wiki, cli):
    r = cli("ontology", *args, cwd=wiki)
    assert (r.rc, r.out, r.err) == (2, b"", (b"usage: {wiki} ontology check ['<page>'...] | show [<type>] | "
                                            b"graph [--draft] | migrate [--moves ['<page>'...]] [--apply]\n"))


@pytest.mark.checks("ontology/show-no-ontology")
def test_show_none(wiki, cli):
    (wiki / "ontology.md").unlink()
    for args in ([], ["offer"]):
        r = cli("ontology", "show", *args, cwd=wiki)
        assert (r.rc, r.out, r.err) == (0, b"ontology: no ontology.md; nothing to show.\n", b"")


@pytest.mark.checks("ontology/show-unknown-type")
def test_show_unknown(wiki, cli):
    r = cli("ontology", "show", "task", cwd=wiki)
    assert (r.rc, r.out, r.err) == (1, b"", (b"ontology: no type 'task'; the types are: person, organisation, offer, "
                                            b"decision, meeting, topic.\n"))


@pytest.mark.checks("ontology/show-malformed")
def test_show_malformed(wiki, cli):
    write(wiki / "ontology.md", document(json.dumps(changed(("version", 0), ("cqs", 1)))))
    r = cli("ontology", "show", cwd=wiki)
    assert (r.rc, r.out, r.err) == (1, b"", (b"ontology: ontology.md has 2 problems:\n"
                                            b"- version: must be a whole number of 1 or more, not 0\n"
                                            b"- cqs: must be a list, not 1\n"))


@pytest.mark.checks("ontology/outside-git")
def test_outside_git(tmp_path, cli):
    r = cli("ontology", "show", cwd=tmp_path)
    assert (r.rc, r.err) == (1, b"ontology: not inside a git repo; run from a wiki.\n")


# --- the fixture wiki ----------------------------------------------------------

@pytest.mark.checks("ontology/fixture-lints-clean")
def test_fixture_lints_clean(wiki, cli):
    out = cli("lint", cwd=wiki, env={"WIKI_LINT_TODAY": "2026-10-16"}).out.decode("utf-8")
    assert "Pages: 17. Errors: 0. Warnings: 0. Info: 0." in out


@pytest.mark.checks("ontology/fixture-pages-fit-their-types")
def test_fixture_pages(model):
    """The shared fixture is a valid wiki: each page in its type's folder,
    its keys the type's, its relations block lists of quoted links to pages
    of the right types."""
    pages = {pagelib.slug_of(p): (p, sourcelib.read_text(posix(WIKI / "wiki" / p)))
             for p in pagelib.pages_of(posix(WIKI / "wiki")) if "/" in p}
    types = {slug: frontmatter.props(text)["type"] for slug, (_, text) in pages.items()}
    assert set(types.values()) == set(model.types)
    for slug, (path, text) in pages.items():
        t, props, raw = model.types[types[slug]], frontmatter.props(text), frontmatter.raw_props(text)
        assert path.rsplit("/", 1)[0] == t.folder, path
        assert all(props.get(n) for n in t.required) and set(props) <= model.allowed(t.name), path
        for name in (n for n in t.names if n in model.relations and n in props):
            assert raw[name].value == "" and all(i.startswith('"[[') and i.endswith(']]"') for i in raw[name].items), path
            targets = wikitext.links_of("\n".join(props[name]))
            assert {types[x] for x in targets} <= set(model.targets(name, t.name)), path


# --- the model codebase's contract suggests -------------------------------------

# The names of the table in codebase's `## Data model`: change them together.
SUGGESTED_TYPES = ("component", "interface", "data-entity", "job", "decision")
SUGGESTED_RELATIONS = {  # name: (inverse, target types, the types that list it)
    "depends_on": ("used_by", ["component"], ["component"]),
    "exposes": ("exposed_by", ["interface"], ["component"]),
    "reads": ("read_by", ["data-entity"], ["component", "job"]),
    "writes": ("written_by", ["data-entity"], ["component", "job"]),
    "explains": ("explained_by", ["component", "interface", "data-entity"], ["decision"]),
    "owned_by": ("owns", ["person"], ["component", "job"]),
}


@pytest.mark.checks("ontology/codebase-suggestion")
def test_codebase_suggestion():
    """A wiki can take every suggested name: each passes the name patterns, and
    all are distinct from each other and from the built-ins."""
    contract = (PLUGIN / "sources/codebase/SOURCE.md").read_text(encoding="utf-8")
    section = contract.split("\n## Data model\n")[1].split("\n## ")[0]
    terms = "".join(line.split("|")[1] for line in section.split("\n") if line.startswith("| `"))
    names = [*SUGGESTED_TYPES, *SUGGESTED_RELATIONS, *(r[0] for r in SUGGESTED_RELATIONS.values())]
    # `person` and `team` are the wiki's own types, which the table only points at.
    assert set(re.findall("`([^`]+)`", terms)) == {*names, "person", "team"}
    assert dict(re.findall("`([^`]+)` ↔ `([^`]+)`", terms)) == {n: r[0] for n, r in SUGGESTED_RELATIONS.items()}

    types = {t: {"def": "d", "folder": t, "required": [],
                 "optional": [name for name, (_, _, by) in SUGGESTED_RELATIONS.items() if t in by]}
             for t in (*SUGGESTED_TYPES, "person")}
    relations = {name: {"def": "d", "to": to, "inverse": inverse}
                 for name, (inverse, to, _) in SUGGESTED_RELATIONS.items()}
    relations["supersedes"] = {"def": "d", "to": "same", "inverse": "superseded_by"}
    assert ontology_rules.problems({"format": 1, "version": 1, "fields": {}, "relations": relations,
                                    "types": types, "deprecated": {}, "cqs": []}) == ()
