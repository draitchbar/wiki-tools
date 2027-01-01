"""wc_names.py: what a wiki's ontology.md calls the names wiki-context reads.

Pure: no I/O. wiki-context reads five keys and two types by fixed names. `of`
reads the data model out of a snapshot, the same commit as its pages, and
`fixed` puts what a page holds under the model's name for one of them, or an
old one, under the fixed name; the page's lines, and its type as shown, stay
as written.

The keys are those the core's `query` accepts for the page's type
(plugins/wiki/scripts/wikiplugin/ontology/query.py, same_names; this server never imports the
core, and tests/test_wiki_context_names.py holds the two equal). One
difference: a page's type is compared case folded.

A model that can't be read (malformed in a part read here, or of a newer
format) renames nothing, and says why in fixed words: never the wiki's text.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING, Any

from wc_pages import ONTOLOGY, Page, Snapshot, values
from wc_render import CURRENT, OWN, REJECTED, SUPERSEDED, UNKNOWN

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

COMPONENT, DECISION = "component", "decision"
KINDS = (COMPONENT, DECISION)
TYPE = "type"
PATHS, EXPLAINS, SUPERSEDES, STATUS, STATUS_AS_OF = "paths", "explains", "supersedes", "status", "status_as_of"
KEYS = (PATHS, EXPLAINS, SUPERSEDES, STATUS, STATUS_AS_OF)
FORMAT = 2  # the newest read here
TERM_KINDS = ("type", "field", "relation")
WINS = (REJECTED, SUPERSEDED, OWN, CURRENT)  # of a decision's several statuses, the first here

CONFLICT = "it holds a merge conflict"
NOT_ONE_BLOCK = "it must hold exactly one json block"
NOT_JSON = "its json block can't be read"
NEWER = "its format is newer than this server reads; update wiki-tools"
MALFORMED = "its {part} is malformed"
CYCLE = "its replacements form a cycle"

Replacement = str | Mapping[str, str] | None  # one name, by live page type, or dropped


def folded(text: str) -> str:
    """A type or a value as two of them are compared."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).strip().casefold())


# --- the model ------------------------------------------------------------------

