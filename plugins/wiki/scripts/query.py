"""query.py: find a wiki's pages by their frontmatter, only reading.

  {wiki} query [--type <type>...] [--where <field>:<value>...]... [--has <field>]...
  {wiki} query --page <name>
  {wiki} query --cq <id>
  {wiki} query --summary

An option's value is the next argument; '@<file>' is the first line of that
file. More words after --type, or after one --where, are alternatives: any of
the types, any of the values of one field, which each word repeats. The
conditions of the first form all hold for a page listed:
- a type and a field's name are compared exactly, a value casefolded and in
  Unicode's composed form; a list matches by any of its items, a link (asked
  for or on the page) as the slug of its page;
- a deprecated term of `ontology.md` and its replacement are one term, and so
  are a field's old and new value; a note names the old one. A term replaced
  per page type is one term with the replacement for the page's own type. A
  term with no replacement, or none for the page's type, matches only the
  pages that still use it.

--page takes a slug, title or alias, compared by pagelib.fold, or a page's
path; it shows the page, its links both ways and its supersedes chain. When no
page has the name, it lists those the name may mean (may_mean), as candidates.
--cq runs the query stored with a competency question, and shows of each page
also the fields and relations its type lists; --summary counts what the
pages hold, and the pages with a key that can't be read.

Without a usable ontology.md, a key whose items are all links is a relation,
and `<-key` its inverse. index.md and log.md are not pages here.

Exit 0, also when no page is found; 1 when two pages answer to one name or for
a question the ontology doesn't have; 2 for bad usage; 3 for an internal error.
"""

from __future__ import annotations

import os
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import cached_property
from itertools import groupby
from types import MappingProxyType
from typing import NamedTuple

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ontology
import query_view
import sourcelib
from pagelib import fold, page_names, pages_of, props, slug_of, unread_keys
from sourcelib import Die
from wikitext import links_of

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from ontology import Ontology, Question

RELATED = "related"
SUPERSEDES = "supersedes"
NOT_PAGES = ("index.md", "log.md")


# --- the pages -----------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Page:
    path: str  # below the wiki's root
    props: Mapping[str, list[str] | str]
    unread: tuple[str, ...] = ()  # the keys props leaves out

    @property
    def slug(self) -> str:
        return slug_of(self.path)

    @property
    def type(self) -> str:
        return ", ".join(self.values("type"))

    @property
    def title(self) -> str:
        return ", ".join(self.values("title")) or self.slug

    @property
    def folder(self) -> str:
        return self.path.rpartition("/")[0]

    @property
    def names(self) -> tuple[str, ...]:
        return page_names(self.slug, (self.title,), self.values("aliases"))

    def values(self, key: str) -> tuple[str, ...]:
        """The key's items, a scalar as its only one; () without a value."""
        v = self.props.get(key, "")
        return tuple(v) if isinstance(v, list) else (v,) if v else ()


@dataclass(frozen=True)
class Wiki:
    pages: tuple[Page, ...]
    model: Ontology | None
    not_pages: tuple[str, ...] = ()  # the paths of NOT_PAGES the wiki has

    @cached_property
    def by_slug(self) -> Mapping[str, tuple[Page, ...]]:
        ordered = sorted(self.pages, key=lambda p: p.slug)
        return {slug: tuple(pages) for slug, pages in groupby(ordered, key=lambda p: p.slug)}

    def at(self, slug: str) -> Target:
        return Target(slug, self.by_slug.get(slug, ()), next((p for p in self.not_pages if slug_of(p) == slug), ""))


class Target(NamedTuple):
    """What a link names: no page, one, or several that share the slug."""
    slug: str
    pages: tuple[Page, ...]
    not_page: str = ""  # the path of index.md or log.md, when the link names it


def is_link(value: str) -> bool:
    """value is one [[link]] and nothing else."""
    return value.startswith("[[") and value.endswith("]]") and len(links_of(value)) == 1


def comparable(value: str) -> str:
    """A value as two values are compared, a link as the slug of its page."""
    plain = links_of(value)[0] if is_link(value) else value
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", plain).casefold())


