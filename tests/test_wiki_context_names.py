"""wc_names.py: which keys, types and status words of a wiki's data model are
the names wiki-context reads. ACCEPTED is one table of models both the core
(ontology.py, query.py) and wc_names read, and they must accept the same
names. What a page's values then say in the tools is
test_wiki_context_core.py's."""

import copy
import importlib

import pytest
from wikiplugin.ontology import ontology, query

from test_ontology import GARDEN, MALFORMED, MALFORMED_2, changed, deprecated
from wiki_context_story import MODEL, md, ontology_md, wc_pages

wc_names, wc_render = map(importlib.import_module, ("wc_names", "wc_render"))

DECISION_KEYS = ["explains", "supersedes", "decision_status", "status_as_of"]
SPLIT_BY = {"decision": "decision_status", "task": "task_status"}


def p(id_, *values):
    return pytest.param(*values, id="wiki-context/" + id_)


def model(*edits, of=MODEL):
    return changed(*edits, of=of)


def old(kind="field", by=None):
    return deprecated(kind, by, since=1)


def listed(*keys):
    return {"def": "d", "folder": "f", "required": [], "optional": list(keys)}


def field(name, *values, **replaced):
    return "fields." + name, {"kind": "enum", "values": list(values), "replaced_values": replaced}


def renamed_type(*edits):
    """The story's model with `record` for the type `decision`."""
    return model(("types.record", MODEL["types"]["decision"]), ("types.decision",), *edits)


# A decision and a task each with a status of their own; `rejected` became `declined`.
SPLIT = model(
    ("format", 2), ("fields.status",),
    field("decision_status", "current", "declined", "superseded", "decided", rejected="declined"),
    field("task_status", "open", "done"),
    ("types.decision.optional", DECISION_KEYS), ("types.task", listed("task_status")),
    ("deprecated.status", old(by=SPLIT_BY)))
RENAMED = model(("fields.status",), field("standing", "current", "rejected", "superseded"),
                ("types.decision.optional", ["explains", "supersedes", "standing", "status_as_of"]),
                ("deprecated.status", old(by="standing")))

# Models the core accepts: name -> the model.
ACCEPTED = {
    "fixed": MODEL, "split": SPLIT, "renamed": RENAMED, "garden": GARDEN,
    "chain-into-object": model(("deprecated.phase", old(by="state")), ("deprecated.state", old(by="status")), of=SPLIT),
    "object-into-chain": model(("deprecated.status.replaced_by.decision", "stand"),
                               ("deprecated.stand", old(by="decision_status")), of=SPLIT),
    "object-into-object": model(("deprecated.state", old(by={"decision": "status", "topic": "task_status"})), of=SPLIT),
    "swapped": model(("deprecated.status.replaced_by", {"decision": "task_status", "task": "decision_status"}), of=SPLIT),
    "dropped": model(("deprecated.status", old()), of=SPLIT),
    "no-entry": model(("deprecated.status",), of=SPLIT),
    "old-names": model(("deprecated.replaces", old("relation", "supersedes")), ("deprecated.about", old("relation", "explains")),
                       ("deprecated.Files", old(by="paths")), ("deprecated.date", old(by="status_as_of"))),
    "own-paths": model(("fields.paths",), ("fields.repo_path", {"kind": "list"}), ("types.component.optional", ["repo_path"]),
                       ("deprecated.paths", old(by="repo_path"))),
    "every-key": model(
        ("fields.paths",), ("fields.status_as_of",), ("relations.explains",), ("fields.files", {"kind": "list"}),
        ("fields.decided_on", {"kind": "date"}),
        ("relations.concerns", {"def": "d", "to": ["component"], "inverse": "concerned_by"}),
        ("types.component.optional", ["files"]), ("types.decision.optional", ["concerns", "supersedes", "status", "decided_on"]),
        ("deprecated.paths", old(by="files")), ("deprecated.status_as_of", old(by="decided_on")),
        ("deprecated.explains", old("relation", "concerns"))),
    "type-renamed": renamed_type(("deprecated.decision", old("type", "record"))),
    "type-renamed-twice": renamed_type(("deprecated.decision", old("type", "adr")), ("deprecated.adr", old("type", "record"))),
    "type-merged": renamed_type(("deprecated.decision", old("type", "record")), ("deprecated.memo", old("type", "record"))),
    "type-merged-midway": renamed_type(("deprecated.decision", old("type", "adr")), ("deprecated.adr", old("type", "record")),
                                       ("deprecated.memo", old("type", "adr"))),
    "type-from-older": renamed_type(("deprecated.choice", old("type", "decision")), ("deprecated.decision", old("type", "record"))),
    "type-dropped": renamed_type(("deprecated.decision", old("type"))),
    "type-was-other": model(("deprecated.ADR", old("type", "decision")), ("deprecated.choice", old("type", "ADR"))),
    "type-capital": renamed_type(("deprecated.Decision", old("type", "record"))),
    "types-into-one": model(("types.component",), ("relations.explains.to", ["decision"]), ("types.decision.optional", []),
                            ("deprecated.component", old("type", "decision"))),
    "types-both-renamed": model(("types.page", listed()), ("types.component",), ("types.decision",),
                                ("relations.explains.to", ["page"]), ("deprecated.component", old("type", "page")),
                                ("deprecated.decision", old("type", "page"))),
    "split-and-type": model(("types.record", listed(*DECISION_KEYS)), ("types.decision",),
                            ("deprecated.status.replaced_by", {"record": "decision_status", "task": "task_status"}),
                            ("deprecated.decision", old("type", "record")), of=SPLIT),
}
ACCEPTED["split-and-merged-type"] = model(("deprecated.memo", old("type", "record")), of=ACCEPTED["split-and-type"])


