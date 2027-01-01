"""ontology/rules.py: the format of `ontology.md`'s JSON block, as rules.

`problems` lists everything wrong with the block's value, each problem naming
its JSON path (`types.offer.folder`). Each rule is a function of the path and
the value there that yields a line per fault, and holds for a value of any
type, so a malformed file is always a list of problems.

Format 2 adds three forms to format 1: a replacement per page type, any-of in
a question's `type` and `where`, and fixed `values` on a list. A file that
uses one must say `"format": 2`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from types import MappingProxyType

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from typing import Any

    Rule = Callable[[str, Any], Iterable[str]]  # (JSON path, value) -> the problems

FORMAT = 2  # the newest this plugin reads
# The fields every type has without declaring them.
BUILTIN = ("title", "type", "sources", "related", "created", "updated", "as_of", "aliases")
SAME = "same"  # a relation's `to`: pages of the type that carries it
FIELD_KINDS = ("text", "date", "list", "enum")
TERM_KINDS = ("type", "field", "relation")
MAX_TYPES = 15
MIN_CQS, MAX_CQS = 5, 15

_TYPE_NAME = re.compile(r"[a-z][a-z0-9_-]*")
_KEY_NAME = re.compile(r"[a-z][a-z_]*")
_OLD_NAME = re.compile(r"[A-Za-z0-9_-]+")
_CQ_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_NOT_IN_FOLDER = re.compile(r'[\\:*?"<>|]')


def chain(after: Mapping[str, Any], name: str, page_type: str | None) -> tuple[str, ...]:
    """The names a term leads to for a page of the live type, itself first.
    after: each deprecated term's `replaced_by`. The last name is in after
    when there is no replacement: dropped, none for the type, or a cycle."""
    names = [name]
    while names[-1] in after:
        new = after[names[-1]]
        if isinstance(new, Mapping):
            new = new.get(page_type)
        if not isinstance(new, str) or new in names:
            break
        names.append(new)
    return tuple(names)


@dataclass(frozen=True)
class _Terms:
    """The names a model declares, read from data that may be malformed."""
    live: Mapping[str, frozenset[str]]  # by kind
    deprecated: Mapping[str, Any]
    after: Mapping[str, Any]  # a deprecated term -> its `replaced_by`
    values: Mapping[str, list[Any]]  # a field's fixed values, the replaced ones too
    format: int | None
    version: int | None

    def kind_of(self, name: str) -> str:
        """The kind of a live or deprecated term, "" for no term."""
        old = self.deprecated.get(name)
        if isinstance(old, dict) and old.get("kind") in TERM_KINDS:
            return str(old["kind"])
        return next((k for k in TERM_KINDS if name in self.live[k]), "")

    def replacement(self, name: str, page_type: str | None = None) -> str | None:
        """The live term at the end of name's chain, None without one."""
        last = chain(self.after, name, page_type)[-1]
        return None if last in self.after else last


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    v = data.get(key)
    return v if isinstance(v, dict) else {}


def _terms(data: dict[str, Any]) -> _Terms:
    fields = _table(data, "fields")
    deprecated = _table(data, "deprecated")
    number, version = data.get("format"), data.get("version")
    return _Terms(
        live={"type": frozenset(_table(data, "types")), "field": frozenset(fields),
              "relation": frozenset(_table(data, "relations"))},
        deprecated=deprecated,
        after={name: d.get("replaced_by") for name, d in deprecated.items() if isinstance(d, dict)},
        values={name: [*f["values"], *_table(f, "replaced_values")] for name, f in fields.items()
                if isinstance(f, dict) and f.get("kind") in ("enum", "list") and isinstance(f.get("values"), list)},
        format=number if type(number) is int else None,
        version=version if type(version) is int and version >= 1 else None)


def _shown(v: object) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    s = s if len(s) <= 60 else s[:59] + "…"
    return repr(s) if isinstance(v, str) else s


def _at(path: str, key: str) -> str:
    if not _OLD_NAME.fullmatch(key):
        return f"{path}[{_shown(key)}]"
    return f"{path}.{key}" if path else key


