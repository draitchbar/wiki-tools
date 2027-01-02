"""`wiki.py ontology check`: each finding, planted in a copy of the clean wiki
in tests/ontology-wiki, with its severity; named pages; the history of
ontology.md; and the part of it lint shows (lint's whole report with an
ontology is in test_lint.py).

Page findings are read from the functions, without git. The history cases
share one repository that a single `git fast-import` builds, a branch per
case, and only point HEAD at theirs."""

import json
import subprocess

import pytest
from wikiplugin.ontology import check as ontology_check
from wikiplugin.ontology import filters as ontology_filters
from wikiplugin.ontology import history as ontology_history
from wikiplugin.ontology import ontology
from wikiplugin.shared import pagelib

from conftest import TESTS, copytree, git, posix, write
from test_ontology import document, garden

WIKI = TESTS / "ontology-wiki"
TEXT = (WIKI / "ontology.md").read_text(encoding="utf-8")
DATA = json.loads(TEXT.split("```json\n")[1].split("```")[0])
LOG = (WIKI / "wiki/log.md").read_text(encoding="utf-8")

LOAN, V1, V2, V3 = ("decisions/choose-loan.md", "offers/heat-pump-offer-v1.md", "offers/heat-pump-offer-v2.md",
                    "offers/heat-pump-offer-v3.md")
KITCHEN, JANE, VISIT, CALL = ("offers/kitchen-offer.md", "people/jane-doe.md", "meetings/site-visit.md",
                              "meetings/heat-pump-call.md")


def model_text(**edits):
    """An ontology.md with top-level keys of the example's data replaced."""
    return "# Ontology\n\n```json\n%s\n```\n" % json.dumps({**DATA, **edits})


@pytest.fixture
def wiki(tmp_path):
    w = copytree(WIKI, tmp_path / "wiki")
    git(w, "init", "-q")
    return w


def edit(w, page, *changes):
    """Replace text in a page, each old text there exactly once."""
    f = w / "wiki" / page
    text = f.read_text(encoding="utf-8")
    for old, new in changes:
        assert text.count(old) == 1, (page, old)
        text = text.replace(old, new)
    write(f, text)


def page(page_type, *lines, title="New"):
    return "\n".join(["---", "title: " + title, "type: " + page_type, "sources:", '  - "User statement (2026-01-01)"', "created: 2026-01-01",
                      "updated: 2026-01-01", *lines, "---", "", "Text.", ""])


def found(w):
    """(severity, title, text) of every page finding, in order."""
    root = posix(w)
    return [(*f.kind, f.text) for f in
            ontology_check.page_findings(root, ontology.load(root), ontology_check.read_texts(root))]


REQUIRED = ("ERROR", "missing fields the page type requires")
RELATION = ("ERROR", "bad relations")
TARGET = ("ERROR", "relations to no page")
BUILTIN = ("ERROR", "missing fields every page has")
TYPE = ("ERROR", "page type not in the data model")
SAME_NAME = ("ERROR", "pages of one type with the same name")
CYCLE = ("ERROR", "supersedes cycles")
WAITS = ("WARN", "missing required fields that wait for an open question")
DEPRECATED = ("WARN", "deprecated terms in use (`{wiki} ontology migrate`)")
UNDECLARED = ("WARN", "fields not declared for the page type")
VALUE = ("WARN", "values of the wrong kind")
REPEATED = ("WARN", "links in `related` that a relation of the page has")
# The clean wiki's one question that filters on an optional term, and means it.
NOTE = ("### INFO: questions whose filter may miss pages (1)\n\n- `who-decided` leaves out each `decision` page without "
        "`decided_by` (optional for the type); fine if the question means that\n\n")
SHAPE = '`%s` must be a block list of quoted links: `%s:`, then a line `  - "[[<page>]]"` for each'


@pytest.mark.checks("ontology-check/clean")
def test_clean(wiki):
    assert found(wiki) == []


ABOUT = 'about:\n  - "[[financing]]"'