def live_name(model: Ontology | None, name: str, page_type: str | None = None) -> str:
    """The live term a deprecated name was replaced by on pages of the type,
    else name itself."""
    return (model and model.replacement(name, page_type)) or name


def same_names(model: Ontology | None, name: str, page_type: str | None = None) -> frozenset[str]:
    """The names a query for name also finds on a page of the type: its live
    term's and every deprecated one's that leads there."""
    live = live_name(model, name, page_type)
    old = model.deprecated if model else ()
    return frozenset((name, live, *(n for n in old if live_name(model, n, page_type) == live)))


# --- pages by type and values ----------------------------------------------------

@dataclass(frozen=True)
class Conditions:
    """Each holds for a page found; one with several values, by any of them."""
    type: tuple[str, ...]  # () for every type
    where: tuple[tuple[str, tuple[str, ...]], ...]
    has: tuple[str, ...]

    @property
    def types(self) -> tuple[tuple[str, ...], ...]:
        """The alternatives of each condition on the page's type."""
        return tuple(names for names in (self.type, *(v for f, v in self.where if f == "type")) if names)

    @property
    def fields(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys((*(field for field, _ in self.where), *self.has)))


class Note(NamedTuple):
    """Something to know about a term of a query: kind is a key of query_view.NOTES."""
    kind: str
    name: str
    other: str = ""
    by_type: tuple[tuple[str, str], ...] = ()  # page type -> the live term there


class Match(NamedTuple):
    page: Page
    shown: tuple[tuple[str, tuple[str, ...]], ...]  # the fields to show, as on the page


class Found(NamedTuple):
    matches: tuple[Match, ...]
    notes: tuple[Note, ...]


def _keys(model: Ontology | None, page: Page, field: str) -> tuple[str, ...]:
    """The page's keys, with a value, that are the field."""
    names = same_names(model, field, page.type)
    return tuple(k for k in page.props if k in names and page.values(k))


def _old_values(model: Ontology | None, field: str, value: str) -> dict[str, str]:
    """The values of the live field that a query for value also finds: old -> new."""
    fixed = model.fields.get(field) if model else None
    replaced = dict(fixed.replaced_values) if fixed else {}
    asked = comparable(value)
    live = comparable(next((new for old, new in replaced.items() if comparable(old) == asked), value))
    return {old: new for old, new in replaced.items() if comparable(new) == live}


def _is_of(model: Ontology | None, page: Page, types: tuple[str, ...]) -> bool:
    return any(page.type in same_names(model, t) for t in types)


def _holds(model: Ontology | None, page: Page, field: str, values: tuple[str, ...]) -> bool:
    """The page has any of the values in the field."""
    held = {comparable(v) for k in _keys(model, page, field) for v in page.values(k)}
    if not held:
        return False
    old = [_old_values(model, live_name(model, field, page.type), value) for value in values]
    return not held.isdisjoint(map(comparable, (*values, *(v for o in old for pair in o.items() for v in pair))))


def _matches(model: Ontology | None, wanted: Conditions, page: Page) -> bool:
    return (all(_is_of(model, page, types) for types in wanted.types)
            and all(_holds(model, page, field, values) for field, values in wanted.where if field != "type")
            and all(_keys(model, page, field) for field in wanted.has))


def _name_note(model: Ontology, name: str, page_type: str | None = None) -> Note | None:
    """page_type: when the name is on one page, that page's type."""
    if name in model.deprecated:
        if live := model.replacement(name, page_type):
            return Note("old", name, live)
        by_type = tuple(model.replacements(name).items())
        return Note("split", name, by_type=by_type) if by_type else Note("dropped", name)
    if name in model.inverses:
        return Note("inverse", name, model.inverses[name])
    known = (*ontology.BUILTIN, *model.types, *model.fields, *model.relations)
    return None if name in known else Note("unknown", name)