def names(data):
    return wc_names.read(ontology_md(data))


def same_names(data):
    """The core accepts the model; both give every name the same keys on a
    page of every type, live, old, unknown or none."""
    core, own = ontology.validate(data), names(data)
    assert own.not_used == ""
    terms = {*wc_names.KEYS, *core.fields, *core.relations, *core.deprecated}
    for page_type in (*core.types, *core.deprecated, "tree", ""):
        for name in terms:
            assert own.keys(name, page_type) == query.same_names(core, name, page_type), (name, page_type)
    assert own.replaced == {f.name: dict(f.replaced_values) for f in core.fields.values()}
    assert own.types == {t.name: frozenset(t.names) for t in core.types.values()}


@pytest.mark.parametrize("data", [p("names-as-core-" + n, m) for n, m in ACCEPTED.items()])
def test_same_names_as_core(data):
    same_names(data)


# --- the keys and the types ---------------------------------------------------------

@pytest.mark.parametrize("which,key,page_type,want", [
    p("keys-fixed", "fixed", "status", "decision", {"status"}),
    p("keys-split", "split", "status", "decision", {"status", "decision_status"}),
    p("keys-split-other-type", "split", "status", "task", {"status", "task_status"}),
    p("keys-split-type-not-named", "split", "status", "topic", {"status"}),
    p("keys-split-type-folded", "split", "status", " Decision ", {"status", "decision_status"}),
    p("keys-split-type-renamed", "split-and-type", "status", "decision", {"status", "decision_status"}),
    p("keys-split-new-type", "split-and-type", "status", "record", {"status", "decision_status"}),
    p("keys-renamed", "renamed", "status", "decision", {"status", "standing"}),
    p("keys-chain", "chain-into-object", "status", "decision", {"status", "state", "phase", "decision_status"}),
    p("keys-dropped", "dropped", "status", "decision", {"status"}),
    p("keys-no-entry", "no-entry", "status", "decision", {"status"}),
    p("keys-old-relation", "old-names", "supersedes", "decision", {"supersedes", "replaces"}),
    p("keys-old-capital", "old-names", "paths", "component", {"paths", "Files"}),
    p("keys-paths", "every-key", "paths", "component", {"paths", "files"}),
    p("keys-explains", "every-key", "explains", "decision", {"explains", "concerns"}),
])
def test_keys(which, key, page_type, want):
    assert names(ACCEPTED[which]).keys(key, page_type) == want


