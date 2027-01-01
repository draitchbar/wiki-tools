"""ontology.py: a wiki's data model, `ontology.md` at the wiki's root.

  {wiki} ontology check ['<page>'...]
  {wiki} ontology show [<type>]
  {wiki} ontology graph [--draft]
  {wiki} ontology migrate [--moves ['<page>'...]] [--apply]

`ontology.md` holds prose for the reader and exactly one ```json block: the
page types, their fields and typed relations, the deprecated terms and the
competency questions the wiki must answer. A wiki without the file works as
it did before there were ontologies.

`load` reads a wiki's file, `read` any file and `parse` any text of one, all
into an `Ontology`; a malformed file is an `OntologyError` with every problem,
each naming its place (`types.offer.folder`, or a line and column of the file).

Every name (types, fields, relations, inverses, deprecated terms and the
BUILTIN fields) is in one namespace. A relation is written on the page in
its own direction only; its inverse is the name of the same link seen from
the target.

`graph` (ontology/graph.py) draws the model, or with `--draft` a draft outside
the wiki, as an SVG file.

Exit 0, also without an ontology.md; 1 for a malformed one, an unknown type
or page, an error `check` (ontology/check.py) finds, no draft or a picture
`graph` can't write, or a page `migrate --apply` (ontology/migrate.py)
refused; 2 for bad usage; 3 for an internal error.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import NamedTuple

from wikiplugin.ontology.rules import BUILTIN as BUILTIN
from wikiplugin.ontology.rules import SAME as SAME
from wikiplugin.ontology.rules import chain, problems
from wikiplugin.shared import sourcelib
from wikiplugin.shared.sourcelib import Die

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from typing import Any

FILE = "ontology.md"
STATUS_FIELD = "status_as_of"

_CONFLICT_START = re.compile(r"^<<<<<<< ", re.MULTILINE)
_CONFLICT_END = re.compile(r"^>>>>>>> ", re.MULTILINE)
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*([^\s`]*)[^`]*")


class OntologyError(Exception):
    """An ontology.md that can't be used, with every problem found in it."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = tuple(problems)
        super().__init__(self.problems)

    def __str__(self) -> str:
        return self.listed(FILE)

    def listed(self, file: str) -> str:
        """The problems, as those of the file."""
        if len(self.problems) == 1:
            return f"{file}: {self.problems[0]}"
        return "\n".join([f"{file} has {len(self.problems)} problems:", *(f"- {p}" for p in self.problems)])


# --- the model ---------------------------------------------------------------

@dataclass(frozen=True)
class Field:
    name: str
    kind: str
    values: tuple[str, ...]  # an enum's, or those a list's items are drawn from; () for any
    replaced_values: Mapping[str, str]  # an old value -> the live one
    definition: str


@dataclass(frozen=True)
class Relation:
    name: str
    definition: str
    to: tuple[str, ...]  # target types; (SAME,) for the type of the page itself
    inverse: str


@dataclass(frozen=True)
class PageType:
    name: str
    definition: str
    folder: str  # below wiki/
    required: tuple[str, ...]
    optional: tuple[str, ...]

    @property
    def names(self) -> tuple[str, ...]:
        """The fields and relations the type lists."""
        return self.required + self.optional


@dataclass(frozen=True)
class Deprecated:
    name: str
    kind: str
    replaced_by: str | Mapping[str, str] | None  # one name, or by live page type
    since: int
    reason: str


class Misfit(NamedTuple):
    """A replacement per type that ends at a term the type doesn't list."""
    entry: str  # the deprecated term whose `replaced_by` is to correct
    page_type: str  # the live type it names
    term: str  # the live term it ends at


@dataclass(frozen=True)
class Query:
    type: tuple[str, ...]  # any of them; () for every type
    where: Mapping[str, tuple[str, ...]]  # field -> any of the values
    has: tuple[str, ...]


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    query: Query | None