def _live_fields(model: Ontology, wanted: Conditions, field: str) -> tuple[str, ...]:
    """The live fields that field stands for on pages of the types asked for."""
    asked = (t for t in model.types if all(t in {live_name(model, n) for n in names} for names in wanted.types))
    return tuple(dict.fromkeys(live_name(model, field, t) for t in (None, *asked)))


def _value_notes(model: Ontology, wanted: Conditions, matches: tuple[Match, ...]) -> list[Note]:
    """A note per old value of a field that was asked for or found."""
    def found(field: str, live: str) -> frozenset[str]:
        return frozenset(comparable(v) for m in matches if live_name(model, field, m.page.type) == live
                         for k in _keys(model, m.page, field) for v in m.page.values(k))

    return [Note("old", f"{live}: {old}", f"{live}: {new}")
            for field, values in wanted.where for live in _live_fields(model, wanted, field)
            for value in values for old, new in _old_values(model, live, value).items()
            if comparable(old) == comparable(value) or comparable(old) in found(field, live)]


def _notes(model: Ontology | None, wanted: Conditions, matches: tuple[Match, ...],
           keys: Iterable[str]) -> tuple[Note, ...]:
    """keys are those of the matches that are a field asked for or to show."""
    if model is None:
        return ()
    types = [t for names in wanted.types for t in names]
    asked = [*types, *wanted.fields]
    found = [*(m.page.type for m in matches if types), *keys]
    names = dict.fromkeys((*asked, *(n for n in found if n in model.deprecated)))
    notes = [n for n in (_name_note(model, name) for name in names) if n]
    return tuple(dict.fromkeys((*notes, *_value_notes(model, wanted, matches))))


def find(wiki: Wiki, wanted: Conditions, also: Mapping[str, tuple[str, ...]] | None = None) -> Found:
    """The pages every condition holds for; also: a type -> the fields its
    pages show besides those asked for."""
    def keys(page: Page) -> tuple[str, ...]:
        listed = (also or {}).get(live_name(wiki.model, page.type), ())
        fields = (*wanted.fields, *(f for f in listed if f != ontology.STATUS_FIELD))
        return tuple(k for f in fields for k in _keys(wiki.model, page, f))

    def match(page: Page, keys: tuple[str, ...]) -> Match:
        shown = dict.fromkeys((*keys, *_keys(wiki.model, page, ontology.STATUS_FIELD)))
        return Match(page, tuple((k, page.values(k)) for k in shown if k not in ("type", "title")))

    found = [(p, keys(p)) for p in wiki.pages if _matches(wiki.model, wanted, p)]
    matches = tuple(match(p, ks) for p, ks in found)
    return Found(matches, _notes(wiki.model, wanted, matches, (k for _, ks in found for k in ks)))


# --- one page and its neighbours ---------------------------------------------------

class Edge(NamedTuple):
    source: Page
    relation: str  # the live name
    slug: str


class Related(NamedTuple):
    target: Target
    here: bool  # listed on the page itself
    there: bool  # listed on the target


class Version(NamedTuple):
    """A page of a supersedes chain."""
    target: Target
    older: tuple[str, ...]  # the slugs it supersedes
    current: bool  # nothing supersedes it
    cycle: bool  # it supersedes itself, through others or not


class Neighbourhood(NamedTuple):
    page: Page
    notes: tuple[Note, ...]
    fields: tuple[tuple[str, tuple[str, ...]], ...]
    outgoing: tuple[tuple[str, Target], ...]
    incoming: tuple[tuple[str, Target], ...]  # by the inverse's name
    related: tuple[Related, ...]
    chain: tuple[Version, ...]  # oldest first; () when no page supersedes another


def named(wiki: Wiki, name: str) -> tuple[Page, ...]:
    """The pages that answer to name: a page's path, else a slug, title or alias."""
    path = unicodedata.normalize("NFC", name.replace("\\", "/").removeprefix("./"))
    if at_path := tuple(p for p in wiki.pages if unicodedata.normalize("NFC", p.path) == path):
        return at_path
    wanted = fold(name)
    return tuple(p for p in wiki.pages
                 if wanted and wanted in map(fold, p.names))