def _object(path: str, v: object, required: Mapping[str, Rule],
            optional: Mapping[str, Rule] = MappingProxyType({})) -> Iterator[str]:
    """An object with every required key, no unknown one, and each value
    kept to its key's rule."""
    if not isinstance(v, dict):
        yield f"{path or 'the JSON block'}: must be an object, not {_shown(v)}"
        return
    rules = {**required, **optional}
    yield from (f"{_at(path, k)}: missing" for k in required if k not in v)
    yield from (f"{_at(path, k)}: unknown key (known: {', '.join(rules)})" for k in v if k not in rules)
    for k, rule in rules.items():
        if k in v:
            yield from rule(_at(path, k), v[k])


def _named(names: re.Pattern[str], rule: Rule, path: str, v: object) -> Iterator[str]:
    """An object from names to values, each kept to the rule."""
    if not isinstance(v, dict):
        yield f"{path}: must be an object, not {_shown(v)}"
        return
    for name, value in v.items():
        if not names.fullmatch(name):
            yield f"{_at(path, name)}: a name here must match {names.pattern}"
        yield from rule(_at(path, name), value)


def _array(rule: Rule, path: str, v: object) -> Iterator[str]:
    if not isinstance(v, list):
        yield f"{path}: must be a list, not {_shown(v)}"
        return
    for i, item in enumerate(v):
        yield from rule(f"{path}[{i}]", item)


def _unique(path: str, v: object) -> Iterator[str]:
    """No string twice in the list v."""
    strings = [s for s in v if isinstance(s, str)] if isinstance(v, list) else []
    yield from (f"{path}: {_shown(s)} is listed twice" for s in dict.fromkeys(strings) if strings.count(s) > 1)


def _line(path: str, v: object) -> Iterator[str]:
    if not isinstance(v, str):
        yield f"{path}: must be text, not {_shown(v)}"
    elif not v.strip():
        yield f"{path}: is empty"
    elif _CONTROL.search(v):
        yield f"{path}: must be one line without control characters"
    elif v != v.strip():
        yield f"{path}: starts or ends with a space"


def _count(path: str, v: object) -> Iterator[str]:
    if type(v) is not int or v < 1:
        yield f"{path}: must be a whole number of 1 or more, not {_shown(v)}"


def _one_of(choices: tuple[str, ...], path: str, v: object) -> Iterator[str]:
    if v not in choices:
        yield f"{path}: must be one of {', '.join(choices)}, not {_shown(v)}"


def _format_2(terms: _Terms, path: str, form: str) -> Iterator[str]:
    """form, at path, is not in format 1."""
    if terms.format == 1:
        yield f'{path}: {form} needs "format": 2'


def _any_of(terms: _Terms, things: str, rule: Rule, path: str, v: object) -> Iterator[str]:
    """One text, or a list of two or more different ones, each kept to the rule."""
    if not isinstance(v, list):
        yield from rule(path, v)
    elif len(v) < 2:
        yield f"{path}: a list here holds two or more {things}; write a single one as text"
    else:
        yield from _format_2(terms, path, f"any of several {things}")
        yield from _array(rule, path, v)
        yield from _unique(path, v)


def _texts(path: str, v: object) -> list[tuple[str, str]]:
    """The (path, text) of each text in v, one or any-of."""
    items = [(f"{path}[{i}]", item) for i, item in enumerate(v)] if isinstance(v, list) else [(path, v)]
    return [(at, item) for at, item in items if isinstance(item, str)]


def _live(terms: _Terms, kinds: tuple[str, ...], path: str, v: object) -> Iterator[str]:
    """The name of a live term of one of the kinds."""
    if isinstance(v, str) and v in terms.deprecated:
        yield f"{path}: {_shown(v)} is deprecated; name a live {' or '.join(kinds)}"
    else:
        yield from _known(terms, kinds, path, v)


def _known(terms: _Terms, kinds: tuple[str, ...], path: str, v: object) -> Iterator[str]:
    """The name of a term of one of the kinds, live or deprecated."""
    wanted = " or ".join(kinds)
    if not isinstance(v, str):
        yield f"{path}: must be the name of a {wanted}, not {_shown(v)}"
    elif terms.kind_of(v) not in kinds:
        yield f"{path}: {_shown(v)} is not a {wanted} of this ontology"


def _format(path: str, v: object) -> Iterator[str]:
    if type(v) is not int or v < 1:
        yield f"{path}: must be 1 or {FORMAT}, not {_shown(v)}"