@pytest.mark.parametrize("which,decisions,others,lost", [
    p("types-fixed", "fixed", ["decision", " DECISION "], ["topic", "", "tree"], False),
    p("types-renamed", "type-renamed", ["decision", "record", "Record"], ["topic"], False),
    p("types-renamed-twice", "type-renamed-twice", ["decision", "adr", "record"], ["topic"], False),
    p("types-merged", "type-merged", ["decision"], ["record", "memo"], True),
    p("types-merged-midway", "type-merged-midway", ["decision"], ["record", "adr", "memo"], True),
    p("types-older-name-first", "type-from-older", ["choice", "decision", "record"], ["topic"], False),
    p("types-dropped", "type-dropped", ["decision"], ["record"], True),
    p("types-was-other", "type-was-other", ["decision", "ADR", "adr", "choice"], ["topic"], False),
    p("types-capital", "type-capital", ["Decision", "decision", "record"], ["topic"], False),
    p("types-both-renamed", "types-both-renamed", ["decision"], ["page", "component"], True),
    p("types-into-one", "types-into-one", ["decision"], ["component"], False),
])
def test_types(which, decisions, others, lost):
    """After a merge not every page of the live type is a decision, so only
    the pages still written with the fixed name are."""
    own = names(ACCEPTED[which])
    assert [t for t in (*decisions, *others) if own.kind(t) == "decision"] == decisions
    assert own.is_lost("decision") == lost


@pytest.mark.checks("wiki-context/types-kind-kept")
def test_kinds_kept():
    """A type that is neither stays as it is; a page written `component` is
    one, also when the model made it a decision."""
    into_one = names(ACCEPTED["types-into-one"])
    assert (into_one.kind("Component"), into_one.is_lost("component")) == ("component", True)
    assert names(MODEL).kind(" Topic ") == "topic" and names(MODEL).kind("") == ""


@pytest.mark.parametrize("which,want", [
    p("lists-fixed", "fixed", True), p("lists-split", "split", True), p("lists-renamed", "renamed", True),
    p("lists-dropped", "dropped", False), p("lists-no-entry", "no-entry", False), p("lists-swapped", "swapped", False),
    p("lists-type-renamed", "split-and-type", True), p("lists-type-unknown", "garden", False),
])
def test_status_field(which, want):
    assert names(ACCEPTED[which]).lists("status", "decision") == want


# --- the status ------------------------------------------------------------------------

TURNED = model(("fields.status", {"kind": "enum", "values": ["active", "no", "gone", "decided"], "replaced_values": {
    "current": "active", "Rejected": "no", "superseded": "gone", "agreed": "decided", "open": "active"}}))


@pytest.mark.parametrize("data,statuses,want", [
    p("status-current", MODEL, ["Current"], ("current", "Current")),
    p("status-rejected", MODEL, [" REJECTED "], ("rejected", "REJECTED")),
    p("status-superseded", MODEL, ["superseded"], ("superseded", "superseded")),
    p("status-own", MODEL, ["Decided"], ("own", "Decided")),
    p("status-none", MODEL, [], ("unknown", "")),
    p("status-blank", MODEL, [" "], ("unknown", "")),
    p("status-rejected-first", MODEL, ["current", "decided", "superseded", "rejected"], ("rejected", "rejected")),
    p("status-superseded-second", MODEL, ["current", "decided", "superseded"], ("superseded", "superseded")),
    p("status-own-third", MODEL, ["current", "decided", "open"], ("own", "decided")),
    p("status-replaced-old", SPLIT, ["rejected"], ("rejected", "declined")),
    p("status-replaced-new", SPLIT, ["Declined"], ("rejected", "Declined")),
    p("status-all-replaced", TURNED, ["active"], ("current", "active")),
    p("status-all-replaced-no", TURNED, ["no"], ("rejected", "no")),
    p("status-all-replaced-gone", TURNED, ["superseded"], ("superseded", "gone")),
    p("status-other-now-current", TURNED, ["open"], ("current", "active")),
    p("status-own-replaced", TURNED, ["agreed"], ("own", "decided")),
])
def test_status(data, statuses, want):
    assert names(data).status("decision", statuses) == want


@pytest.mark.checks("wiki-context/status-of-the-page-type")
def test_status_of_type():
    """The replaced values are the live field's for the page's own type."""
    own = names(SPLIT)
    assert own.status("task", ["declined"]) == ("own", "declined")
    assert names(ACCEPTED["split-and-type"]).status("record", ["declined"]) == ("rejected", "declined")


# --- a page under the fixed names ---------------------------------------------------------

def opened(own, page):
    """The page as a snapshot of it alone gives it under the names."""
    snapshot = wc_pages.Snapshot(wc_pages.Commit("a" * 40, "2026-01-01"), {page.path: page})
    return wc_names.fixed(own, snapshot).pages[page.path]


def fixed(data, front):
    return opened(names(data), wc_pages.parse_page("wiki/a.md", md(front, "Text.\n")))


