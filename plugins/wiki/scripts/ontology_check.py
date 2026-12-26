"""ontology_check.py: a wiki's pages, templates and history against its `ontology.md`.

  {wiki} ontology check ['<page>'...]

`check` reports every finding; with named pages only those that concern
them, each page still judged against the whole wiki (its link targets, pages
of the same name), and nothing about templates or history. `lint_sections`
is lint's part of it: what lint reports itself is left out there.

A relation to a page without a type of the data model is that page's finding
in a check that shows it, else the linking page's.

A page of a deprecated type is judged as a page of the live type that
replaces it, and what it lacks for that type is part of its one warning.
"""

from __future__ import annotations

import datetime
import os
import re
import sys
from collections import deque
from dataclasses import dataclass
from typing import NamedTuple

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lint_model
import ontology
import pagelib
import sourcelib
from ontology import FILE, STATUS_FIELD, Ontology, OntologyError
from sourcelib import Die
from wikitext import links_of

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence

NOT_PAGES = ("index.md", "log.md")
BUILTIN_DATES = ("created", "updated", "as_of")
LOG = "log.md"
# The kinds of open question that excuse a value nobody could source.
WAITING = ("unclear", "filing")

_LINK_ITEM = re.compile(r'"\[\[[^\]\n]+\]\]"')
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
_FENCE = "---"
_UNCLOSED = f"its frontmatter has no closing `{_FENCE}` line"


class Kind(NamedTuple):
    severity: str
    title: str


MALFORMED = Kind("ERROR", f"{FILE} malformed")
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
TEMPLATE = Kind("WARN", "templates that don't fit the data model")
HISTORY = Kind("WARN", f"{FILE} history")
MERGED = Kind("INFO", f"{FILE} merged")
KINDS = (MALFORMED, TYPE, BUILTIN, REQUIRED, RELATION, TARGET, CYCLE, SAME_NAME, WAITS, DEPRECATED,
         UNDECLARED, VALUE, TEMPLATE, HISTORY, MERGED)


class Finding(NamedTuple):
    kind: Kind
    text: str
    pages: tuple[str, ...] = ()  # below wiki/
    by_lint: bool = False  # lint has a finding of its own for it
    echoes: str = ""  # the page whose own finding is the cause


@dataclass(frozen=True)
class Page:
    path: str  # below wiki/
    raw: Mapping[str, pagelib.RawProp]
    values: Mapping[str, list[str] | str]
    type_name: str
    untyped: str  # why it has no type ("": it has one)
    untyped_in_lint: bool  # lint reports that too
    lacks: tuple[str, ...]  # the other fields lint wants on every page
    waits_for: tuple[str, ...]  # the open questions that excuse a missing value

    def has(self, key: str) -> bool:
        value = self.values.get(key, "")
        return bool(value.strip() if isinstance(value, str) else value)

    def finding(self, kind: Kind, text: str, *, by_lint: bool = False) -> Finding:
        return Finding(kind, f"- `{self.path}`: {text}", (self.path,), by_lint)


@dataclass(frozen=True)
class Wiki:
    model: Ontology
    pages: tuple[Page, ...]
    by_slug: Mapping[str, tuple[Page, ...]]
    other_slugs: frozenset[str]  # of index.md and log.md

    def live_type(self, page: Page) -> str | None:
        """The page's type, or the live one that replaces it; None for a
        type that is unknown or dropped."""
        return _live(self.model, page.type_name, ("type",)) if page.type_name else None


# --- reading the pages -------------------------------------------------------

def read_texts(root: str) -> dict[str, str]:
    """Every *.md below wiki/, path -> text."""
    wiki = root + "/wiki"
    return {p: sourcelib.read_text(f"{wiki}/{p}") for p in pagelib.pages_of(wiki)}


def _waiting(root: str) -> frozenset[str]:
    """The ids of the open questions that excuse a missing value."""
    questions, _ = sourcelib.read_questions(root) or ([], False)
    return frozenset(q.id for q in questions if q.valid and q.kind in WAITING)


def _untyped(text: str, has_frontmatter: bool, type_name: str) -> str:
    if not has_frontmatter:
        return "no YAML frontmatter"
    if _FENCE not in (ln.rstrip() for ln in text.split("\n")[1:]):
        return _UNCLOSED
    return "" if type_name else "no `type:`"


