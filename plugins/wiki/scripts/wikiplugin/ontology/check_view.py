"""ontology/check_view.py: what `ontology check` and lint show of the data
model's findings: the kinds of finding, with their severity and title in the
order of the report, and the report's form; pure.
"""

from __future__ import annotations

from typing import NamedTuple

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence


def code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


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


def sections(findings: Sequence[Finding]) -> list[str]:
    """The findings in lint's form, a section per kind."""
    by_kind = [(kind, [f.text for f in findings if f.kind == kind]) for kind in KINDS]
    return [line for kind, texts in by_kind if texts
            for line in ("", f"### {kind.severity}: {kind.title} ({len(texts)})", "", *texts)]


def count(findings: Sequence[Finding], severity: str) -> int:
    return sum(f.kind.severity == severity for f in findings)


def report(findings: Sequence[Finding]) -> tuple[str, int]:
    """(the findings as text, how many are errors)."""
    errors = count(findings, "ERROR")
    lines = [*sections(findings), "", f"Errors: {errors}. Warnings: {count(findings, 'WARN')}."]
    return "\n".join(lines[1:]), errors
