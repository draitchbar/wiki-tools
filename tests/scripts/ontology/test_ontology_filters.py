"""ontology/filters.py: which stored questions filter on a term that is
optional for the type they ask about, on models alone. Where the notes show:
test_ontology_check.py and test_ontology_graph.py."""

import pytest
from wikiplugin.ontology import filters as ontology_filters
from wikiplugin.ontology import ontology

FILLER = [{"id": f"filler-{n}", "q": "Why?"} for n in "abcd"]


def model(query, number=1, **deprecated):
    """A type `visit` with a field and a relation of each need, terms renamed
    and dropped, and one question with the query; number is the format's."""
    old = {"since": 1, "reason": "r"}
    return ontology.validate({
        "format": number, "version": 1,
        "fields": {"held_on": {"kind": "date"}, "place": {"kind": "text"}, "elsewhere": {"kind": "text"}},
        "relations": {"supersedes": {"def": "d", "to": "same", "inverse": "superseded_by"},
                      "host": {"def": "d", "to": ["visit"], "inverse": "hosted"}},
        "types": {"visit": {"def": "d", "folder": "visits", "required": ["held_on"], "optional": ["place", "host"]},
                  "topic": {"def": "d", "folder": "topics", "required": ["elsewhere"], "optional": []}},
        "deprecated": {"call": {"kind": "type", "replaced_by": "visit", **old},
                       "memo": {"kind": "type", "replaced_by": None, **old},
                       "where_held": {"kind": "field", "replaced_by": "place", **old},
                       "date": {"kind": "field", "replaced_by": "held_on", **old},
                       "mood": {"kind": "field", "replaced_by": None, **old},
                       **{name: {"kind": "field", "replaced_by": by, **old} for name, by in deprecated.items()}},
        "cqs": [{"id": "asked", "q": "Which?", **({"query": query} if query else {})}, *FILLER]})


@pytest.mark.parametrize("query,names", [pytest.param(q, n, id="ontology-filters/" + i) for i, q, n in (
    ("no-query", None, ()),
    ("type-only", {"type": "visit"}, ()),
    ("required", {"type": "visit", "has": ["held_on"], "where": {"held_on": "2026-01-01"}}, ()),
    ("optional-has", {"type": "visit", "has": ["held_on", "host"]}, ("host",)),
    ("optional-where", {"type": "visit", "where": {"place": "x"}}, ("place",)),
    ("both-named-once", {"type": "visit", "where": {"place": "x"}, "has": ["host", "place"]}, ("place", "host")),
    ("no-type", {"has": ["host"]}, ()),
    ("type-as-where", {"where": {"type": "visit"}, "has": ["host"]}, ("host",)),
    ("built-in-optional", {"type": "topic", "has": ["related", "aliases", "as_of"]}, ("related", "aliases", "as_of")),
    ("built-in-required", {"type": "topic", "has": ["title", "type", "sources", "created", "updated"]}, ()),
    ("term-of-another-type", {"type": "visit", "has": ["elsewhere"]}, ()),
    ("deprecated-optional", {"type": "visit", "has": ["where_held"]}, ("where_held",)),
    ("deprecated-required", {"type": "visit", "has": ["date"]}, ()),
    ("dropped-term", {"type": "visit", "has": ["mood"]}, ()),
    ("deprecated-type", {"type": "call", "has": ["host"]}, ("host",)),
    ("dropped-type", {"type": "memo", "has": ["place"]}, ()))])
def test_optional_filters(query, names):
    want = (("asked", "visit" if "topic" not in str(query) else "topic", names),) if names else ()
    assert ontology_filters.optional_filters(model(query)) == want


@pytest.mark.parametrize("query,want", [pytest.param(q, w, id="ontology-filters/any-of-" + i) for i, q, w in (
    ("each-type", {"type": ["visit", "topic"], "has": ["aliases", "place"]},
     (("visit", ("aliases", "place")), ("topic", ("aliases",)))),
    ("where-type", {"where": {"type": ["topic", "visit"]}, "has": ["host"]}, (("visit", ("host",)),)),
    ("type-and-where-type", {"type": ["visit", "topic"], "where": {"type": "call"}, "has": ["aliases"]},
     (("visit", ("aliases",)),)),
    ("one-live-type", {"type": ["call", "visit", "memo"], "has": ["host"]}, (("visit", ("host",)),)),
    ("values", {"type": "visit", "where": {"place": ["x", "y"]}}, (("visit", ("place",)),)),
    ("split", {"type": ["visit", "topic"], "where": {"spot": "x"}}, (("visit", ("spot",)),)))])
def test_any_of(query, want):
    """One per live type; a term replaced per type is that type's own."""
    assert ontology_filters.optional_filters(model(query, 2, spot={"visit": "place", "topic": "elsewhere"})) == tuple(
        ("asked", t, names) for t, names in want)


@pytest.mark.checks("ontology-filters/note")
def test_notes():
    """One line per question, with every term."""
    assert ontology_filters.notes(model({"type": "visit", "has": ["place", "host"]})) == (
        ("`asked` leaves out each `visit` page without `place` or `host` (optional for the type); fine if the "
         "question means that"),)
