"""query.py and query_view.py: pages by type and values, one page with its
neighbours, a stored question and the summary, on copies of the made-up wiki in
tests/ontology-wiki, with and without its ontology."""

import dataclasses
import json
import os

import pytest
from wikiplugin.ontology import ontology, query, query_view
from wikiplugin.ontology.query import Conditions, Page, Wiki
from wikiplugin.shared import pagelib

from conftest import TESTS, copytree, git, posix, write
from test_ontology import GARDEN, document

WIKI = TESTS / "ontology-wiki"
MODEL = ontology.load(posix(WIKI))
UNTYPED = "notice: no ontology.md: a key that holds only [[links]] counts as a relation, `<-key` as its inverse.\n"
USAGE = (query.USAGE + "\n").encode()

KITCHEN = "- [[choose-kitchen]] (decision) wiki/decisions/choose-kitchen.md: Choose the kitchen"
LOAN = "- [[choose-loan]] (decision) wiki/decisions/choose-loan.md: Choose the loan"
PUMP = "- [[choose-heat-pump]] (decision) wiki/decisions/choose-heat-pump.md: Choose the heat pump"
CALL = "- [[heat-pump-call]] (meeting) wiki/meetings/heat-pump-call.md: Call about the heat pump"
VISIT = "- [[site-visit]] (meeting) wiki/meetings/site-visit.md: Site visit"
V1, V2, V3 = ("[[heat-pump-offer-v%d]] (offer) wiki/offers/heat-pump-offer-v%d.md: Heat pump offer v%d" % (n, n, n)
              for n in (1, 2, 3))

MAY_BE_JANE = ("pages it may mean, by a part or an initial of a name (not a match; open one to see):\n"
               "- [[jane-doe]] (person) wiki/people/jane-doe.md: Jane Doe (supplier)\n")


@pytest.fixture(scope="module")
def typed(tmp_path_factory):
    """The wiki as it is, only read."""
    w = copytree(WIKI, tmp_path_factory.mktemp("typed") / "wiki")
    git(w, "init", "-q")
    return w


@pytest.fixture(scope="module")
def untyped(typed, tmp_path_factory):
    """The wiki without its ontology, only read."""
    w = copytree(typed, tmp_path_factory.mktemp("untyped") / "wiki")
    (w / "ontology.md").unlink()
    return w


@pytest.fixture
def wiki(typed, tmp_path):
    """A copy to change."""
    return copytree(typed, tmp_path / "wiki")


def page(w, path, *lines):
    write(w / "wiki" / path, "\n".join(["---", *lines, "---", "", "Text.", ""]))


@pytest.fixture
def ask(cli):
    def _ask(w, *args, rc=0):
        r = cli("query", *args, cwd=w)
        assert (r.rc, r.err) == (rc, b""), r
        return r.out.decode("utf-8")
    return _ask


def refused(cli, w, *args):
    r = cli("query", *args, cwd=w)
    assert (r.rc, r.out) == (1, b""), r
    return r.err.decode("utf-8")


def section(out, title):
    """The lines of a section of --page's output, [] without it."""
    _, found, rest = out.partition("\n## %s\n" % title)
    return rest.split("\n\n")[0].rstrip("\n").split("\n") if found else []


# --- by type and values ----------------------------------------------------------

