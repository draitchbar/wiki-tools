"""ontology_filters.py: the stored questions of a data model whose filter may
miss pages, as pure functions.

A `where` or `has` on a term that is optional for the type a query asks about
leaves out every page without it. Some questions mean that, so it is a note
and never a problem. Terms are resolved as query.py does: a deprecated one is
its live replacement. A query for no type, or for a dropped one, has no type a
term could be optional for.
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


def _filter(model: Ontology, question: str, query: Query) -> Filter | None:
    asked = query.type or query.where.get("type")
    page_type = model.replacement(asked) if asked else None
    if page_type is None:
        return None
    optional = (*model.types[page_type].optional, *OPTIONAL_BUILTIN)
    names = tuple(n for n in dict.fromkeys((*query.where, *query.has)) if model.replacement(n) in optional)
    return Filter(question, page_type, names) if names else None


def optional_filters(model: Ontology) -> tuple[Filter, ...]:
    """The questions that filter on a term optional for their type."""
    found = (_filter(model, q.id, q.query) for q in model.cqs if q.query)
    return tuple(f for f in found if f)


def notes(model: Ontology) -> tuple[str, ...]:
    """A line per such question, starting with its id."""
    return tuple(f"`{f.question}` leaves out each `{f.page_type}` page without {' or '.join(f'`{n}`' for n in f.names)} "
                 "(optional for the type); fine if the question means that" for f in optional_filters(model))