def _page(path: str, text: str, waiting: frozenset[str]) -> Page:
    raw = pagelib.raw_props(text)
    type_name = pagelib.unquoted(raw["type"].value) if "type" in raw else ""
    has_frontmatter, facts, sources = lint_model.facts(text)
    untyped = _untyped(text, has_frontmatter, type_name)
    lacks = tuple(k for k in lint_model.missing_fields(facts, sources) if k != "type") if has_frontmatter else ()
    marked = dict.fromkeys(m.group(1) for m in sourcelib.MARKER.finditer(text))
    return Page(path, raw, pagelib.props(text), type_name, untyped, untyped != _UNCLOSED and not facts["type"], lacks,
                tuple(q for q in marked if q in waiting))


def _grouped(pairs: Iterable[tuple[str, Page]]) -> dict[str, tuple[Page, ...]]:
    found: dict[str, list[Page]] = {}
    for key, page in pairs:
        found.setdefault(key, []).append(page)
    return {key: tuple(pages) for key, pages in found.items()}


def _wiki(model: Ontology, texts: Mapping[str, str], waiting: frozenset[str]) -> Wiki:
    pages = tuple(_page(p, text, waiting) for p, text in texts.items() if p not in NOT_PAGES)
    return Wiki(model, pages, _grouped((pagelib.slug_of(p.path), p) for p in pages),
                frozenset(pagelib.slug_of(p) for p in NOT_PAGES if p in texts))


# --- terms -------------------------------------------------------------------

def _live(model: Ontology, name: str, kinds: tuple[str, ...]) -> str | None:
    """The live term of one of the kinds that name is or was replaced by."""
    if name in model.deprecated:
        return model.replacement(name) if model.deprecated[name].kind in kinds else None
    tables = {"type": model.types, "field": model.fields, "relation": model.relations}
    return name if any(name in tables[k] for k in kinds) else None


def _is_old_key(model: Ontology, key: str) -> bool:
    return key in model.deprecated and model.deprecated[key].kind != "type"


def _is_old_type(model: Ontology, name: str) -> bool:
    return name in model.deprecated and model.deprecated[name].kind == "type"


def _code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


def _missing(wiki: Wiki, page: Page, page_type: str) -> list[str]:
    """The required names without a value; one still under its deprecated
    name counts as there."""
    held = {_live(wiki.model, key, ("field", "relation")) for key in page.values if page.has(key)}
    return [n for n in wiki.model.types[page_type].required if n not in held]


def _undeclared(wiki: Wiki, page: Page, page_type: str) -> list[str]:
    allowed = wiki.model.allowed(page_type)
    inverses = wiki.model.inverses
    return [k for k in page.raw if k not in allowed and k not in inverses and not _is_old_key(wiki.model, k)]


# --- one page ----------------------------------------------------------------

def _page_findings(wiki: Wiki, page: Page) -> Iterator[Finding]:
    if page.lacks:
        yield page.finding(BUILTIN, f"missing {_code(page.lacks)}", by_lint=True)
    yield from _builtin_values(page)
    if page.untyped:
        yield page.finding(TYPE, page.untyped, by_lint=page.untyped_in_lint)
    else:
        yield from _typed_findings(wiki, page)


def _typed_findings(wiki: Wiki, page: Page) -> Iterator[Finding]:
    page_type = wiki.live_type(page)
    old_type = _is_old_type(wiki.model, page.type_name)
    if page_type is None and not old_type:
        yield page.finding(TYPE, f"no type `{page.type_name}`; the types are {_code(wiki.model.types)}")
        return
    if deprecated := [*_old_type(wiki, page, page_type, old_type), *_old_terms(wiki.model, page)]:
        yield page.finding(DEPRECATED, "; ".join(deprecated))
    if page_type is None:
        return
    if not old_type:
        yield from _lists(wiki, page, page_type)
    yield from _relations(wiki, page, page_type)
    yield from _values(wiki.model, page)


