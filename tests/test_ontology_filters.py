"""ontology_filters.py: which stored questions filter on a term that is
optional for the type they ask about, on models alone. Where the notes show:
test_ontology_check.py and test_ontology_graph.py."""

import ontology
import ontology_filters
import pytest

FILLER = [{"id": f"filler-{n}", "q": "Why?"} for n in "abcd"]


def model(query):
    """A type `visit` with a field and a relation of each need, terms renamed
    and dropped, and one question with the query."""
    old = {"since": 1, "reason": "r"}
    return ontology.validate({
        "format": 1, "version": 1,
        "fields": {"held_on": {"kind": "date"}, "place": {"kind": "text"}, "elsewhere": {"kind": "text"}},
        "relations": {"supersedes": {"def": "d", "to": "same", "inverse": "superseded_by"},
                      "host": {"def": "d", "to": ["visit"], "inverse": "hosted"}},
        "types": {"visit": {"def": "d", "folder": "visits", "required": ["held_on"], "optional": ["place", "host"]},
                  "topic": {"def": "d", "folder": "topics", "required": ["elsewhere"], "optional": []}},
        "deprecated": {"call": {"kind": "type", "replaced_by": "visit", **old},
                       "memo": {"kind": "type", "replaced_by": None, **old},
                       "where_held": {"kind": "field", "replaced_by": "place", **old},
                       "date": {"kind": "field", "replaced_by": "held_on", **old},
                       "mood": {"kind": "field", "replaced_by": None, **old}},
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


@pytest.mark.checks("ontology-filters/note")
def test_notes():
    """One line per question, with every term."""
    assert ontology_filters.notes(model({"type": "visit", "has": ["place", "host"]})) == (
        ("`asked` leaves out each `visit` page without `place` or `host` (optional for the type); fine if the "
         "question means that"),)