ONE_PAGE = [
    ("no-frontmatter", LOAN, [("---\ntitle", "title")], (*TYPE, "no YAML frontmatter")),
    ("byte-order-mark", LOAN, [("---\ntitle", "\ufeff---\ntitle")], (*TYPE, "no YAML frontmatter")),
    ("missing-title", LOAN, [("title: Choose the loan", "title:")], (*BUILTIN, "missing `title`")),
    ("missing-built-in", LOAN, [("title: Choose the loan\n", ""), ("created: 2026-08-25\nupdated: 2026-08-25\n", ""),
                                ('sources:\n  - "User statement (2026-08-25)"\n', "")],
     (*BUILTIN, "missing `title`, `sources`, `created`, `updated`")),
    ("sources-empty", LOAN, [('sources:\n  - "User statement (2026-08-25)"', "sources: []")],
     (*VALUE, "`sources` is empty; every claim is uncited")),
    ("created-placeholder", LOAN, [("created: 2026-08-25", "created: YYYY-MM-DD")],
     (*VALUE, "`created` is not a YYYY-MM-DD date")),
    ("updated-no-such-day", LOAN, [("updated: 2026-08-25", "updated: 2026-13-01")],
     (*VALUE, "`updated` is not a YYYY-MM-DD date")),
    ("optional-field-nested-map", LOAN, [("decided_on: 2026-08-25", "decided_on:\n  a: b")],
     (*VALUE, "`decided_on` holds a map, which no field kind is")),
    ("no-type", LOAN, [("type: decision\n", "")], (*TYPE, "no `type:`")),
    ("empty-type", LOAN, [("type: decision", "type:")], (*TYPE, "no `type:`")),
    ("unclosed", LOAN, [("2026-08-25\n---", "2026-08-25")],
     (*TYPE, "its frontmatter has no closing `---` line")),
    ("unknown-type", LOAN, [("type: decision", "type: Decision")],
     (*TYPE, "no type `Decision`; the types are `person`, `organisation`, `offer`, `decision`, `meeting`, `topic`")),
    ("field-as-type", LOAN, [("type: decision", "type: date")],
     (*TYPE, "no type `date`; the types are `person`, `organisation`, `offer`, `decision`, `meeting`, `topic`")),
    ("required-missing", LOAN, [("status: decided\n", ""), ("status_as_of: 2026-08-25", "status_as_of:")],
     (*REQUIRED, "missing or empty `status`, `status_as_of`, required for type `decision`")),
    ("required-relation-empty", KITCHEN, [('offered_by:\n  - "[[example-kitchens]]"', "offered_by: []")],
     (*REQUIRED, "missing or empty `offered_by`, required for type `offer`")),
    ("optional-relation-empty", LOAN, [(ABOUT, "about:")], None),
    ("relation-scalar", LOAN, [(ABOUT, 'about: "[[financing]]"')], (*RELATION, SHAPE % ("about", "about"))),
    ("relation-inline", LOAN, [(ABOUT, 'about: ["[[financing]]"]')], (*RELATION, SHAPE % ("about", "about"))),
    ("relation-inline-map", LOAN, [(ABOUT, 'about: {a: "[[financing]]"}')], (*RELATION, SHAPE % ("about", "about"))),
    ("relation-nested-map", LOAN, [(ABOUT, 'about:\n  a: "[[financing]]"')], (*RELATION, SHAPE % ("about", "about"))),
    ("relation-unquoted", LOAN, [(ABOUT, "about:\n  - [[financing]]")], (*RELATION, SHAPE % ("about", "about"))),
    ("relation-text", LOAN, [(ABOUT, 'about:\n  - "[[financing]]"\n  - "heating"')],
     (*RELATION, SHAPE % ("about", "about"))),
    ("relation-heading-only", LOAN, [(ABOUT, 'about:\n  - "[[#Costs]]"')], (*RELATION, SHAPE % ("about", "about"))),
    ("relation-alias-path", LOAN, [(ABOUT, 'about:\n  - "[[wiki/topics/financing#Loan|the loan]]"')], None),
    ("target-type", LOAN, [(ABOUT, 'about:\n  - "[[jane-doe]]"')],
     (*RELATION, "`about` links to `[[jane-doe]]` of type `person`, but takes only `offer`, `topic`")),
    ("target-same-type", V2, [('supersedes:\n  - "[[heat-pump-offer-v1]]"', 'supersedes:\n  - "[[choose-loan]]"')],
     (*RELATION, "`supersedes` links to `[[choose-loan]]` of type `decision`, but takes only `offer`")),
    ("target-missing", LOAN, [(ABOUT, 'about:\n  - "[[nowhere]]"')],
     (*TARGET, "`about` links to `[[nowhere]]`, no such page")),
    ("target-index", LOAN, [(ABOUT, 'about:\n  - "[[index]]"')],
     (*RELATION, "`about` links to `[[index]]`, which has no page type")),
    ("target-itself", V1, [("status: dropped", 'supersedes:\n  - "[[heat-pump-offer-v1]]"\nstatus: dropped')],
     (*RELATION, "`supersedes` links to `[[heat-pump-offer-v1]]`, the page itself")),
    ("inverse-key", JANE, [("role:", 'offers:\n  - "[[kitchen-offer]]"\nrole:')],
     (*RELATION, ("`offers` is only the inverse name of `offered_by`: remove it here and write `offered_by` on the "
                 "other page"))),
    ("related-repeats-relation", LOAN, [('related:\n', 'related:\n  - "[[topics/Financing#Loan|the loan]]"\n')],
     (*REPEATED, "`[[financing]]` is in `about`: remove it from `related`")),
    ("related-repeats-inline", KITCHEN, [("related: []", 'related: ["[[example-kitchens]]", "[[heating]]"]')],
     (*REPEATED, "`[[example-kitchens]]` is in `offered_by`: remove it from `related`")),
    ("undeclared", JANE, [("role:", "tags: [a]\nheld_on: 2026-01-01\nrole:")],
     (*UNDECLARED, "`tags`, `held_on` not declared for type `person`")),
    ("date-kind", LOAN, [("decided_on: 2026-08-25", "decided_on: 2026-02-30")],
     (*VALUE, "`decided_on` is `2026-02-30`, not a YYYY-MM-DD date")),
    ("date-compact", LOAN, [("decided_on: 2026-08-25", "decided_on: 20260825")],
     (*VALUE, "`decided_on` is `20260825`, not a YYYY-MM-DD date")),
    ("enum-value", LOAN, [("status: decided", "status: maybe")],
     (*VALUE, "`status` is `maybe`, not one of `open`, `decided`, `dropped`")),
    ("scalar-as-list", JANE, [("role: sales contact", "role:\n  - sales\n  - contact")],
     (*VALUE, "`role` must be one value, not a list")),
    ("deprecated-value", LOAN, [("status: decided", "status: pending")],
     (*DEPRECATED, "value `pending` of `status` is deprecated, use `open`")),
    # The old key's value counts for the required new one.
    ("deprecated-field", VISIT, [("held_on:", "date:")], (*DEPRECATED, "field `date` is deprecated, use `held_on`")),
    ("deprecated-type", VISIT, [("type: meeting", "type: meeting_note"), ("held_on:", "date:")],
     (*DEPRECATED, "type `meeting_note` is deprecated, use `meeting`; field `date` is deprecated, use `held_on`")),
    ("deprecated-type-lacks", VISIT, [("type: meeting", "type: meeting_note"), ("held_on:", "place:")],
     (*DEPRECATED, ("type `meeting_note` is deprecated, use `meeting` (which also requires `held_on` and doesn't "
                   "declare `place`)"))),
]