@dataclass(frozen=True)
class Ontology:
    version: int
    fields: Mapping[str, Field]
    relations: Mapping[str, Relation]
    types: Mapping[str, PageType]
    deprecated: Mapping[str, Deprecated]
    cqs: tuple[Question, ...]

    @property
    def inverses(self) -> Mapping[str, str]:
        """Each inverse name -> its relation's name."""
        return MappingProxyType({r.inverse: r.name for r in self.relations.values()})

    def domain(self, name: str) -> tuple[str, ...]:
        """The types that list the relation (or field)."""
        return tuple(t.name for t in self.types.values() if name in t.names)

    def targets(self, relation: str, page_type: str) -> tuple[str, ...]:
        """The types the relation may link to from a page of page_type."""
        to = self.relations[relation].to
        return (page_type,) if to == (SAME,) else to

    @cached_property
    def _after(self) -> Mapping[str, str | Mapping[str, str] | None]:
        return {n: d.replaced_by for n, d in self.deprecated.items()}

    def _chain(self, name: str, page_type: str | None) -> tuple[str, ...]:
        """The names from name to its replacement; the page's type is resolved
        first, so it may be a deprecated one."""
        live = chain(self._after, page_type, None)[-1] if page_type else None
        return chain(self._after, name, live)

    def replacement(self, name: str, page_type: str | None = None) -> str | None:
        """The live term that name stands for on a page of page_type, given
        live or deprecated: the end of its chain of replacements. A live name
        is its own.

        None when there is no replacement: the term was dropped, or it is
        replaced per type and page_type is None, unknown, dropped or not
        named. `replacements` tells the two apart. The term may be one the
        type doesn't list: ask `misfit` before renaming a page's key."""
        last = self._chain(name, page_type)[-1]
        return None if last in self.deprecated else last

    def replacements(self, name: str) -> Mapping[str, str]:
        """Each live type -> name's replacement on its pages, for a term
        replaced per type; {} for a live one, one with the same replacement
        on every page, and one dropped everywhere."""
        if self.replacement(name) is not None:
            return {}
        return {t: new for t in self.types if (new := self.replacement(name, t)) is not None}

    def misfit(self, name: str, page_type: str) -> Misfit | None:
        """Why name must keep its place on a page of page_type, given live or
        deprecated: its replacement there comes from an entry per type, but
        the type doesn't list it. The entry named is the last one per type on
        the chain.

        None when the replacement fits, when there is none (`replacement`),
        and for a chain of plain names, which is followed whether or not the
        type lists its end."""
        names = self._chain(name, page_type)
        per_type = [n for n in names if isinstance(self._after.get(n), Mapping)]
        live, term = self.replacement(page_type), names[-1]
        if live is None or not per_type or term in self.deprecated or term in self.types[live].names:
            return None
        return Misfit(per_type[-1], live, term)

    def types_asked(self, *conditions: tuple[str, ...]) -> tuple[str, ...]:
        """The live types whose pages meet every condition on the type, each
        the names it accepts any of, live or deprecated; an empty condition
        asks nothing."""
        named = [{self.replacement(name) for name in names} for names in conditions if names]
        return tuple(t for t in self.types if all(t in types for types in named))

    def status_types(self) -> frozenset[str]:
        """The types whose pages carry status_as_of."""
        return frozenset(self.domain(STATUS_FIELD))

    def allowed(self, page_type: str) -> frozenset[str]:
        """Every key a page of the type may have, the built-in ones too."""
        return frozenset((*BUILTIN, *self.types[page_type].names))


# --- reading the file ----------------------------------------------------------

def validate(data: object) -> Ontology:
    """The JSON block's value as the model; OntologyError with every problem."""
    if found := problems(data):
        raise OntologyError(found)
    return _built(data)


