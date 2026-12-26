"""ontology.py and ontology_rules.py: what a well-formed ontology.md is, every
malformed one a list of named problems, the model's lookups, and `ontology
show` on the made-up wiki in tests/ontology-wiki, recorded byte for byte."""

import copy
import dataclasses
import json
import re

import ontology
import ontology_rules
import pagelib
import pytest
import sourcelib
import wikitext
from ontology import OntologyError

from conftest import PLUGIN, TESTS, copytree, git, posix, recorded, write

WIKI = TESTS / "ontology-wiki"
RECORDS = TESTS / "fixtures" / "ontology"
TEXT = (WIKI / "ontology.md").read_text(encoding="utf-8")
DATA = json.loads(TEXT.split("```json\n")[1].split("```")[0])
FENCE_LINE = TEXT.split("\n").index("```json") + 1


def document(block):
    return "# Ontology\n\n```json\n%s\n```\n" % block


def changed(*edits):
    """The example's data with edits applied: (path, value) sets the value
    at a dotted path, (path,) removes it."""
    data = copy.deepcopy(DATA)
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
    ("newer-format", changed(("format", 2), ("types", [])),
     ["format: 2 is newer than this plugin reads (1); update the plugin"]),
    ("format-true", changed(("format", True)), ["format: must be 1, not true"]),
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
     ['deprecated.date.replaced_by: must be a name or null, not ["held_on"]']),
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


def _paths(value, path=()):
    yield path
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for k, v in items:
        yield from _paths(v, (*path, k))


@pytest.mark.checks("ontology/any-value-anywhere")
def test_any_value_anywhere():
    """A value of a wrong type, at every place of the example, is accepted or
    a list of problems, never a crash."""
    for path in _paths(DATA):
        for value in (None, True, 1.5, -1, "", "x", [], [[]], [{}], {}, {"a": 1}, {"a": []}, {"a": None}):
            data = {"root": copy.deepcopy(DATA)}
            at, last = data, "root"
            for p in path:
                at, last = at[last], p
            at[last] = value
            found = ontology.problems(data["root"])
            assert all(isinstance(p, str) and "\n" not in p for p in found)
            if not found:
                ontology.show_model(ontology.validate(data["root"]))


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
    assert model.cqs[0].query.where == {"status": "open"} and model.cqs[4].query is None


@pytest.mark.checks("ontology/replacement-chain")
def test_replacement():
    m = ontology.validate(changed(
        ("deprecated.day", deprecated(by="date")), ("deprecated.gone", deprecated()),
        ("deprecated.older", deprecated(by="gone"))))
    assert [m.replacement(n) for n in ("day", "date", "gone", "older", "held_on")] == [
        "held_on", "held_on", None, None, "held_on"]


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
    types = {slug: pagelib.props(text)["type"] for slug, (_, text) in pages.items()}
    assert set(types.values()) == set(model.types)
    for slug, (path, text) in pages.items():
        t, props, raw = model.types[types[slug]], pagelib.props(text), pagelib.raw_props(text)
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