@pytest.mark.parametrize("args,want", [pytest.param(a, w, id="query/" + n) for n, a, w in [
    ("type", ["--type", "meeting"], [CALL, VISIT]),
    ("type-exact", ["--type", "Meeting"], ["note: `Meeting` is not in the ontology.", "no pages"]),
    ("where", ["--where", "status:open", "--type", "decision"],
     [KITCHEN + " | status: open | status_as_of: 2026-10-12"]),
    ("where-name-exact", ["--type", "decision", "--where", "STATUS: open", "--where", "status: OPEN"],
     ["note: `STATUS` is not in the ontology.", "no pages"]),
    ("where-value-casefolded", ["--type", "decision", "--where", "status: OPEN"],
     [KITCHEN + " | status: open | status_as_of: 2026-10-12"]),
    ("where-space", ["--where", "role:project manager"],
     ["- [[alex-sample]] (person) wiki/people/alex-sample.md: Alex Sample | role: project manager"]),
    ("where-first-colon", ["--where", "sources:web: example.com, about"],
     [("- [[example-heat-ab]] (organisation) wiki/organisations/example-heat-ab.md: Example Heat AB"
      " | sources: web: example.com, about")]),
    ("where-relation", ["--where", "about:heating"],
     [PUMP + " | about: [[heat-pump-offer-v3]], [[heating]] | status_as_of: 2026-10-12", VISIT + " | about: [[heating]]"]),
    *(("where-link-" + n, ["--where", "about:" + v, "--type", "meeting"], [VISIT + " | about: [[heating]]"])
      for n, v in (("plain", "[[heating]]"), ("alias", "[[topics/Heating|the heat]]"), ("heading", "[[heating#Why]]"))),
    ("where-non-ascii", ["--where", "title:SØREN example"],
     ["- [[soren-example]] (person) wiki/people/soren-example.md: Søren Example"]),
    ("where-type", ["--where", "type:meeting"], [CALL, VISIT]),
    ("where-repeated", ["--where", "about:heating", "--where", "about:heat-pump-offer-v3"],
     [PUMP + " | about: [[heat-pump-offer-v3]], [[heating]] | status_as_of: 2026-10-12"]),
    ("where-not-part", ["--where", "status:decid"], ["no pages"]),
    ("has", ["--has", "decided_by", "--has", "decided_on"],
     [PUMP + " | decided_by: [[alex-sample]] | decided_on: 2026-10-12 | status_as_of: 2026-10-12",
      LOAN + " | decided_by: [[alex-sample]] | decided_on: 2026-08-25 | status_as_of: 2026-08-25"]),
    ("has-empty-list", ["--type", "offer", "--has", "related", "--where", "status:dropped"],
     ["- " + V2 + " | status: dropped | related: [[heating]] | status_as_of: 2026-10-10"]),
    ("has-inverse", ["--has", "offers"], [
        ("note: `offers` is the inverse of `offered_by`, the one pages hold: query `offered_by`, or `--page <name>` "
        "for both."), "no pages"]),
    ("deprecated-names", ["--type", "meeting_note", "--where", "date:2026-09-20"],
     ["note: `meeting_note` is deprecated, now `meeting`.", "note: `date` is deprecated, now `held_on`.",
      VISIT + " | held_on: 2026-09-20"]),
    ("deprecated-value", ["--type", "decision", "--where", "status:Pending"],
     ["note: `status: pending` is deprecated, now `status: open`.",
      KITCHEN + " | status: open | status_as_of: 2026-10-12"]),
    ("any-type", ["--type", "topic", "meeting_note", "--where", "title:Heating", "title:site VISIT"],
     ["note: `meeting_note` is deprecated, now `meeting`.", VISIT,
      "- [[heating]] (topic) wiki/topics/heating.md: Heating"]),
    ("any-value", ["--where", "status:pending", "status:dropped", "--where", "about:heating", "about: kitchen-offer"],
     ["note: `status: pending` is deprecated, now `status: open`.",
      KITCHEN + " | status: open | about: [[kitchen-offer]] | status_as_of: 2026-10-12"]),
    ("any-link", ["--where", "about:[[kitchen-offer]]", "about:heating", "--has", "held_on"],
     [VISIT + " | about: [[heating]] | held_on: 2026-09-20"]),
    ("cq", ["--cq", "current-offers"],
     ["current-offers: Which offers are current, and which version did each replace?",
      ("- [[kitchen-offer]] (offer) wiki/offers/kitchen-offer.md: Kitchen offer | status: open"
       " | offered_by: [[example-kitchens]] | status_as_of: 2026-09-10")]),
    ("cq-without-query", ["--cq", "why-chosen"],
     ["why-chosen: Why did we pick one supplier over another?", "no query is stored for it: read the pages"]),
]])
def test_find(args, want, typed, ask):
    assert ask(typed, *args) == "\n".join(want) + "\n"


@pytest.mark.checks("query/live-name-finds-old-pages")
def test_live_finds_old(wiki, ask):
    """A live name also finds the pages not yet migrated, noted only then."""
    page(wiki, "meetings/old.md", "title: Old", "type: meeting_note", "date: 2026-08-02")
    page(wiki, "decisions/old-decision.md", "title: Old decision", "type: decision", "status: Pending")
    old = "- [[old]] (meeting_note) wiki/meetings/old.md: Old | date: 2026-08-02\n"
    out = ask(wiki, "--type", "meeting", "--has", "held_on")
    assert out.startswith("note: `meeting_note` is deprecated, now `meeting`.\n"
                          "note: `date` is deprecated, now `held_on`.\n") and old in out
    out = ask(wiki, "--type", "decision", "--where", "status:open")
    assert out.startswith("note: `status: pending` is deprecated, now `status: open`.\n")
    assert "Old decision | status: Pending\n" in out and "note:" not in ask(wiki, "--type", "decision")


def _wiki(model, *pages):
    return Wiki(tuple(Page("wiki/%s.md" % n, props) for n, props in pages), model)


def _model(query_=None, **deprecated):
    """MODEL with fields deprecated by name=replacement and one question."""
    terms = {n: ontology.Deprecated(n, "field", by, 3, "r") for n, by in deprecated.items()}
    return dataclasses.replace(MODEL, deprecated={**MODEL.deprecated, **terms},
                               cqs=(ontology.Question("q", "Which?", query_),))


def _slugs(found):
    return [m.page.slug for m in found.matches]


@pytest.mark.checks("query/replacement-chain")
def test_chain_of_names():
    """date1 -> date2 -> held_on: each finds all; a dropped term, or one
    that leads to it, only its own pages."""
    model = _model(date1="date2", date2="held_on", gone=None, older="gone")
    w = _wiki(model, *((k, {k: "x"}) for k in ("date1", "date2", "held_on", "gone", "older")))
    for name in ("date1", "date2", "held_on"):
        assert _slugs(query.find(w, Conditions((), (), (name,)))) == ["date1", "date2", "held_on"]
    for name in ("gone", "older"):
        found = query.find(w, Conditions((), ((name, ("x",)),), ()))
        assert _slugs(found) == [name] and found.notes == (query.Note("dropped", name),)