@pytest.mark.parametrize("name,changes,want", [pytest.param(*c, id="ontology-check/" + n) for n, *c in ONE_PAGE])
def test_one_page(name, changes, want, wiki):
    edit(wiki, name, *changes)
    assert found(wiki) == ([(want[0], want[1], "- `%s`: %s" % (name, want[2]))] if want else [])


@pytest.mark.checks("ontology-check/list-as-scalar", "ontology-check/dropped-terms", "ontology-check/unlisted-builtins")
def test_other_model(wiki):
    """A list field; terms dropped without a replacement; as_of needs no
    declaration."""
    old = {"kind": "type", "replaced_by": None, "since": 3, "reason": "r"}
    write(wiki / "ontology.md", model_text(
        fields={**DATA["fields"], "phones": {"kind": "list"}},
        types={**DATA["types"], "topic": {**DATA["types"]["topic"], "optional": ["phones"]}},
        deprecated={**DATA["deprecated"], "memo": old, "Due-Date": {**old, "kind": "field"}}))
    edit(wiki, "topics/heating.md", ("created:", "phones: 1\nDue-Date: 2026-01-01\nas_of: 2026-01-01\ncreated:"))
    # A target of a dropped type is no fault of the page that links to it.
    edit(wiki, "topics/financing.md", ("type: topic", "type: memo\nanything: x"))
    assert found(wiki) == [
        (*DEPRECATED, "- `topics/financing.md`: type `memo` is deprecated with no replacement"),
        (*DEPRECATED, "- `topics/heating.md`: field `Due-Date` is deprecated with no replacement"),
        (*VALUE, "- `topics/heating.md`: `phones` must be a list")]


@pytest.mark.checks("ontology-check/waits-for-question", "ontology-check/conflict-question-no-excuse",
                    "ontology-check/answered-question-no-excuse", "ontology-check/built-in-no-excuse")
def test_open_question(wiki):
    """A missing required field is a warning while an open `unclear` or
    `filing` question is marked on the page, an error again without."""
    edit(wiki, LOAN, ("status: decided\n", ""), ("is accepted.", "is accepted. ^[open: q-2026-10-01-loan]"))
    error = [(*REQUIRED, "- `%s`: missing or empty `status`, required for type `decision`" % LOAN)]
    assert found(wiki) == error
    for kind, want in (
            ("unclear", [(*WAITS, "- `%s`: required `status` missing while q-2026-10-01-loan is open" % LOAN)]),
            ("filing", [(*WAITS, "- `%s`: required `status` missing while q-2026-10-01-loan is open" % LOAN)]),
            ("conflict", error)):
        write(wiki / "open-questions.md", "### q-2026-10-01-loan\n- kind: %s\n- raised: 2026-10-01, raw\n" % kind)
        assert found(wiki) == want, kind
    edit(wiki, LOAN, ("title: Choose the loan\n", ""), ("status_as_of", "status: open\nstatus_as_of"))
    write(wiki / "open-questions.md", "### q-2026-10-01-loan\n- kind: unclear\n- raised: 2026-10-01, raw\n")
    assert found(wiki) == [(*BUILTIN, "- `%s`: missing `title`" % LOAN)]


@pytest.mark.checks("ontology-check/ambiguous-target")
def test_ambiguous_target(wiki):
    write(wiki / "wiki/offers/old/Kitchen-Offer.md", page(
        "topic", title="Another"))
    assert found(wiki) == [(*RELATION, ("- `decisions/choose-kitchen.md`: `about` links to `[[kitchen-offer]]`, which is "
                                       "ambiguous: `offers/kitchen-offer.md`, `offers/old/Kitchen-Offer.md`"))]


@pytest.mark.checks("ontology-check/supersedes-cycle", "ontology-check/supersedes-two-cycles",
                    "ontology-check/supersedes-self-no-cycle")
def test_cycles(wiki):
    edit(wiki, V1, ("status: dropped", 'supersedes:\n  - "[[heat-pump-offer-v3]]"\nstatus: dropped'))
    edit(wiki, LOAN, ("status: decided", 'supersedes:\n  - "[[choose-kitchen]]"\n  - "[[choose-loan]]"\nstatus: decided'))
    edit(wiki, "decisions/choose-kitchen.md", ("status: open", 'supersedes:\n  - "[[choose-loan]]"\nstatus: open'))
    got = found(wiki)
    assert [f[2] for f in got if f[:2] == RELATION] == ["- `%s`: `supersedes` links to `[[choose-loan]]`, the page itself"
                                                        % LOAN]
    assert sorted(f[2] for f in got if f[:2] == CYCLE) == [
        "- `decisions/choose-kitchen.md` -> `%s` -> `decisions/choose-kitchen.md`" % LOAN,
        "- `%s` -> `%s` -> `%s` -> `%s`" % (V1, V3, V2, V1)]
    # The two decisions had each other in `related`.
    assert [f[2] for f in got if f[:2] == REPEATED] == [
        "- `decisions/choose-kitchen.md`: `[[choose-loan]]` is in `supersedes`: remove it from `related`",
        "- `%s`: `[[choose-kitchen]]` is in `supersedes`: remove it from `related`" % LOAN]
    assert len(got) == 5


