"""ontology/check_model.py: a finding of `ontology check` and its kinds, with
their severity and title in the order of the report; pure.
"""

from __future__ import annotations

from typing import NamedTuple


class Kind(NamedTuple):
    severity: str
    title: str


MALFORMED = Kind("ERROR", "ontology.md malformed")
TYPE = Kind("ERROR", "page type not in the data model")
BUILTIN = Kind("ERROR", "missing fields every page has")
REQUIRED = Kind("ERROR", "missing fields the page type requires")
RELATION = Kind("ERROR", "bad relations")
TARGET = Kind("ERROR", "relations to no page")
CYCLE = Kind("ERROR", "supersedes cycles")
SAME_NAME = Kind("ERROR", "pages of one type with the same name")
WAITS = Kind("WARN", "missing required fields that wait for an open question")
DEPRECATED = Kind("WARN", "deprecated terms in use (`{wiki} ontology migrate`)")
UNDECLARED = Kind("WARN", "fields not declared for the page type")
VALUE = Kind("WARN", "values of the wrong kind")
REPEATED = Kind("WARN", "links in `related` that a relation of the page has")
TEMPLATE = Kind("WARN", "templates that don't fit the data model")
HISTORY = Kind("WARN", "ontology.md history")
MERGED = Kind("INFO", "ontology.md merged")
FILTER = Kind("INFO", "questions whose filter may miss pages")
KINDS = (MALFORMED, TYPE, BUILTIN, REQUIRED, RELATION, TARGET, CYCLE, SAME_NAME, WAITS, DEPRECATED,
         UNDECLARED, VALUE, REPEATED, TEMPLATE, HISTORY, MERGED, FILTER)


class Finding(NamedTuple):
    kind: Kind
    text: str
    pages: tuple[str, ...] = ()  # below wiki/
    by_lint: bool = False  # lint has a finding of its own for it
    echoes: str = ""  # the page whose own finding is the cause