@pytest.mark.checks("query/cq-deprecated-terms")
def test_cq_deprecated():
    """A stored query may name old terms and values: matched and noted as the options are."""
    model = _model(ontology.Query(("meeting_note",), {"status": ("pending",)}, ("date", "gone")), gone=None)
    old = {"type": "meeting_note", "status": "pending", "date": "d", "gone": "g", "title": "Old"}
    new = {"type": "meeting", "status": "open", "held_on": "d", "gone": "g", "title": "New"}
    w = _wiki(model, ("new", new), ("old", old), ("without", {**new, "gone": ""}))
    assert query.answer(w, model.cqs[0]) == [
        "q: Which?", "note: `meeting_note` is deprecated, now `meeting`.", "note: `date` is deprecated, now `held_on`.",
        "note: `gone` is deprecated, with no replacement.", "note: `status: pending` is deprecated, now `status: open`.",
        "- [[new]] (meeting) wiki/new.md: New | status: open | held_on: d | gone: g",
        "- [[old]] (meeting_note) wiki/old.md: Old | status: pending | date: d | gone: g"]


@pytest.mark.checks("query/cq-declared-keys")
def test_cq_declared():
    """A stored question shows what the page's type lists, after the keys it
    names and before status_as_of, and finds the same pages."""
    model = _model(ontology.Query(("offer",), {"status": ("open",)}, ()))
    full = {"title": "Full", "type": "offer", "status_as_of": "s", "supersedes": ["[[sparse]]"], "valid_until": "v",
            "status": "open", "offered_by": ["[[a]]"], "related": ["[[b]]"], "created": "c", "role": "undeclared"}
    w = _wiki(model, ("full", full), ("sparse", {"type": "offer", "status": "open", "valid_until": ""}))
    assert query.answer(w, model.cqs[0]) == [
        "q: Which?",
        ("- [[full]] (offer) wiki/full.md: Full | status: open | offered_by: [[a]] | valid_until: v"
         " | supersedes: [[sparse]] | status_as_of: s"),
        "- [[sparse]] (offer) wiki/sparse.md: sparse | status: open"]


@pytest.mark.checks("query/cq-declared-deprecated")
def test_cq_declared_old():
    """An old type and an old key count as the live ones, each with its note."""
    model = _model(ontology.Query((), {}, ("title",)))
    w = _wiki(model, ("old", {"title": "Old", "type": "meeting_note", "date": "d"}))
    assert query.answer(w, model.cqs[0]) == [
        "q: Which?", "note: `date` is deprecated, now `held_on`.",
        "- [[old]] (meeting_note) wiki/old.md: Old | date: d"]


@pytest.mark.checks("query/cq-deprecated-loaded")
def test_cq_loaded(wiki, ask):
    """The same from an ontology.md on disk."""
    text = (WIKI / "ontology.md").read_text(encoding="utf-8")
    before, block = text.split("```json\n")
    data = json.loads(block.split("```")[0])
    data["cqs"][0]["query"] = {"type": "meeting_note", "has": ["date"]}
    data["cqs"][1]["query"] = {"type": "decision", "where": {"status": "pending"}}
    write(wiki / "ontology.md", before + "```json\n" + json.dumps(data) + "\n```\n")
    assert ask(wiki, "--cq", "open-decisions").split("\n")[1:] == [
        "note: `meeting_note` is deprecated, now `meeting`.", "note: `date` is deprecated, now `held_on`.",
        CALL + " | held_on: 2026-10-11 | about: [[heat-pump-offer-v2]], [[heat-pump-offer-v3]]",
        VISIT + " | held_on: 2026-09-20 | about: [[heating]]", ""]
    assert ask(wiki, "--cq", "current-offers").split("\n")[1:] == [
        "note: `status: pending` is deprecated, now `status: open`.",
        KITCHEN + " | status: open | about: [[kitchen-offer]] | status_as_of: 2026-10-12", ""]


# --- a term replaced per page type -----------------------------------------------------

GARDEN_MODEL = ontology.validate(GARDEN)
SPLIT = "note: `status` is deprecated, now `plant_status` on `plant`, `task_status` on `task`."
PENDING = "note: `task_status: pending` is deprecated, now `task_status: open`."


def _garden_wiki():
    """Each type with the old key and with a new one."""
    return _wiki(
        GARDEN_MODEL,
        *((n, dict(props, type=t)) for n, t, props in (
            ("plant-new", "plant", {"plant_status": "open"}), ("plant-old", "plant", {"status": "open"}),
            ("plant-older", "plant", {"state": "open"}),
            ("task-new", "task", {"task_status": "open", "season": ["spring", "fall"]}),
            ("task-old", "task", {"status": "pending"}), ("job-old", "job", {"status": "Open"}),
            ("rule-new", "rule", {"task_status": "open"}), ("rule-old", "rule", {"status": "open"}),
            ("rule-older", "rule", {"state": "open"}), ("untyped", "", {"status": "open"}),
            ("memo", "memo", {"status": "open"}), ("unknown", "tree", {"status": "open"}))))