def _is_initial(token: str) -> bool:
    return len(token) == 1 and token.isalpha()


def may_mean(asked: str, name: str) -> bool:
    """The two names may be one thing's: in any order, each word of the shorter
    pairs with its own word of the longer, the same or one the other's initial,
    and a word of three characters or more is the same in both."""
    shorter, longer = sorted((Counter(fold(n).split()) for n in (asked, name)), key=Counter.total)
    if not any(len(word) >= 3 for word in shorter & longer):
        return False

    def unpaired(tokens: Counter[str], other: Counter[str]) -> tuple[Counter[str], Counter[str]]:
        """By first character: the initials, and the words the other name lacks."""
        initials = Counter(t for t in tokens.elements() if _is_initial(t))
        words = Counter(t[0] for t in (tokens - other).elements() if not _is_initial(t))
        return initials, words

    initials, words = unpaired(shorter, longer)
    long_initials, long_words = unpaired(longer, shorter)
    # A word left over needs an initial; an initial takes a word or an initial.
    return words <= long_initials and words + initials <= long_words + long_initials


def candidates(wiki: Wiki, name: str) -> tuple[Page, ...]:
    """The pages that name may mean, when none is named it."""
    return tuple(p for p in wiki.pages if any(may_mean(name, n) for n in p.names))


def _relation(model: Ontology | None, page: Page, key: str) -> str | None:
    """The relation that the key's links are of, None for a field."""
    name = live_name(model, key, page.type)
    if key == RELATED or (model and name in model.relations):
        return name
    if key in ontology.BUILTIN or (model and name in model.fields):
        return None
    return name if all(map(is_link, page.values(key))) else None


def _edges(wiki: Wiki) -> tuple[Edge, ...]:
    return tuple(dict.fromkeys(
        Edge(page, relation, links_of(value)[0])
        for page in wiki.pages for key in page.props if (relation := _relation(wiki.model, page, key))
        for value in page.values(key) if is_link(value)))


def _fields(model: Ontology | None, page: Page) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The page's values that are neither in its heading line nor links of a relation."""
    items = ((k, tuple(v for v in page.values(k) if not (is_link(v) and _relation(model, page, k))))
             for k in page.props if k not in ("title", "type", "sources"))
    return tuple((k, values) for k, values in items if values)


def _reach(start: str, after: Mapping[str, Iterable[str]]) -> frozenset[str]:
    """The slugs after leads to from start, start itself only in a cycle."""
    seen: set[str] = set()
    todo = [start]
    while todo:
        new = set(after.get(todo.pop(), ())) - seen
        seen |= new
        todo.extend(new)
    return frozenset(seen)


def _chain(wiki: Wiki, edges: tuple[Edge, ...], slug: str) -> tuple[Version, ...]:
    """Every page that supersedes links join to slug, over branches and cycles."""
    links = [(e.source.slug, e.slug) for e in edges if e.relation == SUPERSEDES]
    older = {a: tuple(o for _, o in group) for a, group in groupby(sorted(links, key=lambda link: link[0]), key=lambda link: link[0])}
    joined: dict[str, set[str]] = {}
    for a, b in links:
        joined.setdefault(a, set()).add(b)
        joined.setdefault(b, set()).add(a)
    before = {a: _reach(a, older) for a in _reach(slug, joined)}
    replaced = {o for _, o in links}
    # A page supersedes, through others, strictly more than each page it supersedes.
    order = sorted(before, key=lambda a: (len(before[a] | {a}), a))
    return tuple(Version(wiki.at(a), older.get(a, ()), a not in replaced, a in before[a]) for a in order)