def _lists(wiki: Wiki, page: Page, page_type: str) -> Iterator[Finding]:
    """The page's keys against the lists of its type."""
    if missing := _missing(wiki, page, page_type):
        if page.waits_for:
            be = "is" if len(page.waits_for) == 1 else "are"
            yield page.finding(WAITS, f"required {_code(missing)} missing while {', '.join(page.waits_for)} {be} open")
        else:
            yield page.finding(REQUIRED, f"missing or empty {_code(missing)}, required for type `{page_type}`")
    if undeclared := _undeclared(wiki, page, page_type):
        yield page.finding(UNDECLARED, f"{_code(undeclared)} not declared for type `{page_type}`")


def _instead(live: str | None) -> str:
    return f", use `{live}`" if live else " with no replacement"


def _old_type(wiki: Wiki, page: Page, page_type: str | None, is_old: bool) -> Iterator[str]:
    if not is_old:
        return
    fit = [f"{label} {_code(names)}" for label, names in (
        ("requires", _missing(wiki, page, page_type)), ("doesn't declare", _undeclared(wiki, page, page_type)),
    ) if names] if page_type else []
    yield (f"type `{page.type_name}` is deprecated{_instead(page_type)}"
           + (f" (which also {' and '.join(fit)})" if fit else ""))


def _old_terms(model: Ontology, page: Page) -> Iterator[str]:
    """A phrase per deprecated key and enum value of the page."""
    for key, value in page.values.items():
        if _is_old_key(model, key):
            yield f"{model.deprecated[key].kind} `{key}` is deprecated{_instead(model.replacement(key))}"
        elif key in model.fields and isinstance(value, str) and value in model.fields[key].replaced_values:
            yield f"value `{value}` of `{key}` is deprecated{_instead(model.fields[key].replaced_values[value])}"


def _relations(wiki: Wiki, page: Page, page_type: str) -> Iterator[Finding]:
    inverses = wiki.model.inverses
    for key, raw in page.raw.items():
        if key in inverses:
            yield page.finding(RELATION, f"`{key}` is only the inverse name of `{inverses[key]}`: remove it here and "
                                         f"write `{inverses[key]}` on the other page")
        elif key in wiki.model.relations and (page.has(key) or raw.nested or raw.value.startswith("{")):
            links = [links_of(i) if _LINK_ITEM.fullmatch(i) else [] for i in raw.items]
            if raw.value or raw.nested or not all(links):
                yield page.finding(RELATION, f'`{key}` must be a block list of quoted links: `{key}:`, then a line '
                                             f'`  - "[[<page>]]"` for each')
                continue
            allowed = wiki.model.targets(key, page_type)
            for slug in dict.fromkeys(slug for found in links for slug in found):
                yield from _link(wiki, page, f"`{key}` links to `[[{slug}]]`", slug, allowed)


def _link(wiki: Wiki, page: Page, link: str, slug: str, allowed: tuple[str, ...]) -> Iterator[Finding]:
    """What is wrong with one relation's target. A dropped type is only the
    target's own warning."""
    targets = wiki.by_slug.get(slug, ())
    if not targets:
        yield (page.finding(RELATION, f"{link}, which has no page type") if slug in wiki.other_slugs
               else page.finding(TARGET, f"{link}, no such page", by_lint=True))
    elif len(targets) > 1:
        yield page.finding(RELATION, f"{link}, which is ambiguous: {_code(t.path for t in targets)}")
    elif targets[0] is page:
        yield page.finding(RELATION, f"{link}, the page itself")
    elif found := wiki.live_type(targets[0]):
        if found not in allowed:
            yield page.finding(RELATION, f"{link} of type `{found}`, but takes only {_code(allowed)}")
    elif not _is_old_type(wiki.model, targets[0].type_name):
        what = f"of type `{targets[0].type_name}`, not in the data model" if targets[0].type_name else "without a type"
        yield page.finding(RELATION, f"{link} {what}")._replace(echoes=targets[0].path)


def _is_date(value: str) -> bool:
    try:
        return bool(_DATE.fullmatch(value) and datetime.date.fromisoformat(value))
    except ValueError:
        return False


def _wrong_value(field: ontology.Field, value: list[str] | str) -> str:
    """What the field's kind asks for, "" when the value is that."""
    if field.kind == "list":
        return "" if isinstance(value, list) else "must be a list"
    if isinstance(value, list):
        return "must be one value, not a list"
    if field.kind == "date" and not _is_date(value):
        return f"is `{value}`, not a YYYY-MM-DD date"
    if field.kind == "enum" and value not in (*field.values, *field.replaced_values):
        return f"is `{value}`, not one of {_code(field.values)}"
    return ""