@dataclass(frozen=True)
class Names:
    """The parts of a data model that say what a name stands for; empty,
    with the reason in not_used, for one that can't be read."""
    types: Mapping[str, frozenset[str]] = field(default_factory=dict)  # a live type -> the keys it lists
    after: Mapping[str, Replacement] = field(default_factory=dict)  # a deprecated term -> its replacement
    replaced: Mapping[str, Mapping[str, str]] = field(default_factory=dict)  # a field -> its old values -> the new
    not_used: str = ""

    def _chain(self, name: str, live_type: str | None) -> tuple[str, ...]:
        """The names a term leads to on a page of the live type, itself first."""
        names = [name]
        while names[-1] in self.after:
            new = self.after[names[-1]]
            if isinstance(new, Mapping):
                new = new.get(live_type or "")
            if new is None or new in names:
                break
            names.append(new)
        return tuple(names)

    def _live(self, name: str, live_type: str | None = None) -> str | None:
        """The live term at the end of name's chain, None without one."""
        last = self._chain(name, live_type)[-1]
        return None if last in self.after else last

    def _type_name(self, written: str) -> str:
        """The model's name for a page's type, compared case folded; the
        type case folded when the model has none."""
        name = folded(written)
        if name in self.types or name in self.after:
            return name
        same = sorted(known for known in (*self.types, *self.after) if folded(known) == name)
        return written.strip() if written.strip() in same else next(iter(same), name)

    def live_type(self, written: str) -> str | None:
        """The live type of a page, given its type as written."""
        return self._live(self._type_name(written))

    def live_key(self, name: str, written: str) -> str | None:
        """The live key that stands for name on a page of the type; None for
        one dropped, or not replaced for this type."""
        return self._live(name, self.live_type(written))

    def keys(self, name: str, written: str) -> frozenset[str]:
        """The keys that are name on a page of the type: the live one, every
        old one that leads there, and name itself."""
        live_type = self.live_type(written)
        live = self._live(name, live_type) or name
        return frozenset((name, live, *(old for old in self.after if (self._live(old, live_type) or old) == live)))

    def _types_of(self, kind: str) -> frozenset[str]:
        """The types whose pages are of the kind. A deprecated kind's live
        type is one only if no other old type was merged into it, because
        then not each of its pages is of the kind; an old type that became
        the kind itself is no other."""
        own = self._type_name(kind)
        way = self._chain(own, None)
        live = way[-1]
        if live in self.after or (live != own and live in KINDS):
            return frozenset((own,))
        old = [name for name in self.after if self._live(name) == live]
        merged = own in self.after and any(name not in way and own not in self._chain(name, None) for name in old)
        return frozenset((own,) if merged else (live, *old))

    def kind(self, written: str) -> str:
        """The fixed type a page's type stands for, else its own, case
        folded. A page written with a fixed name is of that type."""
        plain, name = folded(written), self._type_name(written)
        return plain if plain in KINDS else next((k for k in KINDS if name in self._types_of(k)), plain)

    def is_lost(self, kind: str) -> bool:
        """Whether the model replaced or dropped the kind, and its live type
        can't be followed."""
        own = self._type_name(kind)
        return own in self.after and self._types_of(kind) == {own}

    def lists(self, name: str, kind: str) -> bool:
        """Whether a key that the kind's type lists stands for name; for a
        type the model doesn't have, whether the model keeps the name."""
        live = self.live_key(name, kind)
        return live is not None and live in self.types.get(self.live_type(kind) or "", {live})

    def live_status(self, written: str, status: str) -> str:
        """A status, on a page of the type, as the live field's current value."""
        new = self.replaced.get(self.live_key(STATUS, written) or STATUS, {})
        return next((new[old] for old in new if folded(old) == folded(status)), status.strip())

    def status(self, written: str, statuses: Iterable[str]) -> tuple[str, str]:
        """What a decision's statuses say, as (REJECTED, SUPERSEDED, OWN,
        CURRENT or UNKNOWN, the word): the first of WINS. The three words are
        replaced as the page's are."""
        words = {folded(self.live_status(written, word)): word for word in (CURRENT, SUPERSEDED, REJECTED)}
        live = [self.live_status(written, status) for status in statuses if status.strip()]
        found = [(words.get(folded(word), OWN), word) for word in live]
        return min(found, key=lambda f: WINS.index(f[0]), default=(UNKNOWN, ""))


# --- reading the file --------------------------------------------------------------
# The core's reading (plugins/wiki/scripts/wikiplugin/ontology/ontology.py) of the same text.