@pytest.mark.parametrize("field,value,want", [pytest.param(f, v, w.split(), id="query/split-" + i) for i, f, v, w in (
    ("old-name", "status", "open",
     "plant-new plant-old plant-older task-new task-old job-old rule-old untyped memo unknown"),
    ("older-name", "state", "open", "plant-new plant-old plant-older task-new task-old job-old rule-older"),
    ("new-name", "task_status", "open", "task-new task-old job-old rule-new"),
    ("old-value-per-type", "status", "pending", "task-new task-old job-old"))])
def test_split(field, value, want):
    """Each page by its own type's replacement; on a type without one, only
    the name itself. A replaced value counts only where its field does."""
    found = query.find(_garden_wiki(), Conditions((), ((field, (value,)),), ()))
    assert sorted(_slugs(found)) == sorted(want)


@pytest.mark.checks("query/split-has")
def test_split_has():
    found = query.find(_garden_wiki(), Conditions(("plant", "rule"), (), ("status",)))
    assert _slugs(found) == ["plant-new", "plant-old", "plant-older", "rule-old"]
    assert found.matches[0].shown == (("plant_status", ("open",)),)


@pytest.mark.checks("query/split-notes")
def test_split_notes():
    """The replacement on each type; an old value only of the types asked for."""
    def notes(**wanted):
        lines = query_view.found(query.find(_garden_wiki(), Conditions(**{"type": (), "where": (), "has": (), **wanted})))
        return [ln for ln in lines if ln.startswith("note: ")]

    pending = (("status", ("pending",)),)
    assert notes(where=pending) == [SPLIT, PENDING]
    assert notes(type=("task",), where=pending)[-1] == PENDING
    assert notes(type=("plant",), where=pending) == [SPLIT]
    assert notes(where=(("season", ("fall",)),)) == ["note: `season: fall` is deprecated, now `season: autumn`."]
    assert notes(type=("plant",), has=("plant_status",)) == [
        SPLIT, "note: `state` is deprecated, now `plant_status` on `plant`, `task_status` on `task`."]


@pytest.mark.checks("query/split-page-note")
def test_split_page():
    """One page: the replacement on its own type, or on each when it has none."""
    w = _garden_wiki()
    assert [query.neighbourhood(w, w.at(slug).pages[0]).notes for slug in ("plant-old", "rule-old")] == [
        (query.Note("old", "status", "plant_status"),),
        (query.Note("split", "status", by_type=(("plant", "plant_status"), ("task", "task_status"))),)]


@pytest.mark.checks("query/split-relation")
def test_split_relation():
    """Links under an old relation key are of the page's own type's relation."""
    by = {"rule": "applies_to", "bed": "supersedes"}
    model = dataclasses.replace(GARDEN_MODEL, deprecated={"of": ontology.Deprecated("of", "relation", by, 4, "r")})
    w = _wiki(model, *((t, {"type": t, "of": ["[[x]]"]}) for t in ("rule", "bed", "plant")))
    assert [[name for name, _ in query.neighbourhood(w, p).outgoing] for p in w.pages] == [
        ["applies_to"], ["supersedes"], ["of"]]


@pytest.mark.checks("query/format-2-loaded")
def test_format_2_loaded(wiki, ask):
    """From an ontology.md on disk: a stored any-of question, and the command line."""
    write(wiki / "ontology.md", document(json.dumps(GARDEN)))
    page(wiki, "plants/fern.md", "title: Fern", "type: plant", "plant_status: growing")
    page(wiki, "tasks/dig.md", "title: Dig", "type: task", "status: open", "season:", "  - spring", "  - fall")
    fern = "- [[fern]] (plant) wiki/plants/fern.md: Fern | plant_status: growing"
    dig = "- [[dig]] (task) wiki/tasks/dig.md: Dig | status: open"
    assert ask(wiki, "--cq", "unfinished").split("\n")[1:] == [
        "note: `job` is deprecated, now `task`.", SPLIT, PENDING, fern, dig + " | season: spring, fall", ""]
    assert ask(wiki, "--where", "status:growing", "status:open", "--type", "plant", "task").split("\n") == [
        SPLIT, fern, dig, ""]
    assert ask(wiki, "--where", "season:summer", "season:autumn").split("\n") == [
        "note: `season: fall` is deprecated, now `season: autumn`.",
        "- [[dig]] (task) wiki/tasks/dig.md: Dig | season: spring, fall", ""]


@pytest.mark.checks("query/value-composed-and-live-field")
def test_values():
    """A value matches in either Unicode form; its note names the live field."""
    w = _wiki(_model(state="status"), ("a", {"state": "pending", "role": "Mu\u0308ller"}))
    assert _slugs(query.find(w, Conditions((), (("role", ("M\u00dcLLER",)),), ()))) == ["a"]
    assert query.find(w, Conditions((), (("state", ("open",)),), ())).notes == (
        query.Note("old", "state", "status"), query.Note("old", "status: pending", "status: open"))