@pytest.mark.checks("ontology-check/cycles-share-a-page", "ontology-check/cycles-share-an-edge")
def test_cycles_that_overlap(wiki, cli):
    """Every page on a cycle is in some finding; a page that only leads to
    one is in none."""
    below = {"aa": "bb cc", "bb": "aa dd", "cc": "aa", "dd": "aa", "ee": "aa"}
    for name, targets in below.items():
        write(wiki / f"wiki/topics/{name}.md", page("topic", "supersedes:", *('  - "[[%s]]"' % t for t in targets.split()),
                                                    title=name))
    for name in below:
        rc, out, _ = check(cli, wiki, f"wiki/topics/{name}.md")
        assert (rc, "supersedes cycles" in out) == ((0, False) if name == "ee" else (1, True)), (name, out)


@pytest.mark.checks("ontology-check/target-unknown-type", "ontology-check/target-without-type",
                    "ontology-check/target-type-shown-once")
def test_target_without_live_type(wiki, cli):
    """An error of the linking page when only that is checked; the target's
    own finding, and no second one, when that is shown."""
    heating = "wiki/topics/heating.md"
    for old, new, what, own in (
            ("type: topic\n", "type: subject\n", "of type `subject`, not in the data model", "no type `subject`"),
            ("type: subject\n", "", "without a type", "no `type:`")):
        edit(wiki, "topics/heating.md", (old, new))
        link = "- `%s`: `about` links to `[[heating]]` %s\n" % (VISIT, what)
        rc, out, _ = check(cli, wiki, "wiki/" + VISIT)
        assert rc == 1 and link in out and out.endswith("Errors: 1. Warnings: 0.\n"), out
        for args in ((), ("wiki/" + VISIT, heating)):
            rc, out, _ = check(cli, wiki, *args)
            assert rc == 1 and own in out and "Errors: 1. " in out and "[[heating]]" not in out, out
    root = posix(wiki)
    assert ontology_check.lint_sections(root, ontology_check.read_texts(root)).errors == 0


@pytest.mark.parametrize("new,names", [
    pytest.param(page("person", "role: x", title="JANE  DOE"), "jane doe", id="ontology-check/same-title-alias"),
    pytest.param(page("person", "role: x", "aliases: [Q, jane_doe supplier]"), "jane doe supplier",
                 id="ontology-check/same-alias-title"),
    pytest.param(page("person", "role: x", "aliases: So\u0308ren example", title="Ｓøren-Example"), "søren example",
                 id="ontology-check/same-title-non-ascii"),
])
def test_same_name(new, names, wiki):
    write(wiki / "wiki/people/new.md", new)
    other = "people/soren-example.md" if "ø" in names else JANE
    first, second = sorted((other, "people/new.md"))
    assert found(wiki) == [(*SAME_NAME, "- `%s`, `%s`: same name `%s` for type `person`; merge them, or give two things "
                                        "distinguishing titles, aliases and file names" % (first, second, names))]


@pytest.mark.checks("ontology-check/same-slug", "ontology-check/same-name-other-type", "ontology-check/same-name-old-type")
def test_same_name_types(wiki):
    """The same name in another type is fine; a deprecated type is its replacement."""
    write(wiki / "wiki/organisations/jane.md", page("organisation", title="Jane Doe"))
    assert found(wiki) == []
    write(wiki / "wiki/meetings/old/SITE-visit.md", page("meeting_note", "held_on: 2026-01-01", title="Other"))
    assert [f[2].split(" for ")[0] for f in found(wiki) if f[:2] == SAME_NAME] == [
        "- `meetings/old/SITE-visit.md`, `meetings/site-visit.md`: same name `site visit`"]


@pytest.mark.parametrize("name,want", [pytest.param(n, w, id="ontology-check/fold-" + i) for i, n, w in (
    ("spaces-hyphens", "  Jane-Doe_(CEO) ", "jane doe ceo"), ("casefold", "STRASSE Straße", "strasse strasse"),
    ("compatibility", "Ｆｕｌｌ ①", "full 1"), ("decomposed", "Cafe\u0301", "café"),
    ("mark-kept", "नमस्ते", "नमस्ते"), ("nothing-left", "--- …", ""), ("lone-surrogate", "a\udcffb", "a b"))])
def test_fold(name, want):
    assert pagelib.fold(name) == want


# --- the command ---------------------------------------------------------------

def check(cli, w, *args):
    r = cli("ontology", "check", *args, cwd=w)
    return r.rc, r.out.decode("utf-8"), r.err.decode("utf-8")


@pytest.mark.checks("ontology-check/report-form", "ontology-check/no-commits")
def test_report(wiki, cli):
    """Lint's section form, errors first; a repository without a commit."""
    edit(wiki, LOAN, ("status: decided", "status: maybe"), (ABOUT, 'about:\n  - "[[nowhere]]"'))
    assert check(cli, wiki) == (1, (
        "### ERROR: relations to no page (1)\n\n- `%s`: `about` links to `[[nowhere]]`, no such page\n\n"
        "### WARN: values of the wrong kind (1)\n\n- `%s`: `status` is `maybe`, not one of `open`, `decided`, "
        "`dropped`\n\n%sErrors: 1. Warnings: 1.\n" % (LOAN, LOAN, NOTE)), "")