def _field(terms: _Terms, path: str, v: object) -> Iterator[str]:
    yield from _object(path, v, {"kind": partial(_one_of, FIELD_KINDS)},
                       {"values": _fixed_values, "replaced_values": partial(_named, re.compile(r"(?s).*"), _line),
                        "def": _line})
    if not isinstance(v, dict):
        return
    if v.get("kind") == "enum":
        if "values" not in v:
            yield f"{path}.values: missing (an enum lists its values)"
        yield from _replaced_values(f"{path}.replaced_values", v)
    elif v.get("kind") == "list":
        if "values" in v:
            yield from _format_2(terms, f"{path}.values", "a list with fixed values")
        elif "replaced_values" in v:
            yield f"{path}.replaced_values: only for a list with values"
        yield from _replaced_values(f"{path}.replaced_values", v)
    else:
        kinds = "enum" if terms.format == 1 else "enum or list"
        yield from (f"{path}.{k}: only for kind {kinds}" for k in ("values", "replaced_values") if k in v)


def _fixed_values(path: str, v: object) -> Iterator[str]:
    yield from _array(_line, path, v)
    yield from _unique(path, v)
    if v == []:
        yield f"{path}: is empty"


def _replaced_values(path: str, field: dict[str, Any]) -> Iterator[str]:
    """Each old value is gone from `values`, each new one is there."""
    values = field.get("values")
    if not isinstance(values, list):
        return
    for old, new in _table(field, "replaced_values").items():
        yield from _line(f"{path} key {_shown(old)}", old)
        if old in values:
            yield f"{_at(path, old)}: {_shown(old)} is still in values"
        if isinstance(new, str) and new not in values:
            yield f"{_at(path, old)}: {_shown(new)} is not in values"


def _relation(terms: _Terms, path: str, v: object) -> Iterator[str]:
    yield from _object(path, v, {"def": _line, "to": partial(_to, terms), "inverse": _inverse})


def _to(terms: _Terms, path: str, v: object) -> Iterator[str]:
    if v == SAME:
        return
    if not isinstance(v, list) or not v:
        yield f'{path}: must be a list of types or "{SAME}", not {_shown(v)}'
        return
    yield from _array(partial(_live, terms, ("type",)), path, v)
    yield from _unique(path, v)


def _inverse(path: str, v: object) -> Iterator[str]:
    if not isinstance(v, str) or not _KEY_NAME.fullmatch(v):
        yield f"{path}: must be a name matching {_KEY_NAME.pattern}, not {_shown(v)}"


def _supersedes(relations: dict[str, Any]) -> Iterator[str]:
    """The one relation every ontology has."""
    if "supersedes" not in relations:
        yield "relations.supersedes: missing (every ontology has it)"
        return
    v = relations["supersedes"]
    if isinstance(v, dict):
        yield from (f'relations.supersedes.{k}: must be "{want}", not {_shown(v[k])}'
                    for k, want in (("to", SAME), ("inverse", "superseded_by")) if k in v and v[k] != want)


def _type(terms: _Terms, path: str, v: object) -> Iterator[str]:
    names = partial(_array, partial(_type_key, terms))
    yield from _object(path, v, {"def": _line, "folder": _folder, "required": names, "optional": names})
    if isinstance(v, dict):
        lists = [v.get("required"), v.get("optional")]
        yield from _unique(path, [n for names in lists if isinstance(names, list) for n in names])


def _type_key(terms: _Terms, path: str, v: object) -> Iterator[str]:
    if isinstance(v, str) and v in BUILTIN:
        yield f"{path}: {_shown(v)} is built in, on every type; don't list it"
    else:
        yield from _live(terms, ("field", "relation"), path, v)


def _folder(path: str, v: object) -> Iterator[str]:
    """A folder below wiki/, as a relative path every platform takes."""
    if not isinstance(v, str):
        yield from _line(path, v)
        return
    parts = v.split("/")
    if (_CONTROL.search(v) or _NOT_IN_FOLDER.search(v)
            or any(not p or p != p.strip() or p.endswith(".") for p in parts)):
        yield f"{path}: must be a relative folder below wiki/, such as people, not {_shown(v)}"
    elif parts[0] == "wiki":
        yield f"{path}: is relative to wiki/, so leave out the leading wiki, not {_shown(v)}"