@pytest.mark.checks("query/path-composed")
def test_path_forms():
    w = _wiki(MODEL, ("bjo\u0308rn", {}))
    assert query.named(w, "wiki/bj\u00f6rn.md") == w.pages


@pytest.mark.checks("query/capped-at-200-lines")
def test_capped(wiki, ask):
    for i in range(203):
        page(wiki, "topics/t%03d.md" % i, "type: note")
    lines = ask(wiki, "--type", "note").split("\n")
    assert len(lines) == 202 and lines[200:] == ["… 4 more", ""]  # the note is a line too
    assert query_view.capped(["x"] * 200) == ["x"] * 200


# --- one page --------------------------------------------------------------------

@pytest.mark.checks("query/page")
def test_page(typed, ask):
    assert ask(typed, "--page", "heat-pump-offer-v2") == "\n".join([
        V2, "aliases: Example Heat offer 2", "status: dropped", "valid_until: 2026-11-30", "created: 2026-10-02",
        "updated: 2026-10-10", "status_as_of: 2026-10-10", "",
        "## Links to",
        "- offered_by: [[example-heat-ab]] (organisation) wiki/organisations/example-heat-ab.md: Example Heat AB",
        "- supersedes: " + V1, "",
        "## Linked from", "- discussed_in: " + CALL[2:], "- superseded_by: " + V3, "",
        "## Related", "- [[heating]] (topic) wiki/topics/heating.md: Heating | listed here", "",
        "## Supersedes chain, oldest first",
        "- " + V1, "- " + V2 + " | supersedes: [[heat-pump-offer-v1]] | this page",
        "- " + V3 + " | supersedes: [[heat-pump-offer-v2]] | current", ""])


@pytest.mark.parametrize("name,slug", [pytest.param(n, s, id="query/page-by-" + i) for i, n, s in [
    ("slug", "soren-example", "soren-example"), ("title", "Søren Example", "soren-example"),
    ("title-folded", "  SØREN—example ", "soren-example"), ("title-decomposed", "Sample Bänk", None),
    ("alias", "s example", "soren-example"), ("punctuation", "Jane Doe supplier", "jane-doe"),
    ("slug-spaced", "Heat pump offer V3", "heat-pump-offer-v3"),
    ("path", "wiki/people/jane-doe.md", "jane-doe"), ("path-backslash", ".\\wiki\\people\\jane-doe.md", "jane-doe"),
    ("path-dot", "./wiki/people/jane-doe.md", "jane-doe"), ("no-letters", "?!", None),
    ("index", "index", None)]])
def test_page_name(name, slug, typed, ask):
    out = ask(typed, "--page", name)
    assert out.startswith("[[%s]] (" % slug) if slug else out == "no page named '%s'\n" % name


@pytest.mark.parametrize("asked,name,want", [pytest.param(a, n, w, id="query/may-mean-" + i) for i, a, n, w in [
    ("initial", "J. Doe", "Jane Doe", True), ("page-has-initial", "Jane Doe", "J. Doe", True),
    ("part", "Doe", "Jane Doe", True), ("page-is-part", "Jane Doe", "Doe", True),
    ("order", "Doe, Jane", "Jane Doe", True), ("order-and-initial", "DOE J", "Jane Doe", True),
    ("middle-name", "Jane Doe", "Jane Q. Doe", True), ("non-ascii", "Ø. Example", "Øjvind Example", True),
    ("other-surname", "J. Smith", "Jane Doe", False), ("other-initial", "K. Doe", "Jane Doe", False),
    ("other-first-name", "John Doe", "Jane Doe", False), ("misspelt", "Jane Do", "Jane Doe", False),
    ("initials-only", "J. D.", "Jane Doe", False), ("short-word-only", "Bo", "Bo Doe", False),
    ("one-initial-two-names", "J. J. Doe", "Jane Doe Smith", False),
    ("one-name-twice", "Doe Doe", "Jane Doe", False), ("initials-crossed", "J. John Doe", "J. Jane Doe", True),
    ("digit-no-initial", "Offer 2", "Offer 2026", False), ("nothing", "?!", "Jane Doe", False),
    ("page-nothing", "Jane Doe", "?!", False)]])
def test_may_mean(asked, name, want):
    assert query.may_mean(asked, name) is want


@pytest.mark.checks("query/candidates-by-every-name")
def test_candidates():
    w = _wiki(MODEL, ("jane-doe", {"title": "Supplier contact"}), ("b", {"title": "Jane Doe"}),
              ("c", {"title": "C", "aliases": ["Other", "Doe, Jane"]}), ("d", {"title": "John Smith"}))
    assert query.candidates(w, "J. Doe") == w.pages[:3]