@pytest.mark.checks("wiki-context/fixed-page")
def test_fixed_page():
    """Every value of every key that stands for the name, once each, in the
    page's order; the lines and the type as shown stay."""
    page = fixed(SPLIT, "type: decision\ndecision_status: declined\nstatus: [current, declined]\n")
    assert wc_pages.values(page, "status") == ("declined", "current")
    page = fixed(ACCEPTED["type-renamed"], "type: Record\nstatus: rejected\n")
    assert (page.type, page.props["type"], page.lines[1]) == ("Record", "decision", "type: Record")
    written = wc_pages.parse_page("wiki/a.md", md("type: decision\nstatus: [a, a]\n", "Text.\n"))
    assert opened(names(MODEL), written) is written


# --- a model that can't be used --------------------------------------------------------------

def not_used(data):
    found = names(data)
    assert not (found.types or found.after or found.replaced) or not found.not_used
    return found.not_used


BLOCK = ontology_md()


@pytest.mark.parametrize("text,want", [
    p("unread-prose", "# Ontology\n\nTypes: decision.\n", wc_names.NOT_ONE_BLOCK),
    p("unread-empty", "", wc_names.NOT_ONE_BLOCK),
    p("unread-two-blocks", BLOCK + BLOCK, wc_names.NOT_ONE_BLOCK),
    p("unread-not-closed", "```json\n{}\n", wc_names.NOT_ONE_BLOCK),
    p("unread-second-not-closed", BLOCK + "```json\n{}\n", wc_names.NOT_ONE_BLOCK),
    p("unread-conflict", BLOCK.replace(' "version": 1,', '<<<<<<< a\n "version": 1,\n=======\n "version": 2,\n>>>>>>> b'),
      wc_names.CONFLICT),
    p("unread-syntax", "```json\n{\n```\n", wc_names.NOT_JSON),
    p("unread-key-twice", BLOCK.replace('"version": 1,', '"version": 1, "version": 1,'), wc_names.NOT_JSON),
    p("unread-too-deep", "```json\n%s\n```\n" % ("[" * 100000), wc_names.NOT_JSON),
    p("unread-surrogate", '```json\n{"\\ud800": 1}\n```\n', wc_names.NOT_JSON),
    p("unread-huge-number", '```json\n{"format": %s}\n```\n' % ("9" * 5000), wc_names.NOT_JSON),
])
def test_unread(text, want):
    assert wc_names.read(text) == wc_names.Names(not_used=want)
    with pytest.raises(ontology.OntologyError):
        ontology.parse(text)


@pytest.mark.parametrize("text", [
    p("read-bom-crlf", "\ufeff" + BLOCK.replace("\n", "\r\n")),
    p("read-other-blocks", "```text\nx\n```\n\n~~~\n```json\n~~~\n" + BLOCK),
    p("read-longer-fence", BLOCK.replace("```", "````")),
    p("read-lone-conflict-start", "<<<<<<< a start alone\n" + BLOCK),
])
def test_read(text):
    assert wc_names.read(text) == names(MODEL) and ontology.parse(text) == ontology.validate(MODEL)


def malformed(part):
    return wc_names.MALFORMED.format(part=part)