def _types_count(types: dict[str, Any]) -> Iterator[str]:
    if not 1 <= len(types) <= MAX_TYPES:
        yield f"types: must hold 1 to {MAX_TYPES} types, not {len(types)}"
    yield from (f"types.{n}: a type says what its pages are; no catch-all type" for n in ("misc", "other") if n in types)
    if SAME in types:
        yield f"types.{SAME}: is the word a relation's `to` uses for the page's own type; pick another name"


def _deprecated(terms: _Terms, path: str, v: object) -> Iterator[str]:
    kind = v.get("kind") if isinstance(v, dict) else None
    yield from _object(path, v, {"kind": partial(_one_of, TERM_KINDS),
                                 "replaced_by": partial(_replaced_by, terms, kind),
                                 "since": _count, "reason": _line})
    if not isinstance(v, dict):
        return
    since = v.get("since")
    if type(since) is int and terms.version is not None and since > terms.version:
        yield f"{path}.since: {since} is above the ontology's version {terms.version}"


def _replaced_by(terms: _Terms, kind: object, path: str, v: object) -> Iterator[str]:
    """A name, null for a dropped term, or an object of page type -> name."""
    if v is None:
        return
    if not isinstance(v, dict):
        yield from _successor(terms, kind, "a name, an object from page types to names, or null", path, v)
    elif kind == "type":
        yield f"{path}: a type has one replacement or null, not one per type"
    elif not v:
        yield f"{path}: is empty; write null for a term without a replacement"
    else:
        yield from _format_2(terms, path, "a replacement per type")
        for page_type, new in v.items():
            at = _at(path, page_type)
            yield from _live(terms, ("type",), at, page_type)
            yield from _successor(terms, kind, "a name (leave out a type without a replacement)", at, new)


def _successor(terms: _Terms, kind: object, wanted: str, path: str, v: object) -> Iterator[str]:
    """The name of a term of the kind, live or deprecated."""
    if not isinstance(v, str):
        yield f"{path}: must be {wanted}, not {_shown(v)}"
    elif kind in TERM_KINDS and terms.kind_of(v) != kind:
        yield f"{path}: {_shown(v)} is not a {kind}, live or deprecated"


def _cycles(terms: _Terms) -> Iterator[str]:
    """A problem for each name that is the first, in sort order, of a cycle
    over all the replacements, whatever the page types."""
    after = {name: tuple(new for new in (by.values() if isinstance(by, dict) else (by,)) if isinstance(new, str))
             for name, by in terms.after.items()}
    for name in after:
        if cycle := _cycle(after, name):
            yield f"{_at('deprecated', name)}.replaced_by: a cycle: {' -> '.join(_at('', n) for n in cycle)}"


def _cycle(after: Mapping[str, tuple[str, ...]], first: str) -> tuple[str, ...]:
    """A shortest way from first back to it that passes no name sorted before
    it, () when there is none."""
    ways: dict[str, tuple[str, ...]] = {first: (first,)}
    todo = [first]
    for name in todo:  # grows: breadth first
        for new in after.get(name, ()):
            if new == first:
                return (*ways[name], first)
            if new > first and new not in ways:
                ways[new] = (*ways[name], new)
                todo.append(new)
    return ()


def _namespace(data: dict[str, Any]) -> Iterator[str]:
    """Each name is declared once, over every kind of term."""
    declared = [(name, _at(table, name)) for table in ("types", "fields", "relations", "deprecated")
                for name in _table(data, table)]
    inverses = [(r["inverse"], f"{_at('relations', name)}.inverse")
                for name, r in _table(data, "relations").items()
                if isinstance(r, dict) and isinstance(r.get("inverse"), str)]
    owner = dict.fromkeys(BUILTIN, "a built-in field")
    for name, path in declared + inverses:
        if name in owner:
            yield f"{path}: the name {_shown(name)} is already used by {owner[name]}"
        else:
            owner[name] = path


def _question(terms: _Terms, path: str, v: object) -> Iterator[str]:
    yield from _object(path, v, {"id": _cq_id, "q": _line}, {"query": partial(_query, terms)})