@pytest.mark.checks("query/page-candidates")
def test_page_candidates(typed, ask):
    """No page has the name: those it may mean are listed, and not shown as found."""
    for name in ("J. Doe", "Jane"):
        assert ask(typed, "--page", name) == "no page named '%s'\n" % name + MAY_BE_JANE
    assert ask(typed, "--page", "J. Smith") == "no page named 'J. Smith'\n"


@pytest.mark.checks("query/page-candidates-capped")
def test_candidates_capped():
    pages = _wiki(MODEL, *(("doe-%02d" % i, {}) for i in range(12))).pages
    lines = query_view.no_page("Doe", pages)
    assert len(lines) == 13 and lines[-2:] == ["- [[doe-09]] (no type) wiki/doe-09.md: doe-09", "… 2 more"]
    assert query_view.no_page("Doe", pages[:10])[-1].startswith("- [[doe-09]]")


@pytest.mark.parametrize("name,want", [pytest.param(n, w, id="pagelib/fold-" + i) for i, n, w in [
    ("punctuation", " Jane_Doe  (CEO) & co. ", "jane doe ceo co"), ("casefold", "STRAßE", "strasse"),
    ("compatibility", "ﬁle Ｎo ２", "file no 2"), ("composed", "Bjo\u0308rn", "björn"),
    ("c", "C", "c"), ("c-plus-plus", "C++", "c++"), ("c-sharp", "(C#)", "c#"), ("sharp-number", "Offer #2", "offer 2"),
    ("plus-inside", "a+b c++11", "a b c 11"), ("plus-alone", "a ++ # b", "a b"), ("mark-kept", "क\u093f", "क\u093f"), ("none", "—?", "")]])
def test_fold(name, want):
    assert pagelib.fold(name) == want


@pytest.mark.checks("query/page-duplicates")
def test_duplicates(wiki, cli, ask):
    """Two pages answer to one name, an exact slug or not; a path picks one."""
    page(wiki, "people/jane-doe-2.md", "title: JANE DOE", "type: person")
    for name in ("Jane Doe", "jane-doe"):
        assert refused(cli, wiki, "--page", name) == (
            "query: 2 pages answer to '%s', likely duplicates (one alone: --page with its path):\n"
            "- [[jane-doe-2]] (person) wiki/people/jane-doe-2.md: JANE DOE\n"
            "- [[jane-doe]] (person) wiki/people/jane-doe.md: Jane Doe (supplier)\n" % name)
    assert ask(wiki, "--page", "wiki/people/jane-doe-2.md").startswith("[[jane-doe-2]]")


@pytest.mark.checks("query/page-related-both-ways")
def test_related(typed, ask):
    assert section(ask(typed, "--page", "heating"), "Related") == [
        "- [[financing]] (topic) wiki/topics/financing.md: Financing | on both pages",
        "- %s | on both pages" % V3,
        "- %s | listed there" % V2,
        "- [[example-heat-ab]] (organisation) wiki/organisations/example-heat-ab.md: Example Heat AB | listed there",
    ]


def _chain(w, slug):
    n = query.neighbourhood(w, w.at(slug).pages[0])
    return [(v.target.slug, "current" * v.current + "CYCLE" * v.cycle) for v in n.chain]


def _versions(**older):
    return _wiki(MODEL, *((n, {"supersedes": ["[[%s]]" % o for o in olds]}) for n, olds in older.items()))


@pytest.mark.checks("query/chain-cycle")
def test_cycle(wiki, ask):
    """A cycle ends and is marked; the page above it is the current one."""
    page(wiki, "offers/heat-pump-offer-v1.md", "type: offer", "supersedes:", '  - "[[heat-pump-offer-v2]]"')
    lines = section(ask(wiki, "--page", "heat-pump-offer-v3"), "Supersedes chain, oldest first")
    assert [ln.rsplit(" | ", 1)[1] for ln in lines] == ["CYCLE", "CYCLE", "current"]
    assert _chain(_versions(a=["a"]), "a") == [("a", "CYCLE")]
    assert _chain(_versions(a=["b"], b=["a"]), "a") == [("a", "CYCLE"), ("b", "CYCLE")]


@pytest.mark.checks("query/chain-branches")
def test_branches():
    """Every branch is there from every page of it, each before what replaces it."""
    w = _versions(z=[], b=["z"], a=["z", "gone"], c=["a", "b"], d=["b"], alone=[])
    want = [("gone", ""), ("z", ""), ("b", ""), ("a", ""), ("d", "current"), ("c", "current")]
    for slug in "zabcd":
        chain = _chain(w, slug)
        order = [s for s, _ in chain]
        assert sorted(chain) == sorted(want)
        assert all(order.index(o) < order.index(n) for n, o in ("bz", "az", "ca", "cb", "db"))
    assert _chain(w, "alone") == []