@pytest.mark.checks("ontology-check/clean-exit", "ontology-check/warnings-exit", "ontology-check/filter-note",
                    "ontology-check/filter-note-named")
def test_exit_without_errors(wiki, cli):
    """The note about a question's filter counts as nothing, and a check of
    named pages leaves it out."""
    assert check(cli, wiki) == (0, NOTE + "Errors: 0. Warnings: 0.\n", "")
    assert check(cli, wiki, "wiki/" + LOAN) == (0, "Errors: 0. Warnings: 0.\n", "")
    edit(wiki, LOAN, ("status: decided", "status: maybe"))
    rc, out, _ = check(cli, wiki, "wiki/" + LOAN)
    assert rc == 0 and out.endswith("\n\nErrors: 0. Warnings: 1.\n")


@pytest.mark.checks("ontology-check/no-ontology", "ontology-check/no-ontology-named")
def test_no_ontology(wiki, cli):
    (wiki / "ontology.md").unlink()
    for args in ((), ("wiki/nope.md",)):
        assert check(cli, wiki, *args) == (0, "ontology: no ontology.md; nothing to check.\n", "")


@pytest.mark.checks("ontology-check/malformed", "ontology-check/malformed-many")
def test_malformed(wiki, cli):
    """One error, whatever is wrong with the pages."""
    edit(wiki, LOAN, ("status: decided", "status: maybe"))
    write(wiki / "ontology.md", "# Ontology\n")
    assert check(cli, wiki) == (1, ("### ERROR: ontology.md malformed (1)\n\n- must hold exactly one ```json block, not 0\n\n"
                                   "Errors: 1. Warnings: 0.\n"), "")
    write(wiki / "ontology.md", model_text(version=0, extra=1))
    rc, out, _ = check(cli, wiki, "wiki/" + LOAN)
    assert rc == 1 and out.endswith("Errors: 1. Warnings: 0.\n")
    assert "malformed (1)\n\n- 2 problems:\n  - extra: unknown key" in out and "\n  - version: must be" in out


@pytest.mark.checks("ontology-check/named-only-theirs", "ontology-check/named-against-all",
                    "ontology-check/named-no-history", "ontology-check/named-spellings")
def test_named_pages(wiki, cli):
    """Only the named pages' findings, each page seen against the whole
    wiki; no history, no templates."""
    edit(wiki, V3, ("status: decided", "status: maybe"))
    edit(wiki, LOAN, (ABOUT, 'about:\n  - "[[jane-doe]]"'))
    write(wiki / "wiki/people/søren (2).md", page("person", "role: x", title="Jane Doe"))
    write(wiki / "templates/nope.md", "Text\n")
    write(wiki / "wiki/log.md", "# Log\n")
    write(wiki / "work/arg.txt", "wiki/people/søren (2).md\n")
    assert check(cli, wiki, "wiki/" + KITCHEN) == (0, "Errors: 0. Warnings: 0.\n", "")
    for arg in ("wiki/" + LOAN, "wiki\\" + LOAN.replace("/", "\\"), "./wiki/" + LOAN, LOAN):
        rc, out, _ = check(cli, wiki, arg)
        assert rc == 1 and "of type `person`" in out and out.endswith("Errors: 1. Warnings: 0.\n"), arg
        assert "maybe" not in out
    for arg in ("@work/arg.txt", "wiki/" + JANE):
        rc, out, _ = check(cli, wiki, arg)
        assert rc == 1 and "- `%s`, `people/søren (2).md`: same name `jane doe`" % JANE in out, arg
    rc, out, _ = check(cli, wiki, "wiki/" + LOAN, "wiki/" + V3)
    assert out.endswith("Errors: 1. Warnings: 1.\n")


@pytest.mark.parametrize("arg", [pytest.param(a, id="ontology-check/refused-" + i) for i, a in (
    ("missing", "wiki/offers/nope.md"), ("index", "wiki/index.md"), ("outside", "templates/offer.md"),
    ("dots", "wiki/../wiki/offers/kitchen-offer.md"))])
def test_no_such_page(arg, wiki, cli):
    assert check(cli, wiki, "wiki/" + KITCHEN, arg) == (
        1, "", "ontology: no such page: '%s' (a page is a path such as 'wiki/offers/x.md').\n" % arg)


@pytest.mark.checks("ontology-check/templates")
def test_templates(wiki):
    write(wiki / "templates/offer.md", "---\ntitle: x\n---\nBody\n")
    write(wiki / "templates/note.md", "Body\n")
    write(wiki / "templates/meeting_note.md", "Body\n")
    root = posix(wiki)
    assert [(f.kind.severity, f.text) for f in ontology_check._templates(root, ontology.load(root))] == [
        ("WARN", ("- `templates/meeting_note.md`: `meeting_note` is no live type; `templates/meeting.md` is its "
                 "replacement's")),
        ("WARN", "- `templates/note.md`: `note` is no live type"),
        ("WARN", "- `templates/offer.md`: has frontmatter; with an ontology.md a template holds the body only")]


@pytest.mark.checks("ontology-check/lint-leaves-out", "ontology-check/lint-status-types", "ontology-check/lint-none",
                    "ontology-check/lint-malformed")