def _built(data: Any) -> Ontology:  # noqa: ANN401
    return Ontology(
        version=data["version"],
        fields=MappingProxyType({n: Field(n, f["kind"], tuple(f.get("values", ())),
                                          MappingProxyType(dict(f.get("replaced_values", {}))), f.get("def", ""))
                                 for n, f in data["fields"].items()}),
        relations=MappingProxyType({n: Relation(n, r["def"], (SAME,) if r["to"] == SAME else tuple(r["to"]),
                                                r["inverse"])
                                    for n, r in data["relations"].items()}),
        types=MappingProxyType({n: PageType(n, t["def"], t["folder"], tuple(t["required"]), tuple(t["optional"]))
                                for n, t in data["types"].items()}),
        deprecated=MappingProxyType({n: Deprecated(n, d["kind"], _built_replacement(d["replaced_by"]), d["since"],
                                                   d["reason"]) for n, d in data["deprecated"].items()}),
        cqs=tuple(Question(q["id"], q["q"], _build_query(q["query"]) if "query" in q else None)
                  for q in data["cqs"]))


def _built_replacement(by: str | dict[str, str] | None) -> str | Mapping[str, str] | None:
    return MappingProxyType(dict(by)) if isinstance(by, dict) else by


def _any_of(v: str | list[str]) -> tuple[str, ...]:
    return (v,) if isinstance(v, str) else tuple(v)


def _build_query(q: dict[str, Any]) -> Query:
    return Query(_any_of(q.get("type", [])), MappingProxyType({n: _any_of(v) for n, v in q.get("where", {}).items()}),
                 tuple(q.get("has", ())))


def _json_block(text: str) -> tuple[int, str]:
    """(the line the only ```json block's content starts on, its content)."""
    lines = text.split("\n")
    blocks: list[tuple[int, str]] = []
    fence, language, start = "", "", 0
    for number, ln in enumerate(lines, 1):
        m = _FENCE.fullmatch(ln)
        if m and not fence:
            fence, language, start = m.group(1), m.group(2), number + 1
        elif m and m.group(1).startswith(fence) and not ln.strip().strip(fence[0]):
            if language == "json":
                blocks.append((start, "\n".join(lines[start - 1:number - 1])))
            fence = ""
    if fence and language == "json":
        raise OntologyError([f"line {start - 1}: the ```json block is not closed"])
    if len(blocks) != 1:
        where = f" (lines {', '.join(str(n - 1) for n, _ in blocks)})" if blocks else ""
        raise OntologyError([f"must hold exactly one ```json block, not {len(blocks)}{where}"])
    return blocks[0]


def _decoded(start: int, block: str) -> tuple[Any, list[str]]:
    """(the block's value, a problem per duplicate key)."""
    twice: list[str] = []

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        names = [k for k, _ in items]
        twice.extend(k for k in dict.fromkeys(names) if names.count(k) > 1)
        return dict(items)

    try:
        data = json.loads(block, object_pairs_hook=pairs)
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except json.JSONDecodeError as e:
        raise OntologyError([f"line {start + e.lineno - 1}, column {e.colno}: not JSON: {e.msg}"]) from None
    except UnicodeEncodeError:
        raise OntologyError(["the JSON block holds half of a surrogate pair (\\ud800 to \\udfff)"]) from None
    except RecursionError:
        raise OntologyError(["the JSON block is nested too deep"]) from None
    except ValueError as e:  # a number with more digits than Python reads
        raise OntologyError([f"the JSON block can't be read: {e}"]) from None
    return data, [f"the key {k!r} is in one object twice" for k in twice]


def parse(text: str) -> Ontology:
    """The text of an ontology.md as the model, or OntologyError."""
    text = text.removeprefix("\ufeff").replace("\r", "")
    if _CONFLICT_START.search(text) and _CONFLICT_END.search(text):
        raise OntologyError(["holds a merge conflict; resolve it first"])
    data, twice = _decoded(*_json_block(text))
    if twice:
        raise OntologyError((*twice, *problems(data)))
    return validate(data)


def load(root: str) -> Ontology | None:
    """The ontology of the wiki at root, None without an ontology.md."""
    return read(f"{root}/{FILE}")