@pytest.mark.checks("query/page-odd-pages")
def test_odd_pages(wiki, ask):
    """A page without frontmatter, a missing target, a slug two pages
    share, plain text in a relation and a deprecated relation key."""
    write(wiki / "wiki" / "plain.md", "Only text.\n")
    assert ask(wiki, "--page", "plain") == "[[plain]] (no type) wiki/plain.md: plain\n"
    page(wiki, "offers/heating.md", "title: Heating offer", "type: offer", "supersedes: v0",
         "offered_by:", '  - "[[Nobody]]"', "about:", '  - "[[heating|Heat]]"', "date: 2026-01-01")
    out = ask(wiki, "--page", "Heating offer")
    assert out.startswith("note: `date` is deprecated, now `held_on`.\n[[heating]] (offer) wiki/offers/heating.md: "
                          "Heating offer\nsupersedes: v0\ndate: 2026-01-01\n")
    assert section(out, "Links to") == [
        "- offered_by: [[nobody]] (no such page)",
        ("- about: [[heating]] (offer) wiki/offers/heating.md: Heating offer or "
        "[[heating]] (topic) wiki/topics/heating.md: Heating")]


@pytest.mark.checks("query/page-links-index-and-log")
def test_index_and_log(wiki, ask):
    page(wiki, "topics/a.md", "type: topic", "related:", '  - "[[index]]"', '  - "[[log]]"')
    assert section(ask(wiki, "--page", "a"), "Related") == [
        "- [[index]] wiki/index.md | listed here", "- [[log]] wiki/log.md | listed here"]
    (wiki / "wiki" / "log.md").unlink()
    assert "- [[log]] (no such page) | listed here\n" in ask(wiki, "--page", "a")


@pytest.mark.checks("query/one-line-per-page")
def test_control_characters(wiki, cli, ask):
    """A file name or a value never breaks a line or reaches a terminal as a control."""
    model = _wiki(MODEL, ("a\nb", {"type": "x", "title": "T\r\x1b[2J\u2028\x85"}))
    lines = query_view.capped(query_view.found(query.find(model, Conditions(("x",), (), ()))))
    assert lines[1:] == ["- [[a\\nb]] (x) wiki/a\\nb.md: T\\r\\x1b[2J\\u2028\\x85"]
    assert query_view.duplicates("a\rb", model.pages).count("\n") == 1
    page(wiki, "topics/a.md", "title: A\x1b[31m", "type: topic")
    assert ask(wiki, "--page", "a").startswith("[[a]] (topic) wiki/topics/a.md: A\\x1b[31m\n")
    assert ask(wiki, "--page", "no\nbody") == "no page named 'no\\nbody'\n"
    assert "no question 'x\\ny'" in refused(cli, wiki, "--cq", "x\ny")
    if os.name != "nt":
        page(wiki, "topics/two\nlines.md", "type: topic")
        assert "- [[two\\nlines]] (topic) wiki/topics/two\\nlines.md: two\\nlines\n" in ask(wiki, "--type", "topic")


# --- without an ontology -----------------------------------------------------------

@pytest.mark.checks("query/untyped")
def test_untyped(untyped, ask):
    """Links are relations by their values, inverses `<-key`; names mean only themselves."""
    out = ask(untyped, "--page", "heat-pump-offer-v2")
    assert out.startswith(UNTYPED + V2)
    assert section(out, "Links to")[1] == "- supersedes: " + V1
    assert section(out, "Linked from") == ["- <-about: " + CALL[2:], "- <-supersedes: " + V3]
    assert len(section(out, "Supersedes chain, oldest first")) == 3
    assert ask(untyped, "--type", "meeting_note") == UNTYPED + "no pages\n"
    assert ask(untyped, "--where", "about:heating", "--type", "meeting") == UNTYPED + VISIT + " | about: [[heating]]\n"


@pytest.mark.checks("query/untyped-mixed-values")
def test_untyped_mixed():
    """One item that is no link makes the key a field."""
    w = _wiki(None, ("a", {"by": ["[[b]]", "text"], "of": "[[b]]", "sources": ["[[b]]"]}), ("b", {}))
    n = query.neighbourhood(w, w.pages[0])
    assert n.fields == (("by", ("[[b]]", "text")),) and [name for name, _ in n.outgoing] == ["of"]


@pytest.mark.checks("query/malformed-ontology")
def test_malformed(wiki, cli, ask):
    write(wiki / "ontology.md", "# Ontology\n")
    out = ask(wiki, "--where", "about:heating", "--type", "meeting")
    assert out == ("notice: ontology.md is malformed (problems: 1, listed by `{wiki} ontology show`) and not used: "
                   "a key that holds only [[links]] counts as a relation, `<-key` as its inverse.\n"
                   + VISIT + " | about: [[heating]]\n")
    assert refused(cli, wiki, "--cq", "why-chosen") == "query: no usable ontology.md, so no questions to run.\n"


@pytest.mark.checks("query/cq-unknown")
def test_cq_unknown(typed, cli):
    assert refused(cli, typed, "--cq", "who") == (
        "query: no question 'who'; the questions are: open-decisions, current-offers, supplier-offers, who-decided, "
        "why-chosen.\n")


# --- the summary ---------------------------------------------------------------------