def test_lint_sections(wiki):
    """Without what lint reports itself (a page without a type, a missing
    target, a bad status_as_of date) and the note about a question's filter."""
    edit(wiki, LOAN, ("type: decision\ns", "s"), ("created: 2026-08-25\n", ""))
    edit(wiki, KITCHEN, ("status_as_of: 2026-09-10", "status_as_of: soon"), ("example-kitchens", "nowhere"))
    root = posix(wiki)
    texts = ontology_check.read_texts(root)
    part = ontology_check.lint_sections(root, texts)
    assert part == ([], 0, 0, 0, frozenset())  # both types with a status_as_of require it
    assert len(ontology_check.page_findings(root, ontology.load(root), texts)) == 4
    write(wiki / "ontology.md", "x\n")
    part = ontology_check.lint_sections(root, texts)
    assert part.lines[1] == "### ERROR: ontology.md malformed (1)" and part[1:] == (1, 0, 0, None)
    (wiki / "ontology.md").unlink()
    assert ontology_check.lint_sections(root, texts) == ([], 0, 0, 0, None)


# --- format 2 ------------------------------------------------------------------

def garden_found(tmp_path, pages, *edits):
    """(severity, title, text) of the findings for these pages of the garden
    model, each page's slug -> (type, its lines)."""
    model = ontology.parse(document(json.dumps(garden(*edits))))
    texts = {f"{slug}.md": page(kind, *lines, title=slug) for slug, (kind, lines) in pages.items()}
    return [(*f.kind, f.text) for f in ontology_check.page_findings(posix(tmp_path), model, texts)]


def on_p(*want):
    return [(*kind, f"- `p.md`: {text}") for kind, text in want]


def gone(key, page_type):
    return f"field `{key}` is deprecated with no replacement for {page_type}"


PLANT, TASK = "`plant_status`", "`task_status`"
SWAPPED = ("deprecated.status.replaced_by", {"plant": "task_status", "task": "plant_status"})


def misfit(key, page_type, term):
    return (f"field `{key}` is deprecated, whose replacement for type `{page_type}`, {term}, the type doesn't list: "
            "correct `deprecated.status.replaced_by`")


def lacks(names, page_type):
    return f"missing or empty {names}, required for type `{page_type}`"


@pytest.mark.parametrize("kind,lines,want", [
    # The old key counts for the field that the page's type requires.
    pytest.param("plant", ["status: sown"], [(DEPRECATED, "field `status` is deprecated, use `plant_status`")],
                 id="named-type"),
    pytest.param("task", ["status: open", "season:", "  - spring"],
                 [(DEPRECATED, "field `status` is deprecated, use `task_status`")], id="other-named-type"),
    pytest.param("plant", ["state: sown"], [(DEPRECATED, "field `state` is deprecated, use `plant_status`")],
                 id="chain-into-split"),
    pytest.param("bed", ["status: sown"], [(DEPRECATED, gone("status", "type `bed`"))], id="unnamed-type"),
    pytest.param("job", ["status: pending", "season: [spring]"], [
        (DEPRECATED, ("type `job` is deprecated, use `task`; field `status` is deprecated, use `task_status`; "
                      "value `pending` of `status` is deprecated, use `open`"))], id="renamed-type"),
    pytest.param("memo", ["status: sown"], [
        (DEPRECATED, "type `memo` is deprecated with no replacement; " + gone("status", "type `memo`"))],
        id="dropped-type"),
    pytest.param("shrub", ["status: sown"], [
        (TYPE, "no type `shrub`; the types are `plant`, `task`, `rule`, `bed`"),
        (DEPRECATED, gone("status", "type `shrub`"))], id="unknown-type"),
    pytest.param("", ["status: sown"], [(TYPE, "no `type:`"), (DEPRECATED, gone("status", "a page without a type"))],
                 id="no-type"),
    # Values of the new field, while still under the old key.
    pytest.param("plant", ["status: dead"],
                 [(DEPRECATED, "field `status` is deprecated, use `plant_status`"),
                  (VALUE, "`status` is `dead`, not one of `sown`, `growing`, `gone`")], id="old-key-wrong-value"),
    pytest.param("plant", ["status: [sown]"],
                 [(DEPRECATED, "field `status` is deprecated, use `plant_status`"),
                  (VALUE, "`status` must be one value, not a list")], id="old-key-wrong-kind"),
    pytest.param("plant", ["plant_status: sown", "season: [spring, sumer, wintr, sumer]"],
                 [(VALUE, "`season` holds `sumer`, `wintr`, not among `spring`, `summer`, `autumn`")],
                 id="list-wrong-items"),
    pytest.param("plant", ["plant_status: sown", "season:", "  - Spring", "  - fall", "  - fall"],
                 [(DEPRECATED, "value `fall` of `season` is deprecated, use `autumn`"),
                  (VALUE, "`season` holds `Spring`, not among `spring`, `summer`, `autumn`")], id="list-replaced-item"),
    pytest.param("plant", ["plant_status: sown", "season: fall"],
                 [(DEPRECATED, "value `fall` of `season` is deprecated, use `autumn`"),
                  (VALUE, "`season` must be a list")], id="list-as-scalar"),
    pytest.param("plant", ["plant_status: sown", "season: []"], [], id="list-empty"),
    pytest.param("task", ["task_status: open", "season: []"], [(REQUIRED, lacks("`season`", "task"))],
                 id="required-list-empty"),
    pytest.param("task", ["task_status: open", "season: [spring]", "tools: [anything, at all]"], [], id="free-list"),
])
def test_format_2_page(kind, lines, want, tmp_path):
    assert garden_found(tmp_path, {"p": (kind, lines)}) == on_p(*want)