def read(path: str) -> Ontology | None:
    """The ontology in the file, None without the file."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise OntologyError([f"can't be read: {e.strerror}"]) from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        line = raw.count(b"\n", 0, e.start) + 1
        raise OntologyError([f"line {line}: not UTF-8 text"]) from None
    return parse(text)


# --- show ----------------------------------------------------------------------

def _code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


def _section(title: str, lines: Iterable[str], empty: str = "None.") -> list[str]:
    return ["", f"## {title}", "", *(list(lines) or [empty])]


def _type_line(t: PageType) -> str:
    lists = "".join(f" {label}: {_code(names)}." for label, names in (("Required", t.required), ("Optional", t.optional))
                    if names)
    return f"- `{t.name}` (`wiki/{t.folder}/`): {t.definition}{lists}"


def _target(r: Relation) -> str:
    return "the same type" if r.to == (SAME,) else _code(r.to)


def _question_line(q: Question) -> str:
    return f"- `{q.id}`: {q.text} " + (f"`{{wiki}} query --cq {q.id}`" if q.query else "(no query: read the pages)")


def _deprecated_line(model: Ontology, d: Deprecated, page_type: str | None = None) -> str:
    """page_type: only what replaces the term on its pages."""
    live = model.replacement(d.name, page_type)
    new = f"`{live}`" if live else ", ".join(f"`{term}` on `{t}`" for t, term in model.replacements(d.name).items())
    return f"- `{d.name}` ({d.kind}, since v{d.since}): {f'use {new}' if new else 'no replacement'}; {d.reason}"


def show_model(model: Ontology) -> str:
    """The whole model as Markdown."""
    relations = (f"- `{r.name}`: {_code(model.domain(r.name)) or 'no type'} -> {_target(r)}, "
                 f"inverse `{r.inverse}`: {r.definition}" for r in model.relations.values())
    return "\n".join([
        f"# Ontology v{model.version}",
        *_section("Types", map(_type_line, model.types.values())),
        "", f"Types with `{STATUS_FIELD}`: {_code(model.domain(STATUS_FIELD)) or 'none'}.",
        *_section("Relations", relations),
        *_section("Questions the wiki must answer", map(_question_line, model.cqs)),
        *_section("Deprecated", (_deprecated_line(model, d) for d in model.deprecated.values()))])


def _field_line(f: Field, need: str) -> str:
    replaced = "".join(f"; `{old}` is now `{new}`" for old, new in f.replaced_values.items())
    values = f": {_code(f.values)}{replaced}" if f.values else ""
    return f"- `{f.name}` ({need}, {f.kind}{values})" + (f": {f.definition}" if f.definition else "")


def _incoming(model: Ontology, page_type: str) -> list[str]:
    """A line per relation that may link to a page of the type."""
    sources = ((r, [t for t in model.domain(r.name) if page_type in model.targets(r.name, t)])
               for r in model.relations.values())
    return [f"- `{r.inverse}`: from `{r.name}` on {_code(types)}" for r, types in sources if types]


def _placeholder(model: Ontology, page_type: str, name: str) -> str:
    """The skeleton's lines for a required field or relation."""
    if name in model.relations:
        return f'{name}:\n  - "[[<{" or ".join(model.targets(name, page_type))}>]]"'
    f = model.fields[name]
    value = f"<{' | '.join(f.values) or name}>"
    return {"date": f"{name}: YYYY-MM-DD", "list": f"{name}:\n  - {value}"}.get(f.kind, f"{name}: {value}")


def skeleton(model: Ontology, page_type: str) -> str:
    """The frontmatter a new page of the type starts from: the keys every
    page has and the type's required ones."""
    required = sorted((n for n in model.types[page_type].required if n != STATUS_FIELD),
                      key=lambda n: n not in model.relations)
    status = [f"{STATUS_FIELD}: YYYY-MM-DD"] if STATUS_FIELD in model.types[page_type].required else []
    return "\n".join(["---", 'title: "<title>"', f"type: {page_type}", "sources:", '  - "<source citation>"',
                      "related: []", *(_placeholder(model, page_type, n) for n in required),
                      "created: YYYY-MM-DD", "updated: YYYY-MM-DD", *status, "---"])