def _builtin_values(page: Page) -> Iterator[Finding]:
    """The values of the fields every page has, which lint warns about too."""
    if "sources" in page.raw and not page.has("sources"):
        yield page.finding(VALUE, "`sources` is empty; every claim is uncited", by_lint=True)
    for key in BUILTIN_DATES:
        value = page.values.get(key, "")
        if page.has(key) and not (isinstance(value, str) and _is_date(value)):
            yield page.finding(VALUE, f"`{key}` is not a YYYY-MM-DD date", by_lint=bool(page.raw[key].value))


def _values(model: Ontology, page: Page) -> Iterator[Finding]:
    yield from (page.finding(VALUE, f"`{key}` holds a map, which no field kind is") for key, raw in page.raw.items()
                if key in model.fields and (raw.nested or raw.value.startswith("{")))
    for key, value in page.values.items():
        if key in model.fields and page.has(key) and (wrong := _wrong_value(model.fields[key], value)):
            # lint checks the date of a status_as_of written on the key's own line.
            yield page.finding(VALUE, f"`{key}` {wrong}", by_lint=key == STATUS_FIELD and bool(page.raw[key].value))


# --- pages together ----------------------------------------------------------

def _names(page: Page) -> set[str]:
    """The page's title, aliases and slug, folded."""
    title, aliases = page.values.get("title", ""), page.values.get("aliases", [])
    names = [pagelib.slug_of(page.path), *(v for value in (title, aliases)
                                           for v in ([value] if isinstance(value, str) else value))]
    return {folded for n in names if (folded := pagelib.fold(n))}


def _same_names(wiki: Wiki) -> Iterator[Finding]:
    """One finding per group of pages, with every name they share."""
    shared: dict[tuple[str, tuple[str, ...]], list[str]] = {}
    for page_type in wiki.model.types:
        of_type = [p for p in wiki.pages if wiki.live_type(p) == page_type]
        by_name = _grouped((name, p) for p in of_type for name in sorted(_names(p)))
        for name, pages in by_name.items():
            if len(pages) > 1:
                shared.setdefault((page_type, tuple(p.path for p in pages)), []).append(name)
    for (page_type, paths), names in shared.items():
        yield Finding(SAME_NAME, f"- {_code(paths)}: same name {_code(names)} for type `{page_type}`; merge them, "
                                 "or give two things distinguishing titles, aliases and file names", paths)


def _superseded(wiki: Wiki, page: Page) -> tuple[str, ...]:
    """The other pages the page supersedes, by path."""
    slugs = [slug for key in page.values if _live(wiki.model, key, ("relation",)) == "supersedes"
             for slug in links_of("\n".join((page.raw[key].value, *page.raw[key].items)))]
    targets = (wiki.by_slug.get(slug, ()) for slug in slugs)
    return tuple(dict.fromkeys(t[0].path for t in targets if len(t) == 1 and t[0].path != page.path))


def _cycle_through(edges: Mapping[str, tuple[str, ...]], start: str) -> tuple[str, ...]:
    """The pages of a shortest cycle through start, each before the one it
    points to; () when no path leads back."""
    before: dict[str, str] = {}
    queue = deque([start])
    while queue:
        at = queue.popleft()
        if start in edges[at]:
            path = [at]
            while path[-1] != start:
                path.append(before[path[-1]])
            return tuple(reversed(path))
        new = [t for t in edges[at] if t not in before]
        before.update(dict.fromkeys(new, at))
        queue.extend(new)
    return ()


def _cycles(wiki: Wiki) -> Iterator[Finding]:
    """Cycles that together hold every page on one, not every cycle there is."""
    edges = {p.path: _superseded(wiki, p) for p in wiki.pages}
    covered: set[str] = set()
    for page in edges:
        if page not in covered and (cycle := _cycle_through(edges, page)):
            covered.update(cycle)
            yield Finding(CYCLE, f"- {' -> '.join(f'`{p}`' for p in (*cycle, page))}", cycle)