@pytest.mark.checks("query/summary")
def test_summary(wiki, ask):
    write(wiki / "templates" / "offer.md", "---\ntype: offer\nstatus_as_of: YYYY-MM-DD\n---\n")
    write(wiki / "templates" / "old" / "note.md", "---\nstatus_as_of: YYYY-MM-DD\n---\n")
    write(wiki / "wiki" / "plain.md", "Only text.\n")
    page(wiki, "topics/extra.md", "type: meeting", "about:", '  - "[[nowhere]]"', '  - "[[plain]]"', '  - "[[index]]"')
    out = ask(wiki, "--summary")
    assert out.startswith("Pages: 19. Types: 6.\n\n## no type: 1\n- folders: wiki 1\n- keys: none\n\n## decision: 3\n")
    assert out.split("## meeting: ")[1].split("\n\n")[0] == "\n".join([
        "3", "- folders: wiki/meetings 2, wiki/topics 1",
        "- keys: about 3, type 3, created 2, held_on 2, related 2, sources 2, title 2, updated 2",
        "- `about` links to: offer 2, no page 1, no type 1, topic 1, wiki/index.md 1", "- `related` links to: meeting 2"])
    assert out.endswith("\nTemplates with `status_as_of`: offer.\n")


@pytest.mark.checks("query/summary-unread-keys")
def test_summary_unread(wiki, ask):
    page(wiki, "topics/a.md", "type: topic", "Due date: 1", "\u00e9: 2")
    page(wiki, "topics/b.md", "type: topic", "Due date: 1", "Due date: 2")
    page(wiki, "topics/c.md", "type: topic", "Due date: 1")
    # Second, so that a summary too long to show in full still has it.
    assert ask(wiki, "--summary").split("\n")[1:3] == [
        ("Keys not read (a key may hold only A-Z, a-z, 0-9, _ and -, with the colon right after it): "
         "`Due date` 3, `\u00e9` 1."), ""]


# --- arguments -------------------------------------------------------------------------

@pytest.mark.parametrize("args", [pytest.param(a, id="query/usage-" + n) for n, a in [
    ("none", []), ("unknown", ["--all"]), ("operand", ["offer"]), ("no-value", ["--type"]),
    ("option-as-value", ["--type", "--has"]), ("empty-value", ["--page", ""]), ("equals", ["--type=offer"]),
    ("where-no-colon", ["--where", "status"]), ("where-no-field", ["--where", ":open"]),
    ("where-no-value", ["--where", "status:"]), ("type-twice", ["--type", "offer", "--type", "topic"]),
    ("page-twice", ["--page", "a", "--page", "b"]), ("page-and-type", ["--page", "a", "--type", "offer"]),
    ("cq-and-page", ["--cq", "a", "--page", "b"]), ("summary-and-has", ["--summary", "--has", "role"]),
    ("summary-value", ["--summary", "offer"]),
    ("where-unquoted-space", ["--where", "role:project", "manager"]),
    ("where-two-fields", ["--where", "status:open", "role:x"]), ("where-second-empty", ["--where", "status:open", "status:"]),
    ("where-field-not-repeated", ["--where", "status:open", ":dropped"]),
    ("type-without-where", ["--type", "decision", "status:open"]),
    ("type-twice-any-of", ["--type", "offer", "topic", "--type", "decision"]),
    ("type-empty-word", ["--type", "offer", ""]), ("has-two", ["--has", "role", "about"]),
    ("page-two-words", ["--page", "Jane", "Doe"]), ("cq-two", ["--cq", "a", "b"])]])
def test_usage(args, typed, cli):
    r = cli("query", *args, cwd=typed)
    assert (r.rc, r.out, r.err) == (2, b"", USAGE)


@pytest.mark.checks("query/value-from-file")
def test_at_file(wiki, cli, ask):
    write(wiki / "work" / "q.txt", "Jane Doe (supplier) & co.\n")
    assert ask(wiki, "--page", "@work/q.txt") == "no page named 'Jane Doe (supplier) & co.'\n" + MAY_BE_JANE
    write(wiki / "work" / "w.txt", "role:sales contact\n")
    assert ask(wiki, "--where", "@work/w.txt").startswith("- [[jane-doe]] (person)")
    write(wiki / "work" / "v.txt", "role:project manager\n")
    assert ask(wiki, "--where", "@work/w.txt", "@work/v.txt").count("(person)") == 2
    write(wiki / "work" / "w.txt", "role\n")
    assert cli("query", "--where", "@work/w.txt", cwd=wiki).rc == 2
    assert refused(cli, wiki, "--page", "@../x") == (
        "query: '@../x': a file argument is a relative path below the wiki, without '.' or '..' segments.\n")


@pytest.mark.checks("query/outside-git")
def test_outside_git(tmp_path, cli):
    assert refused(cli, tmp_path, "--summary") == "query: not inside a git repo; run from a wiki.\n"


@pytest.mark.boundary("query/boundary-call-form", "a quoted space and non-ASCII text in an argument and in the output")
@pytest.mark.checks("query/page-non-ascii")
def test_non_ascii(typed, ask):
    out = ask(typed, "--page", "Søren Example")
    assert out.startswith("[[soren-example]] (person) wiki/people/soren-example.md: Søren Example\n")