def test_swapped_split(tmp_path):
    """The entry is named, and the field the type requires stays missing."""
    got = garden_found(tmp_path, {"p": ("plant", ["status: sown"])}, SWAPPED)
    assert got == on_p((DEPRECATED, misfit("status", "plant", TASK)), (REQUIRED, lacks(PLANT, "plant")))
    got = garden_found(tmp_path, {"p": ("job", ["state: open", "season: [spring]"])}, SWAPPED)
    assert got[0][2].endswith("(which also requires `task_status`); " + misfit("state", "task", PLANT))
    assert [f[:2] for f in got] == [DEPRECATED]


def test_relation_split_by_type(tmp_path):
    """`supersedes` under an old key counts only on the type the entry names."""
    old = ("deprecated.replaces", {"kind": "relation", "replaced_by": {"rule": "supersedes"}, "since": 4, "reason": "r"})
    both = {slug: ("rule", ["applies_to:", '  - "[[b]]"', "replaces:", f'  - "[[{other}]]"', "related:",
                            f'  - "[[{other}]]"']) for slug, other in (("x", "y"), ("y", "x"))}
    got = garden_found(tmp_path, {**both, "b": ("bed", [])}, old)
    assert [f[:2] for f in got] == [DEPRECATED, REPEATED, DEPRECATED, REPEATED, CYCLE]
    beds = {slug: ("bed", lines) for slug, (_, lines) in both.items()}
    got = garden_found(tmp_path, beds, old)
    assert not [f for f in got if f[:2] in (REPEATED, CYCLE)]


def test_lint_sections_format_2(tmp_path):
    write(tmp_path / "ontology.md", document(json.dumps(garden())))
    git(tmp_path, "init", "-q")
    texts = {"p.md": page("plant", "status: dead", "season: [sumer, fall]"), "log.md": LOGGED % 4}
    part = ontology_check.lint_sections(posix(tmp_path), texts)
    assert [ln for ln in part.lines if ln] == [
        "### WARN: deprecated terms in use (`{wiki} ontology migrate`) (1)",
        ("- `p.md`: field `status` is deprecated, use `plant_status`; value `fall` of `season` is deprecated, "
         "use `autumn`"),
        "### WARN: values of the wrong kind (2)",
        "- `p.md`: `status` is `dead`, not one of `sown`, `growing`, `gone`",
        "- `p.md`: `season` holds `sumer`, not among `spring`, `summer`, `autumn`"]
    assert part[1:] == (0, 3, 0, frozenset())


def test_note_per_asked_type(tmp_path):
    data = garden(("types.task.required", ["task_status"]), ("types.task.optional", ["season", "tools"]))
    notes = [n for n in ontology_filters.notes(ontology.parse(document(json.dumps(data)))) if "spring-work" in n]
    assert [n.split("`")[3] for n in notes] == ["plant", "task"]


# --- history -------------------------------------------------------------------

TYPES, FIELDS = DATA["types"], DATA["fields"]
REWORDED = {**TYPES, "topic": {**TYPES["topic"], "def": "A subject."}}
OTHER = {**TYPES, "person": {**TYPES["person"], "def": "Somebody."}}
GONE = {n: f for n, f in FIELDS.items() if n != "valid_until"}
NO_VALID = {**TYPES, "offer": {**TYPES["offer"], "optional": ["supersedes"]}}
# `status` split over the two types that have it.
SPLIT_FIELDS = {**{n: f for n, f in FIELDS.items() if n != "status"}, "offer_status": FIELDS["status"],
                "choice_status": FIELDS["status"]}
SPLIT_TYPES = {n: {**d, "required": [("offer_status" if n == "offer" else "choice_status") if k == "status" else k
                                     for k in d["required"]]} for n, d in TYPES.items()}


def split(by):
    return {**DATA["deprecated"], "status": {"kind": "field", "replaced_by": by, "since": 3, "reason": "r"}}


SPLIT = split({"offer": "offer_status", "decision": "choice_status"})
RESPLIT = split({"offer": "offer_status"})


@pytest.mark.parametrize("before,after,want", [
    pytest.param({}, {}, [], id="ontology-history/same"),
    pytest.param({}, {"types": REWORDED}, ["changed without a version bump (still v3)"], id="ontology-history/no-bump"),
    pytest.param({}, {"types": REWORDED, "version": 4}, [], id="ontology-history/reworded-with-bump"),
    pytest.param({}, {"fields": GONE, "types": NO_VALID, "version": 4}, ["removed without deprecation: `valid_until`"],
                 id="ontology-history/removed"),
    pytest.param({}, {"fields": GONE, "types": NO_VALID, "version": 4, "deprecated": {
        **DATA["deprecated"], "valid_until": {"kind": "field", "replaced_by": None, "since": 4, "reason": "r"}}}, [],
        id="ontology-history/deprecated"),
    pytest.param({}, {"fields": {**FIELDS, "date": {"kind": "date"}}, "version": 4,
                      "deprecated": {"meeting_note": DATA["deprecated"]["meeting_note"]}},
                 ["redefined, though deprecated before: `date`"], id="ontology-history/redefined"),
    pytest.param({}, {"format": 2}, [], id="ontology-history/format-only"),
    pytest.param({}, {"format": 2, "fields": {**FIELDS, "tags": {"kind": "list", "values": ["a"]}}},
                 ["changed without a version bump (still v3)"], id="ontology-history/list-gains-values"),
    pytest.param({"format": 2, "fields": SPLIT_FIELDS, "types": SPLIT_TYPES, "deprecated": SPLIT},
                 {"format": 2, "fields": SPLIT_FIELDS, "types": SPLIT_TYPES, "deprecated": SPLIT}, [], id="ontology-history/same-split"),
    pytest.param({"format": 2, "fields": SPLIT_FIELDS, "types": SPLIT_TYPES, "deprecated": SPLIT},
                 {"format": 2, "fields": SPLIT_FIELDS, "types": SPLIT_TYPES, "deprecated": RESPLIT},
                 ["changed without a version bump (still v3)"], id="ontology-history/split-changed"),
    pytest.param({}, {"format": 2, "version": 4, "fields": SPLIT_FIELDS, "types": SPLIT_TYPES, "deprecated": SPLIT}, [],
                 id="ontology-history/split"),
])
def test_changes(before, after, want):
    assert ontology_history.changes(ontology.parse(model_text(**before)), ontology.parse(model_text(**after))) == want