_CONFLICT = (re.compile(r"^<<<<<<< ", re.MULTILINE), re.compile(r"^>>>>>>> ", re.MULTILINE))
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*([^\s`]*)[^`]*")


def _json_blocks(lines: Sequence[str]) -> list[str]:
    """The content of each ```json block; one not closed counts as two, so
    that it is never the only one."""
    blocks: list[str] = []
    fence, language, start = "", "", 0
    for number, ln in enumerate(lines, 1):
        m = _FENCE.fullmatch(ln)
        if m and not fence:
            fence, language, start = m.group(1), m.group(2), number
        elif m and m.group(1).startswith(fence) and not ln.strip().strip(fence[0]):
            if language == "json":
                blocks.append("\n".join(lines[start:number - 1]))
            fence = ""
    return [*blocks, "", ""] if fence and language == "json" else blocks


def _decoded(block: str) -> tuple[Any, str]:
    """(the block's value, "") or (None, why it can't be read)."""
    twice: list[str] = []

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        found = dict(items)
        if len(found) < len(items):
            twice.append("")
        return found

    try:
        data = json.loads(block, object_pairs_hook=pairs)
        json.dumps(data, ensure_ascii=False).encode("utf-8")  # half of a surrogate pair can't be shown
    except (ValueError, RecursionError):
        return None, NOT_JSON
    return (None, NOT_JSON) if twice else (data, "")


def _is_name(v: object) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _is_object(v: object, item: Callable[[Any], bool]) -> bool:
    return isinstance(v, dict) and all(map(item, v.values()))


def _is_type(v: object) -> bool:
    return isinstance(v, dict) and all(
        isinstance(names := v.get(part), list) and all(map(_is_name, names)) for part in ("required", "optional"))


def _is_field(v: object) -> bool:
    return isinstance(v, dict) and _is_object(v.get("replaced_values", {}), _is_name)


def _is_deprecated(data: Mapping[str, Any], v: object) -> bool:
    """A term with its replacements: each a term of its kind, live or
    deprecated, and one per page type, new in format 2, for live types."""
    if not isinstance(v, dict) or v.get("kind") not in TERM_KINDS or "replaced_by" not in v:
        return False
    new = v["replaced_by"]
    if isinstance(new, dict):
        live = set(data["types"]) - set(data["deprecated"])
        return (data["format"] > 1 and v["kind"] != "type" and bool(new) and set(new) <= live
                and all(_kind_of(data, name) == v["kind"] for name in new.values()))
    return new is None or _kind_of(data, new) == v["kind"]


def _kind_of(data: Mapping[str, Any], name: object) -> str:
    """The kind of a live or deprecated term, "" for no term."""
    if not isinstance(name, str):
        return ""
    old = data["deprecated"].get(name)
    if isinstance(old, dict) and old.get("kind") in TERM_KINDS:
        return str(old["kind"])
    return next((kind for kind in TERM_KINDS if name in data[f"{kind}s"]), "")


def _has_cycle(after: Mapping[str, Replacement]) -> bool:
    """Over all the replacements, whatever the page types."""
    graph = {name: tuple(new.values()) if isinstance(new, Mapping) else () if new is None else (new,)
             for name, new in after.items()}
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        return True
    return False


def _names(data: Any) -> Names:  # noqa: ANN401 (any JSON value)
    """The json block's value as Names, whatever its shape."""
    if not isinstance(data, dict):
        return Names(not_used=MALFORMED.format(part="json block"))
    number = data.get("format")
    if type(number) is not int or number < 1:
        return Names(not_used=MALFORMED.format(part="format"))
    if number > FORMAT:
        return Names(not_used=NEWER)
    rules: tuple[tuple[str, Callable[[Any], bool]], ...] = (
        ("types", _is_type), ("fields", _is_field), ("relations", lambda _: True),
        ("deprecated", lambda v: _is_deprecated(data, v)))
    wrong = next((part for part, rule in rules if not _is_object(data.get(part), rule)), "")
    if wrong:
        return Names(not_used=MALFORMED.format(part=wrong))
    after = {name: old["replaced_by"] for name, old in data["deprecated"].items()}
    if _has_cycle(after):
        return Names(not_used=CYCLE)
    return Names({name: frozenset((*t["required"], *t["optional"])) for name, t in data["types"].items()}, after,
                 {name: f.get("replaced_values", {}) for name, f in data["fields"].items()})


def read(text: str) -> Names:
    """The text of an ontology.md as Names."""
    text = text.removeprefix("\ufeff").replace("\r", "")
    if all(mark.search(text) for mark in _CONFLICT):
        return Names(not_used=CONFLICT)
    blocks = _json_blocks(text.split("\n"))
    if len(blocks) != 1:
        return Names(not_used=NOT_ONE_BLOCK)
    data, why = _decoded(blocks[0])
    return Names(not_used=why) if why else _names(data)


def of(snapshot: Snapshot) -> Names | None:
    """The names at the snapshot's commit; None without an ontology.md."""
    page = snapshot.pages.get(ONTOLOGY)
    return read("\n".join(page.lines)) if page else None


# --- the pages under the fixed names ----------------------------------------------------

def _renamed(page: Page, kind: str, keys: Mapping[str, frozenset[str]]) -> Page:
    """The page with its kind as its `type` prop and, under each fixed key,
    the values of all the keys it holds that stand for it, in its order."""
    held = {name: [key for key in page.props if key in same and values(page, key)] for name, same in keys.items()}
    found = {name: list(dict.fromkeys(v for key in own for v in values(page, key)))
             for name, own in held.items() if own and own != [name]}
    typed = {TYPE: kind} if kind != folded(page.type) else {}
    return replace(page, props={**page.props, **found, **typed}) if found or typed else page


def fixed(names: Names, snapshot: Snapshot) -> Snapshot:
    """The snapshot with what each page holds under the fixed names."""
    by_type = {written: (names.kind(written), {name: names.keys(name, written) for name in KEYS})
               for written in {page.type for page in snapshot.pages.values()}}
    return replace(snapshot, pages={path: _renamed(page, *by_type[page.type]) for path, page in snapshot.pages.items()})
