"""ontology_filters.py: the stored questions of a data model whose filter may
miss pages, as pure functions.

A `where` or `has` on a term that is optional for the type a query asks about
leaves out every page without it. Some questions mean that, so it is a note
and never a problem. Terms are resolved as query.py does: a deprecated one is
its live replacement on the type's pages. A query for any of several types is
judged for each. A query for no type, or for a dropped one, has no type a term
could be optional for.
"""

from __future__ import annotations

from typing import NamedTuple

from lint_model import REQUIRED
from ontology_rules import BUILTIN

TYPE_CHECKING = False
if TYPE_CHECKING:
    from ontology import Ontology, Query

# The built-in fields a page may go without.
OPTIONAL_BUILTIN = tuple(n for n in BUILTIN if n not in REQUIRED)


class Filter(NamedTuple):
    question: str  # its id
    page_type: str  # the live type
    names: tuple[str, ...]  # the optional terms, as the query has them


def _asked_types(model: Ontology, query: Query) -> tuple[str, ...]:
    """The live types the query names; those in both when `type` and
    `where` name some."""
    named = [tuple(dict.fromkeys(live for name in names if (live := model.replacement(name))))
             for names in (query.type, query.where.get("type", ())) if names]
    return tuple(t for t in named[0] if all(t in types for types in named)) if named else ()


def _optional_names(model: Ontology, page_type: str, query: Query) -> tuple[str, ...]:
    optional = (*model.types[page_type].optional, *OPTIONAL_BUILTIN)
    return tuple(n for n in dict.fromkeys((*query.where, *query.has)) if model.replacement(n, page_type) in optional)


def optional_filters(model: Ontology) -> tuple[Filter, ...]:
    """The questions that filter on a term optional for a type they ask
    about, once per such type."""
    return tuple(Filter(q.id, page_type, names) for q in model.cqs if q.query
                 for page_type in _asked_types(model, q.query)
                 if (names := _optional_names(model, page_type, q.query)))


def notes(model: Ontology) -> tuple[str, ...]:
    """A line per such question and type, starting with the question's id."""
    return tuple(f"`{f.question}` leaves out each `{f.page_type}` page without {' or '.join(f'`{n}`' for n in f.names)} "
                 "(optional for the type); fine if the question means that" for f in optional_filters(model))
