"""query_view.py: what `query` prints, as pure functions from query.py's data
to lines."""

from __future__ import annotations

import re
from types import MappingProxyType

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from wikiplugin.ontology.ontology import Question
    from wikiplugin.ontology.query import (
        Found,
        Neighbourhood,
        Note,
        Page,
        Related,
        Target,
        TypeSummary,
        Version,
    )

MAX_LINES = 200
MAX_CANDIDATES = 10
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
NOTES = MappingProxyType({
    "old": "`{name}` is deprecated, now `{other}`.",
    "split": "`{name}` is deprecated, now {by_type}.",
    "dropped": "`{name}` is deprecated, with no replacement.",
    "inverse": "`{name}` is the inverse of `{other}`, the one pages hold: query `{other}`, or `--page <name>` for both.",
    "unknown": "`{name}` is not in the ontology."})
_KEYS_ARE_UNTYPED = "a key that holds only [[links]] counts as a relation, `<-key` as its inverse."


def one_line(text: str) -> str:
    """text with its control characters and line breaks as escapes."""
    return _CONTROL.sub(lambda m: m.group().encode("unicode_escape").decode("ascii"), text)


def capped(lines: list[str], most: int = MAX_LINES) -> list[str]:
    """What is printed of the lines, each kept to one line."""
    more = len(lines) - most
    lines = [one_line(ln) for ln in lines]
    return [*lines[:most], f"… {more} more"] if more > 0 else lines


def untyped_notice() -> list[str]:
    return [f"notice: no ontology.md: {_KEYS_ARE_UNTYPED}"]


def malformed_notice(problems: int) -> list[str]:
    return [(f"notice: ontology.md is malformed (problems: {problems}, listed by `{{wiki}} ontology show`) and not "
            f"used: {_KEYS_ARE_UNTYPED}")]


def type_name(page_type: str) -> str:
    return page_type or "no type"


def target_type(target: Target) -> str:
    """What the summary counts a link's target as."""
    return type_name(target.pages[0].type) if target.pages else target.not_page or "no page"


def page_line(page: Page) -> str:
    return f"[[{page.slug}]] ({type_name(page.type)}) {page.path}: {page.title}"


def _target(target: Target) -> str:
    if target.pages:
        return " or ".join(map(page_line, target.pages))
    return f"[[{target.slug}]] {target.not_page or '(no such page)'}"


def _values(shown: Iterable[tuple[str, tuple[str, ...]]]) -> list[str]:
    return [f"{key}: {', '.join(values)}" for key, values in shown]


def _notes(notes: Iterable[Note]) -> list[str]:
    return ["note: " + NOTES[n.kind].format(name=n.name, other=n.other,
                                            by_type=", ".join(f"`{live}` on `{t}`" for t, live in n.by_type))
            for n in notes]


def found(result: Found) -> list[str]:
    """The notes, then a line per page with the fields to show."""
    lines = [" | ".join([f"- {page_line(m.page)}", *_values(m.shown)]) for m in result.matches]
    return [*_notes(result.notes), *(lines or ["no pages"])]


def answer(question: Question, result: Found | None) -> list[str]:
    return [f"{question.id}: {question.text}",
            *(found(result) if result else ["no query is stored for it: read the pages"])]


def duplicates(name: str, pages: tuple[Page, ...]) -> str:
    return "\n".join([f"{len(pages)} pages answer to '{one_line(name)}', likely duplicates (one alone: --page with its path):",
                      *capped([f"- {page_line(p)}" for p in pages])])


def no_page(name: str, candidates: tuple[Page, ...]) -> list[str]:
    may_mean = ["pages it may mean, by a part or an initial of a name (not a match; open one to see):",
                *capped([f"- {page_line(p)}" for p in candidates], MAX_CANDIDATES)]
    return [f"no page named '{name}'", *(may_mean if candidates else [])]


def _section(title: str, lines: list[str]) -> list[str]:
    return ["", f"## {title}", *lines] if lines else []


def _related_line(r: Related) -> str:
    where = "on both pages" if r.here and r.there else "listed here" if r.here else "listed there"
    return f"- {_target(r.target)} | {where}"


def _version_line(v: Version, page: Page) -> str:
    marks = [f"supersedes: {', '.join(f'[[{slug}]]' for slug in v.older)}" if v.older else "",
             "this page" if v.target.slug == page.slug else "", "current" if v.current else "",
             "CYCLE" if v.cycle else ""]
    return " | ".join([f"- {_target(v.target)}", *filter(None, marks)])


def neighbourhood(n: Neighbourhood) -> list[str]:
    return [*_notes(n.notes), page_line(n.page), *_values(n.fields),
            *_section("Links to", [f"- {name}: {_target(t)}" for name, t in n.outgoing]),
            *_section("Linked from", [f"- {name}: {_target(t)}" for name, t in n.incoming]),
            *_section("Related", [_related_line(r) for r in n.related]),
            *_section("Supersedes chain, oldest first", [_version_line(v, n.page) for v in n.chain])]


def _counts(counts: Mapping[str, int], quote: str = "") -> str:
    return ", ".join(f"{quote}{name}{quote} {n}" for name, n in sorted(counts.items(), key=lambda c: (-c[1], c[0])))


def _type_lines(t: TypeSummary) -> list[str]:
    return [f"## {type_name(t.type)}: {t.pages}", f"- folders: {_counts(t.folders)}",
            f"- keys: {_counts(t.keys) or 'none'}",
            *(f"- `{key}` links to: {_counts(targets)}" for key, targets in sorted(t.links.items())), ""]


def _unread_line(unread: Mapping[str, int]) -> list[str]:
    if not unread:
        return []
    return [("Keys not read (a key may hold only A-Z, a-z, 0-9, _ and -, with the colon right after it): "
             f"{_counts(unread, '`')}.")]


def summary(types: tuple[TypeSummary, ...], status_templates: tuple[str, ...],
            unread: Mapping[str, int]) -> list[str]:
    # The unread keys come first: capped() cuts the end of a long summary.
    return [f"Pages: {sum(t.pages for t in types)}. Types: {sum(bool(t.type) for t in types)}.",
            *_unread_line(unread), "",
            *(line for t in types for line in _type_lines(t)),
            f"Templates with `status_as_of`: {', '.join(status_templates) or 'none'}."]