def _cq_id(path: str, v: object) -> Iterator[str]:
    if not isinstance(v, str) or not _CQ_ID.fullmatch(v):
        yield f"{path}: must be kebab-case, not {_shown(v)}"


def _query(terms: _Terms, path: str, v: object) -> Iterator[str]:
    yield from _object(path, v, {}, {
        "type": partial(_any_of, terms, "types", partial(_known, terms, ("type",))),
        "where": partial(_where, terms, _asked_types(terms, v)),
        "has": partial(_array, partial(_query_key, terms))})
    if isinstance(v, dict) and not any(v.values()):
        yield f"{path}: names no type, where or has"


def _query_key(terms: _Terms, path: str, v: object) -> Iterator[str]:
    if not isinstance(v, str) or v not in BUILTIN:
        yield from _known(terms, ("field", "relation"), path, v)


def _asked_types(terms: _Terms, query: object) -> tuple[str, ...]:
    """The live types whose pages the query may find: all when it names none.
    Ontology.types_asked, on the JSON before there is a model."""
    q = query if isinstance(query, dict) else {}
    conditions = [v for v in (q.get("type"), _table(q, "where").get("type")) if v]
    named = [{terms.replacement(text) for _, text in _texts("", v)} for v in conditions]
    return tuple(t for t in sorted(terms.live["type"]) if all(t in types for types in named))


def _where(terms: _Terms, asked: tuple[str, ...], path: str, v: object) -> Iterator[str]:
    yield from _named(_OLD_NAME, partial(_any_of, terms, "values", _line), path, v)
    for name, value in v.items() if isinstance(v, dict) else ():
        at = _at(path, name)
        yield from _query_key(terms, at, name)
        rule: Rule = (partial(_known, terms, ("type",)) if name == "type"
                      else partial(_value_of, terms, _judging_fields(terms, asked, name)))
        for place, text in _texts(at, value):
            yield from rule(place, text)


def _judging_fields(terms: _Terms, asked: tuple[str, ...], name: str) -> tuple[str, ...]:
    """The fields whose fixed values a value asked for under name must be
    among: the field itself, or for a term replaced per type its replacements
    on the types asked about. () when any value will do."""
    if name in terms.values:
        return (name,)
    if name not in terms.after or terms.replacement(name):
        return ()
    fields = tuple(dict.fromkeys(new for t in asked if (new := terms.replacement(name, t))))
    return fields if all(f in terms.values for f in fields) else ()


def _value_of(terms: _Terms, fields: tuple[str, ...], path: str, v: object) -> Iterator[str]:
    if fields and not any(v in terms.values[f] for f in fields):
        yield f"{path}: {_shown(v)} is not a value of {' or '.join(_at('', f) for f in fields)}"


def _cqs(terms: _Terms, path: str, v: object) -> Iterator[str]:
    yield from _array(partial(_question, terms), path, v)
    if not isinstance(v, list):
        return
    yield from _unique(f"{path} ids", [q.get("id") for q in v if isinstance(q, dict)])
    if not MIN_CQS <= len(v) <= MAX_CQS and (v or terms.version != 1):
        yield f"{path}: must hold {MIN_CQS} to {MAX_CQS} questions (none only at version 1), not {len(v)}"


def problems(data: object) -> tuple[str, ...]:
    """Everything wrong with the JSON block's value, each naming its path."""
    top = data if isinstance(data, dict) else {}
    if type(top.get("format")) is int and top["format"] > FORMAT:
        return (f"format: {_shown(top['format'])} is newer than this plugin reads ({FORMAT}); update the plugin",)
    terms = _terms(top)
    found = list(_object("", data, {
        "format": _format, "version": _count,
        "fields": partial(_named, _KEY_NAME, partial(_field, terms)),
        "relations": partial(_named, _KEY_NAME, partial(_relation, terms)),
        "types": partial(_named, _TYPE_NAME, partial(_type, terms)),
        "deprecated": partial(_named, _OLD_NAME, partial(_deprecated, terms)),
        "cqs": partial(_cqs, terms)}))
    if isinstance(top.get("relations"), dict):
        found.extend(_supersedes(top["relations"]))
    if isinstance(top.get("types"), dict):
        found.extend(_types_count(top["types"]))
    return (*found, *_namespace(top), *_cycles(terms))