def page_findings(root: str, model: Ontology, texts: Mapping[str, str]) -> list[Finding]:
    """Every finding about the pages, echoes too; texts: read_texts(root)."""
    wiki = _wiki(model, texts, _waiting(root))
    return [*(f for p in wiki.pages for f in _page_findings(wiki, p)), *_cycles(wiki), *_same_names(wiki)]


# --- templates and history ---------------------------------------------------

def _templates(root: str, model: Ontology) -> Iterator[Finding]:
    folder = root + "/templates"
    try:
        names = sorted(n for n in os.listdir(folder)
                       if n.endswith(".md") and not n.startswith(".") and os.path.isfile(f"{folder}/{n}"))
    except OSError:
        return
    for n in names:
        name = n[:-3]
        if name not in model.types:
            live = _live(model, name, ("type",))
            yield Finding(TEMPLATE, f"- `templates/{n}`: `{name}` is no live type"
                                    + (f"; `templates/{live}.md` is its replacement's" if live else ""))
        if pagelib.frontmatter(sourcelib.read_text(f"{folder}/{n}")):
            yield Finding(TEMPLATE, f"- `templates/{n}`: has frontmatter; with an {FILE} a template holds the body only")


def model_at(root: str, commit: str) -> Ontology | None:
    """The commit's model, None without a readable one (no such commit
    here, no file in it, a malformed one)."""
    rc, text = sourcelib.git(root, "show", f"{commit}:{FILE}")
    try:
        return ontology.parse(text) if rc == 0 else None
    except OntologyError:
        return None


def _live_names(model: Ontology) -> set[str]:
    return {*model.types, *model.fields, *model.relations}


def changes(before: Ontology, after: Ontology) -> list[str]:
    """What a commit from before to after did that a change may not do."""
    if before == after:
        return []
    removed = sorted(_live_names(before) - _live_names(after) - set(after.deprecated))
    redefined = sorted(set(before.deprecated) & _live_names(after))
    return [*([f"changed without a version bump (still v{after.version})"] if after.version == before.version else []),
            *([f"removed without deprecation: {_code(removed)}"] if removed else []),
            *([f"redefined, though deprecated before: {_code(redefined)}"] if redefined else [])]


def _last_commit(root: str, committed: Ontology) -> list[Finding]:
    """The last commit that touched the file, against its parents."""
    commit, _, rest = sourcelib.git(root, "log", "-1", "--format=%H%x00%P", "--", FILE)[1].strip().partition("\0")
    parents = [m for p in rest.split() if (m := model_at(root, p)) is not None]
    if not parents or len(parents) < len(rest.split()):
        return []
    if len(parents) == 1:
        return [Finding(HISTORY, f"- commit {commit[:10]}: {c}") for c in changes(parents[0], committed)]
    differ = any(p != parents[0] for p in parents)
    if differ and all(p.version == committed.version for p in parents):
        return [Finding(MERGED, f"- merged two v{committed.version}: bump in the next `schema` commit")]
    return []


def _logged(log: str, version: int) -> bool:
    """Whether a schema or init heading of wiki/log.md names the version."""
    return bool(re.search(rf"^## .*\| *(?:schema|init) *\|.*\bontology v{version}(?!\d)", log,
                          re.MULTILINE | re.IGNORECASE))


def history(root: str, model: Ontology, log: str) -> list[Finding]:
    """How the model came to be what it is; log: wiki/log.md's text."""
    committed = model_at(root, "HEAD")
    found = [] if committed is None else _last_commit(root, committed)
    if committed is not None and committed != model and model.version <= committed.version:
        found.insert(0, Finding(HISTORY, f"- uncommitted changes without a version bump (v{committed.version} is "
                                         f"committed, the file says v{model.version})"))
    if not _logged(log, model.version):
        found.append(Finding(HISTORY, f"- no schema log entry: no `| schema |` or `| init |` heading in `wiki/{LOG}` "
                                      f"names `ontology v{model.version}`"))
    return found


def _malformed(e: OntologyError) -> Finding:
    if len(e.problems) == 1:
        return Finding(MALFORMED, f"- {e.problems[0]}")
    return Finding(MALFORMED, "\n".join([f"- {len(e.problems)} problems:", *(f"  - {p}" for p in e.problems)]))