V4A, V4B = model_text(version=4, types=REWORDED), model_text(version=4, types=OTHER)
V4AB = model_text(version=4, types={**REWORDED, "person": OTHER["person"]})
NO_BUMP = model_text(types=REWORDED)


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    """Branches, each a commit on others: (name, parents, ontology.md or None)."""
    w = tmp_path_factory.mktemp("history")
    git(w, "init", "-q")
    stream, marks = [], {}
    for name, parents, text in (
            ("none", [], None), ("new", ["none"], TEXT), ("nobump", ["new"], NO_BUMP),
            ("prose", ["new"], TEXT.replace("a made-up example", "an example")),
            ("four", ["new"], V4A), ("four-b", ["new"], V4B), ("merge", ["four", "four-b"], V4AB),
            ("merge-newer", ["four", "nobump"], model_text(version=5)),
            ("broken", ["new"], "# Ontology\n"), ("mended", ["broken"], NO_BUMP)):
        marks[name] = len(marks) + 1
        stream.append("commit refs/heads/%s\nmark :%d\ncommitter T <t@example.com> 1790000000 +0000\ndata 1\nx\n"
                      % (name, marks[name]))
        stream.extend("%s :%d\n" % ("merge" if i else "from", marks[p]) for i, p in enumerate(parents))
        body = "x\n" if text is None else text
        stream.append("M 100644 inline %s\ndata %d\n%s\n" % ("a.md" if text is None else "ontology.md",
                                                             len(body.encode()), body))
    subprocess.run(["git", "-C", str(w), "fast-import", "--quiet"], input="".join(stream).encode(), check=True)
    return w


LOGGED = "# Log\n\n## 2026-10-11 | schema | ontology v%d: x\n"


@pytest.mark.parametrize("branch,work,version,want", [
    ("new", TEXT, 3, []),
    ("nobump", NO_BUMP, 3, [("WARN", "changed without a version bump (still v3)")]),
    ("prose", TEXT, 3, []),
    ("four", V4A, 4, []),
    ("new", NO_BUMP, 3, [("WARN", "uncommitted changes without a version bump (v3 is committed, the file says v3)")]),
    ("new", V4A, 4, []),
    ("none", TEXT, 3, []),
    ("merge", V4AB, 4, [("INFO", "merged two v4: bump in the next `schema` commit")]),
    ("merge-newer", model_text(version=5), 5, []),
    ("mended", NO_BUMP, 3, []),
    ("broken", TEXT, 3, []),
], ids=["ontology-history/" + i for i in (
    "new-file", "commit-no-bump", "prose-only", "commit-bump", "uncommitted-no-bump", "uncommitted-bump", "never-committed",
    "merged-same-version", "merged-with-bump", "parent-malformed", "head-malformed")])
def test_history(branch, work, version, want, repo):
    write(repo / ".git/HEAD", "ref: refs/heads/%s\n" % branch)
    got = ontology_history.history(posix(repo), ontology.parse(work), LOGGED % version)
    assert [(f.kind.severity, f.text) for f in got] == [
        (s, f.text if s == "WARN" and f.text.endswith(": " + t) and f.text.startswith("- commit ") else "- " + t)
        for (s, t), f in zip(want, got, strict=True)]


@pytest.mark.checks("ontology-history/shallow")
def test_history_shallow(repo):
    """The last commit's parent isn't in a shallow clone."""
    write(repo / ".git/HEAD", "ref: refs/heads/nobump\n")
    write(repo / ".git/shallow", (repo / ".git/refs/heads/nobump").read_text())
    try:
        assert ontology_history.history(posix(repo), ontology.parse(NO_BUMP), LOGGED % 3) == []
    finally:
        (repo / ".git/shallow").unlink()


@pytest.mark.parametrize("log,logged", [
    pytest.param(LOG, True, id="ontology-history/logged"),
    pytest.param("## 2026-08-01 | init | Ontology v3, six types\n", True, id="ontology-history/logged-init"),
    pytest.param(LOG.replace("ontology v3", "the model"), False, id="ontology-history/not-logged"),
    pytest.param(LOGGED % 31, False, id="ontology-history/logged-other-version"),
    pytest.param("## 2026-08-01 | ingest | ontology v3\n", False, id="ontology-history/logged-other-kind"),
    pytest.param("", False, id="ontology-history/no-log"),
])
def test_logged(log, logged, tmp_path):
    """Also outside a git repository."""
    got = ontology_history.history(posix(tmp_path / "missing"), ontology.parse(TEXT), log)
    assert [f.text for f in got] == ([] if logged else [
        "- no schema log entry: no `| schema |` or `| init |` heading in `wiki/log.md` names `ontology v3`"])