def neighbourhood(wiki: Wiki, page: Page) -> Neighbourhood:
    """The page, what it links to and what links to it."""
    model, edges = wiki.model, _edges(wiki)
    inverse = {r.name: r.inverse for r in model.relations.values()} if model else {}
    outgoing = [e for e in edges if e.source == page]
    incoming = [e for e in edges if e.slug == page.slug]
    here = [e.slug for e in outgoing if e.relation == RELATED]
    there = [e.source.slug for e in incoming if e.relation == RELATED]
    old = [n for n in (page.type, *page.props) if model and n in model.deprecated]
    return Neighbourhood(
        page,
        tuple(n for n in (_name_note(model, name, page.type) for name in old) if n) if model else (),
        _fields(model, page),
        tuple((e.relation, wiki.at(e.slug)) for e in outgoing if e.relation != RELATED),
        tuple((inverse.get(e.relation, f"<-{e.relation}"), Target(e.source.slug, (e.source,)))
              for e in incoming if e.relation != RELATED),
        tuple(Related(wiki.at(s), s in here, s in there) for s in dict.fromkeys((*here, *there))),
        _chain(wiki, edges, page.slug))


# --- what the pages hold -------------------------------------------------------------

class TypeSummary(NamedTuple):
    type: str
    pages: int
    folders: Mapping[str, int]
    keys: Mapping[str, int]
    links: Mapping[str, Mapping[str, int]]  # a key whose items are all links -> type of the target -> links


def _type_summary(wiki: Wiki, page_type: str) -> TypeSummary:
    pages = [p for p in wiki.pages if p.type == page_type]
    keys = Counter(k for p in pages for k in p.props)
    links = {k: Counter(query_view.target_type(wiki.at(links_of(v)[0]))
                        for p in pages if all(map(is_link, p.values(k))) for v in p.values(k)) for k in keys}
    return TypeSummary(page_type, len(pages), Counter(p.folder for p in pages), keys,
                       {k: found for k, found in links.items() if found})


def summary(wiki: Wiki) -> tuple[TypeSummary, ...]:
    return tuple(_type_summary(wiki, t) for t in sorted({p.type for p in wiki.pages}))


def unread_pages(wiki: Wiki) -> Mapping[str, int]:
    """Each key that can't be read -> the pages that have it."""
    return Counter(key for p in wiki.pages for key in p.unread)


# --- the command -----------------------------------------------------------------

USAGE = """\
usage: {wiki} query [--type <type>...] [--where <field>:<value>...]... [--has <field>]...
       {wiki} query --page <name>
       {wiki} query --cq <id>
       {wiki} query --summary
An option's value is the next argument, quoted when it holds a space: --page 'Two words'.
More words are alternatives: --type a b, --where field:x field:y (the field repeated)."""


# Each option -> the words it takes, of which all but --summary need one.
MOST_WORDS = MappingProxyType({"--type": sys.maxsize, "--where": sys.maxsize, "--has": 1, "--page": 1, "--cq": 1,
                               "--summary": 0})


class Usage(Exception):  # noqa: N818  # a usage message, named for what it prints
    """Arguments the command doesn't take."""


def _options(argv: list[str]) -> dict[str, list[list[str]]]:
    """Each option given -> the words after it as written, a list for each
    time it was given."""
    options: dict[str, list[list[str]]] = {}
    starts = [i for i, arg in enumerate(argv) if arg.startswith("-")]
    if starts[:1] != [0]:
        raise Usage
    for start, end in zip(starts, [*starts[1:], len(argv)], strict=True):
        option, words = argv[start], argv[start + 1:end]
        if option not in MOST_WORDS or len(words) > MOST_WORDS[option] or not all(words):
            raise Usage
        if not words and option != "--summary":
            raise Usage
        options.setdefault(option, []).append(words)
    alone = options.keys() - {"--type", "--where", "--has"}
    if not options or (alone and len(options) > 1) or any(len(options[o]) > 1 for o in (*alone, "--type")
                                                          if o in options):
        raise Usage
    return options


def _where(words: list[str]) -> tuple[str, tuple[str, ...]]:
    """One field and any of its values, from a `<field>:<value>` for each."""
    parts = [[part.strip() for part in word.partition(":")] for word in words]
    fields = {field for field, _, _ in parts}
    values = tuple(value for _, _, value in parts)
    if len(fields) != 1 or "" in fields or "" in values:
        raise Usage
    return fields.pop(), values