def show_type(model: Ontology, page_type: str) -> str:
    """One type as Markdown: what a page of it holds and starts from."""
    t = model.types[page_type]
    need = {**dict.fromkeys(t.required, "required"), **dict.fromkeys(t.optional, "optional")}
    fields = (_field_line(model.fields[n], need[n]) for n in t.names if n in model.fields)
    outgoing = (f"- `{r.name}` ({need[r.name]}) -> {_target(r)}, inverse `{r.inverse}`: {r.definition}"
                for r in (model.relations[n] for n in t.names if n in model.relations))
    replaced = (_deprecated_line(model, d, t.name) for d in model.deprecated.values()
                if model.replacement(d.name, t.name) in (t.name, *t.names))
    return "\n".join([
        f"# Type `{t.name}` (ontology v{model.version})", "", t.definition, "",
        f"Folder `wiki/{t.folder}/`, page body from `templates/{t.name}.md`.",
        *_section("Fields", fields),
        *_section("Relations, written on this page", outgoing),
        *_section("Relations from other pages, never written here", _incoming(model, t.name)),
        *_section("Deprecated, now part of this type", replaced),
        *_section("Frontmatter of a new page", ["```yaml", skeleton(model, t.name), "```", "",
                  (f"Only with a value: {_code((*t.optional, 'aliases', 'as_of'))}. "
                  'A relation is always a list of quoted `"[[page]]"` items.')])])


# --- the command ---------------------------------------------------------------

USAGE = ("usage: {wiki} ontology check ['<page>'...] | show [<type>] | graph [--draft] | migrate "
         "[--moves ['<page>'...]] [--apply]")


def _check(root: str, args: list[str]) -> int:
    from wikiplugin.ontology import check as ontology_check  # it imports this module
    return ontology_check.op_check(root, args)


def _graph(root: str, args: list[str]) -> int:
    from wikiplugin.ontology import graph as ontology_graph  # it imports this module
    return ontology_graph.op_graph(root, args)


def _migrate(root: str, args: list[str]) -> int:
    from wikiplugin.ontology import migrate as ontology_migrate  # it imports this module
    return ontology_migrate.op_migrate(root, args)


def op_show(root: str, args: list[str]) -> int:
    model = load(root)
    if model is None:
        sourcelib.out(f"ontology: no {FILE}; nothing to show.")
    elif not args:
        sourcelib.out(show_model(model))
    elif args[0] in model.types:
        sourcelib.out(show_type(model, args[0]))
    else:
        raise Die(f"no type '{args[0]}'; the types are: {', '.join(model.types)}.")
    return 0


class Command(NamedTuple):
    most: int | None  # arguments, None for any number
    run: Callable[[str, list[str]], int]  # of the root and the arguments
    takes_options: bool = False  # run checks which ones


COMMANDS = MappingProxyType({
    "check": Command(None, _check),
    "show": Command(1, op_show),
    "graph": Command(None, _graph, takes_options=True),
    "migrate": Command(None, _migrate, takes_options=True)})


def _main(argv: list[str]) -> int:
    command = COMMANDS.get(argv[0] if argv else "")
    args = argv[1:]
    if (command is None or (command.most is not None and len(args) > command.most)
            or (not command.takes_options and any(a.startswith("-") for a in args))):
        sourcelib.err(USAGE)
        return 2
    root = sourcelib.toplevel(os.getcwd())
    if not root:
        raise Die("not inside a git repo; run from a wiki.")
    return command.run(root, args)


def main(argv: list[str]) -> int:
    return sourcelib.run_main("ontology", _main, argv, refusals=(OntologyError,))