def all_findings(root: str, model: Ontology, texts: Mapping[str, str]) -> list[Finding]:
    pages = (f for f in page_findings(root, model, texts) if not f.echoes)
    return [*pages, *_templates(root, model), *history(root, model, texts.get(LOG, ""))]


# --- the report --------------------------------------------------------------

def _sections(findings: Sequence[Finding]) -> list[str]:
    """The findings in lint's form, a section per kind."""
    by_kind = [(kind, [f.text for f in findings if f.kind == kind]) for kind in KINDS]
    return [line for kind, texts in by_kind if texts
            for line in ("", f"### {kind.severity}: {kind.title} ({len(texts)})", "", *texts)]


def _count(findings: Sequence[Finding], severity: str) -> int:
    return sum(f.kind.severity == severity for f in findings)


class LintPart(NamedTuple):
    lines: list[str]
    errors: int
    warnings: int
    infos: int
    # The types for lint's INFO on a missing status_as_of: those that may
    # have one. None: no usable model, so the templates say.
    status_types: frozenset[str] | None


def lint_sections(root: str, texts: Mapping[str, str]) -> LintPart:
    """The findings lint adds to its own; texts: path below wiki/ -> text."""
    status_types: frozenset[str] | None = None
    try:
        model = ontology.load(root)
    except OntologyError as e:
        findings = [_malformed(e)]
    else:
        if model is None:
            return LintPart([], 0, 0, 0, None)
        findings = [f for f in all_findings(root, model, texts) if not f.by_lint]
        status_types = frozenset(t.name for t in model.types.values() if STATUS_FIELD in t.optional)
    return LintPart(_sections(findings), _count(findings, "ERROR"), _count(findings, "WARN"),
                    _count(findings, "INFO"), status_types)


# --- the command -------------------------------------------------------------

def resolve(root: str, args: Sequence[str], texts: Mapping[str, str]) -> dict[str, str]:
    """Each argument's path as given -> the page below wiki/, "" for one that is no page."""
    given = [sourcelib.at_file(root, "", arg).replace("\\", "/").removeprefix("./") for arg in args]
    return {path: next((p for p in (path.removeprefix("wiki/"), path) if p in texts and p not in NOT_PAGES), "")
            for path in given}


def no_such_page(unknown: Iterable[str]) -> Die:
    return Die(f"no such page: {', '.join(repr(u) for u in unknown)} (a page is a path such as 'wiki/offers/x.md').")


def _named(root: str, args: Sequence[str], texts: Mapping[str, str]) -> frozenset[str]:
    """The arguments as paths below wiki/; Die for one that is no page."""
    pages = resolve(root, args, texts)
    if unknown := [path for path, page in pages.items() if not page]:
        raise no_such_page(unknown)
    return frozenset(pages.values())


def _report(findings: Sequence[Finding]) -> tuple[str, int]:
    """(the findings as text, how many are errors)."""
    errors = _count(findings, "ERROR")
    lines = [*_sections(findings), "", f"Errors: {errors}. Warnings: {_count(findings, 'WARN')}."]
    return "\n".join(lines[1:]), errors


def _findings_for(root: str, model: Ontology, texts: Mapping[str, str], pages: frozenset[str]) -> list[Finding]:
    return [f for f in page_findings(root, model, texts) if pages.intersection(f.pages) and f.echoes not in pages]


def pages_report(root: str, model: Ontology, pages: frozenset[str]) -> tuple[str, int]:
    """What `check` says of these pages (below wiki/): its text and the number of errors."""
    return _report(_findings_for(root, model, read_texts(root), pages))


def op_check(root: str, args: Sequence[str]) -> int:
    """The findings for the pages in args, or without any for the whole wiki."""
    try:
        model = ontology.load(root)
    except OntologyError as e:
        findings = [_malformed(e)]
    else:
        if model is None:
            sourcelib.out(f"ontology: no {FILE}; nothing to check.")
            return 0
        texts = read_texts(root)
        named = _named(root, args, texts)
        findings = _findings_for(root, model, texts, named) if named else all_findings(root, model, texts)
    text, errors = _report(findings)
    sourcelib.out(text)
    return 1 if errors else 0