def _conditions(options: Mapping[str, list[list[str]]]) -> Conditions:
    types = tuple(word for words in options.get("--type", []) for word in words)
    if len(types) > 1 and any(":" in t for t in types):  # a condition without its --where
        raise Usage
    return Conditions(types, tuple(map(_where, options.get("--where", []))),
                      tuple(word for words in options.get("--has", []) for word in words))


def read_wiki(root: str, model: Ontology | None) -> Wiki:
    paths = pages_of(f"{root}/wiki")
    texts = ((f"wiki/{p}", sourcelib.read_text(f"{root}/wiki/{p}")) for p in paths if p not in NOT_PAGES)
    return Wiki(tuple(Page(path, props(text), unread_keys(text)) for path, text in texts),
                model, tuple(f"wiki/{p}" for p in NOT_PAGES if p in paths))


def _status_templates(root: str) -> tuple[str, ...]:
    """The templates whose frontmatter has status_as_of, by lint's idea of a
    template: not in a subfolder, not hidden."""
    return tuple(p.removesuffix(".md") for p in pages_of(f"{root}/templates")
                 if "/" not in p and not p.startswith(".")
                 and ontology.STATUS_FIELD in props(sourcelib.read_text(f"{root}/templates/{p}")))


def _load(root: str) -> tuple[Ontology | None, list[str]]:
    """(the ontology if there is a usable one, else the notice of what follows)."""
    try:
        model = ontology.load(root)
    except ontology.OntologyError as e:
        return None, query_view.malformed_notice(len(e.problems))
    return model, [] if model else query_view.untyped_notice()


def _page(wiki: Wiki, name: str) -> list[str]:
    pages = named(wiki, name)
    if len(pages) > 1:
        raise Die(query_view.duplicates(name, pages))
    if not pages:
        return query_view.no_page(name, candidates(wiki, name))
    return query_view.neighbourhood(neighbourhood(wiki, pages[0]))


def answer(wiki: Wiki, question: Question) -> list[str]:
    """The question and the pages its stored query finds, each with what its
    type lists."""
    q = question.query
    listed = {t.name: t.names for t in wiki.model.types.values()} if wiki.model else {}
    found = find(wiki, Conditions(q.type, tuple(q.where.items()), q.has), listed) if q else None
    return query_view.answer(question, found)


def _cq(wiki: Wiki, wanted: str) -> list[str]:
    if wiki.model is None:
        raise Die(f"no usable {ontology.FILE}, so no questions to run.")
    question = next((q for q in wiki.model.cqs if q.id == wanted), None)
    if question is None:
        raise Die(f"no question '{query_view.one_line(wanted)}'; the questions are: {', '.join(q.id for q in wiki.model.cqs) or 'none'}.")
    return answer(wiki, question)


def _main(argv: list[str]) -> int:
    try:
        given = _options(argv)
        root = sourcelib.toplevel(os.getcwd())
        if not root:
            raise Die("not inside a git repo; run from a wiki.")
        options = {o: [[sourcelib.at_file(root, "", w) for w in words] for words in times] for o, times in given.items()}
        wanted = _conditions(options)
    except Usage:
        sourcelib.err(USAGE)
        return 2
    model, notice = _load(root)
    wiki = read_wiki(root, model)
    alone: dict[str, Callable[[str], list[str]]] = {
        "--page": lambda name: _page(wiki, name),
        "--cq": lambda wanted_id: _cq(wiki, wanted_id),
        "--summary": lambda _: query_view.summary(summary(wiki), _status_templates(root), unread_pages(wiki))}
    option = next(iter(options))
    lines = alone[option](" ".join(options[option][0])) if option in alone else query_view.found(find(wiki, wanted))
    sourcelib.out("\n".join(query_view.capped([*notice, *lines])))
    return 0


def main(argv: list[str]) -> int:
    return sourcelib.run_main("query", _main, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