@pytest.mark.parametrize("data,want", [
    p("unused-list", [], malformed("json block")), p("unused-null", None, malformed("json block")),
    p("unused-newer", {"format": 3}, wc_names.NEWER),
    p("unused-newer-other-shape", model(("format", 3), ("types", 1)), wc_names.NEWER),
    p("unused-no-format", model(("format",)), malformed("format")),
    p("unused-format-true", model(("format", True)), malformed("format")),
    p("unused-format-zero", model(("format", 0)), malformed("format")),
    p("unused-types", model(("types", [])), malformed("types")),
    p("unused-type-lists", model(("types.topic.optional", "status")), malformed("types")),
    p("unused-type-item", model(("types.topic.optional", [["status"]])), malformed("types")),
    p("unused-no-fields", model(("fields",)), malformed("fields")),
    p("unused-field", model(("fields.status", 1)), malformed("fields")),
    p("unused-replaced-values", model(("fields.status.replaced_values", {"a": None})), malformed("fields")),
    p("unused-no-replaced-by", model(("deprecated.status.replaced_by",), of=SPLIT), malformed("deprecated")),
    p("unused-no-relations", model(("relations",)), malformed("relations")),
    p("unused-forgotten-type", model(("types.record", listed(*DECISION_KEYS)), ("types.decision",),
                                     ("deprecated.decision", old("type", "record")), of=SPLIT), malformed("deprecated")),
    p("unused-unknown-type", model(("deprecated.status.replaced_by", {"tree": "task_status"}), of=SPLIT), malformed("deprecated")),
    p("unused-type-live-and-deprecated", model(("deprecated.task", old("type")), of=SPLIT), malformed("deprecated")),
    p("unused-unknown-replacement", model(("deprecated.status.replaced_by", "decison_status"), of=SPLIT), malformed("deprecated")),
    p("unused-unknown-replacement-per-type", model(("deprecated.status.replaced_by.task", "gone"), of=SPLIT),
      malformed("deprecated")),
    p("unused-replacement-of-other-kind", model(("deprecated.old", old(by="explains"))), malformed("deprecated")),
    p("unused-empty-name", model(("deprecated.old", old("type", ""))), malformed("deprecated")),
    p("unused-kind", model(("deprecated.old", old([]))), malformed("deprecated")),
    p("unused-empty-object", model(("deprecated.status.replaced_by", {}), of=SPLIT), malformed("deprecated")),
    p("unused-null-in-object", model(("deprecated.status.replaced_by.task", None), of=SPLIT), malformed("deprecated")),
    p("unused-object-in-format-1", model(("format", 1), of=SPLIT), malformed("deprecated")),
    p("unused-object-of-a-type", model(("deprecated.old", old("type", {"task": "task"})), of=SPLIT), malformed("deprecated")),
    p("unused-cycle", model(("deprecated.a", old(by="b")), ("deprecated.b", old(by="a"))), wc_names.CYCLE),
    p("unused-cycle-to-itself", model(("deprecated.a", old(by="a"))), wc_names.CYCLE),
    p("unused-cycle-no-type-runs-into", model(("deprecated.a", old(by={"task": "b"})), ("deprecated.b", old(by={"topic": "a"})),
                                              of=SPLIT), wc_names.CYCLE),
])
def test_unused(data, want):
    assert not_used(data) == want
    assert ontology.problems(data)


def ask_everything(own):
    """Every question of the tools, on types and values of any kind."""
    for page_type in ("decision", "component", "task", "record", "", "tree"):
        for front in ("status: current\n", "decision_status: [a, b]\npaths: x\n"):
            page = opened(own, wc_pages.parse_page("wiki/a.md", md("type: %s\n%s" % (page_type, front), "")))
            status, _ = own.status(page_type, wc_pages.values(page, "status"))
            assert status in (*wc_names.WINS, wc_render.UNKNOWN)
    assert {own.is_lost(k) for k in wc_names.KINDS} | {own.lists("status", "decision")} <= {True, False}


def _paths(value, path=()):
    yield path
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for k, v in items:
        yield from _paths(v, (*path, k))


@pytest.mark.parametrize("example", [p("any-value-anywhere", ACCEPTED["split-and-type"]),
                                     p("any-value-anywhere-chains", ACCEPTED["type-renamed-twice"])])
def test_any_value_anywhere(example):
    """A value of a wrong type at every place of the JSON: the same names as
    the core when it accepts the model, else an answer, never a crash."""
    for path in _paths(example):
        for value in (None, True, 1.5, -1, 3, "", " ", "x", "status", [], [[]], [{}], {}, {"a": 1}, {"a": []}, {"a": None},
                      ["x", 1], {"decision": "status"}, {"record": "decision_status"}):
            data = {"root": copy.deepcopy(example)}
            at, last = data, "root"
            for part in path:
                at, last = at[last], part
            at[last] = value
            if ontology.problems(data["root"]):
                ask_everything(names(data["root"]))
            else:
                same_names(data["root"])


@pytest.mark.parametrize("data", [p("core-malformed-" + n, d) for n, d, _ in (*MALFORMED, *MALFORMED_2)])
def test_core_malformed(data):
    """What the core refuses is refused here too, or read without a crash:
    this server doesn't judge the parts it doesn't read."""
    ask_everything(names(data))


@pytest.mark.checks("wiki-context/unused-fixed-words")
def test_fixed_words():
    """Why a model isn't used never holds the wiki's own text."""
    marked = model(("deprecated.SECRET", old(by=["SECRET"])), ("types.SECRET", listed("SECRET")))
    assert not_used(marked) == malformed("deprecated")
    assert "SECRET" not in not_used(model(("SECRET", 1), ("fields.SECRET", "SECRET")))
