"""pagelib.py: reading a wiki's pages, shared by lint, ontology, query
and sync-status (which only counts them).

The page list and slugs are lint's identities of a page (lint.py's docstring
has their rules); a link's is wikitext.py's. `props` reads a page's
frontmatter by the grammar the wikis use, which is less than YAML:
- `key: value`, one pair of quotes stripped (escapes undone as YAML does);
- `key: [a, "b, c"]`;
- `key:` with `- item` lines below it, all at the first item's indent.
A comment (`#` first or after a space, outside quotes) is dropped. A nested
map gives its key no value; any other line is ignored, and `unread_keys`
names the keys such lines hold. `key_lines` says where each key, value and
list item stands, for an edit of the line.
"""

from __future__ import annotations

import os
import re
import sys
import unicodedata
from typing import NamedTuple

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import contract
from hookjson import lower
from wikitext import _LINK, _SP

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable

# A run of + or # that doesn't end a word (fold): at its start, or inside it.
_NOT_AT_END = re.compile(r"(?<!\S)[+#]+|[+#]+(?=[^\s+#])")

_FENCE = re.compile(r"---[ \t\n\v\f\r]*")
_PROP = re.compile(r"([A-Za-z0-9_-]+):(.*)", re.ASCII | re.DOTALL)
# A line that reads as a top-level key, whatever its characters.
_KEY_LINE = re.compile(r"([^ \t#-].*?):(?:[ \t]|$)")
_ITEM = re.compile(r"([ \t]*)-(?:[ \t]+(.*))?", re.DOTALL)
_NESTED = re.compile(r"[ \t]+[^\s-][^:]*:(?:\s|$)")
_DQ_ESC = re.compile(r'\\(["\\])')
# A value up to its comment; a quote opens only where an item can start.
_NO_COMMENT = re.compile(r"""(?:(?<![^ \t,\[])(?:"(?:\\.|[^"\\])*"|'(?:''|[^'])*')|(?<=[^ \t])\#|[^#])*""", re.DOTALL)
# An inline list's next item: quoted, or plain up to a comma outside a [[link]].
_INLINE_ITEM = re.compile(r"""\s*("(?:\\.|[^"\\])*"|'(?:''|[^'])*'|(?:\[\[[^\]]*\]\]|[^,])*?)\s*(?:,|\Z)""",
                          re.DOTALL)


def _key(s: str) -> bytes:
    return contract.bytes_key(s)


def pages_of(wiki: str) -> list[str]:
    """Regular *.md files below wiki/ (find -type f), relative, byte order."""
    found: list[str] = []

    def walk(d: str, rel: str) -> None:
        try:
            entries = list(os.scandir(d))
        except OSError:
            return
        for e in entries:
            r = rel + e.name
            try:
                if e.is_dir(follow_symlinks=False):
                    walk(e.path, r + "/")
                elif e.is_file(follow_symlinks=False) and e.name.endswith(".md"):
                    found.append(r)
            except OSError:
                continue

    walk(wiki, "")
    return sorted(found, key=_key)


def slug_of(p: str) -> str:
    return lower(p.rsplit("/", 1)[-1].removesuffix(".md"))


def page_names(slug: str, titles: Iterable[str], aliases: Iterable[str]) -> tuple[str, ...]:
    """The names a page answers to, as written; two are compared by fold."""
    return (slug, *titles, *aliases)


def fold(name: str) -> str:
    """A name as two names are compared: NFKC, casefolded, every run of
    characters that are not letters, digits or marks one space. A run of `+`
    or `#` that ends a word stays, so C, C++ and C# are three names; in
    `Offer #2` and `a+b` it is a space."""
    kept = (c if unicodedata.category(c)[0] in "LMN" or c in "+#" else " "
            for c in unicodedata.normalize("NFKC", name).casefold())
    return " ".join(_NOT_AT_END.sub(" ", "".join(kept)).split())


def _uncommented(s: str) -> str:
    m = _NO_COMMENT.match(s.strip(_SP))
    return m.group().rstrip(_SP) if m else ""


class RawProp(NamedTuple):
    """A frontmatter key as written, quotes kept and comments dropped: the
    text after its colon, the `- ` items below it, and whether a nested map
    is there instead."""
    value: str
    items: tuple[str, ...]
    nested: bool = False


def frontmatter(text: str) -> list[str]:
    """The lines between the `---` fences, one CR stripped from each; []
    without an opening fence on the first line or without a closing one."""
    lines = [ln.removesuffix("\r") for ln in text.removeprefix("\ufeff").split("\n")]
    if not _FENCE.fullmatch(lines[0]):
        return []
    end = next((i for i, ln in enumerate(lines[1:], 1) if _FENCE.fullmatch(ln)), 0)
    return lines[1:end] if end else []


class Item(NamedTuple):
    """Where an item of a list stands, its comment and CR outside."""
    line: int  # in text.split("\n")
    start: int
    end: int
    value: str  # as props gives it, "" for an empty item, which props leaves out


class _Key(NamedTuple):
    line: int
    name: str
    start: int
    end: int
    raw: RawProp
    below: tuple[Item, ...] = ()


def _keys(text: str) -> list[_Key]:
    """Each line of the frontmatter that holds a key, a repeated key's too."""
    found: list[_Key] = []
    is_open = False  # whether items may follow the last key
    indent = ""
    for number, ln in enumerate(frontmatter(text), 1):
        if prop := _PROP.fullmatch(ln):
            written = prop.group(2)
            value = _uncommented(written)
            start = len(ln) - len(written.lstrip(_SP))
            found.append(_Key(number, prop.group(1), start, start + len(value), RawProp(value, ())))
            is_open = not value
        elif not is_open:
            continue
        elif item := _ITEM.fullmatch(ln):
            raw = found[-1].raw
            indent = indent if raw.items else item.group(1)
            if item.group(1) == indent:
                written = item.group(2) or ""
                value = _uncommented(written)
                start = len(ln) - len(written.lstrip(_SP))
                found[-1] = found[-1]._replace(
                    raw=raw._replace(items=(*raw.items, value)),
                    below=(*found[-1].below, Item(number, start, start + len(value), unquoted(value))))
        elif not found[-1].raw.items and _NESTED.match(ln):
            found[-1] = found[-1]._replace(raw=found[-1].raw._replace(nested=True))
            is_open = False
        elif _KEY_LINE.match(ln):  # what follows is that key's
            is_open = False
    return found


def raw_props(text: str) -> dict[str, RawProp]:
    """The frontmatter's keys as written; of a repeated key, the last."""
    return {k.name: k.raw for k in _keys(text)}


def unread_keys(text: str) -> tuple[str, ...]:
    """The top-level frontmatter keys, as written, that hold characters a key
    may not, so `props` leaves them out; each once."""
    return tuple(dict.fromkeys(m.group(1).rstrip(_SP) for ln in frontmatter(text)
                               if not _PROP.fullmatch(ln) and (m := _KEY_LINE.match(ln))))


def unquoted(s: str) -> str:
    """s without its one pair of quotes, their escapes undone."""
    if len(s) < 2 or s[0] != s[-1] or s[0] not in "\"'":
        return s
    return _DQ_ESC.sub(r"\1", s[1:-1]) if s[0] == '"' else s[1:-1].replace("''", "'")


def _values(items: Iterable[str]) -> list[str]:
    return [v for v in map(unquoted, items) if v]


def _inline_spans(value: str) -> list[tuple[int, int]] | None:
    """Where the items of an inline list start and end, None for any other value."""
    if value.startswith("[") and value.endswith("]") and not _LINK.fullmatch(value):
        return [(m.start(1) + 1, m.end(1) + 1) for m in _INLINE_ITEM.finditer(value[1:-1])]
    return None


def _inline_items(value: str) -> list[str] | None:
    """The items of an inline list as written, None for any other value."""
    spans = _inline_spans(value)
    return None if spans is None else [value[start:end] for start, end in spans]


def _typed(raw: RawProp) -> list[str] | str:
    v = raw.value
    if raw.items:
        return _values(raw.items)
    if v.startswith("{") and v.endswith("}"):
        return ""
    items = _inline_items(v)
    return unquoted(v) if items is None else _values(items)


def props(text: str) -> dict[str, list[str] | str]:
    """The page's frontmatter values, a list for a list (its empty items
    left out)."""
    return {key: _typed(raw) for key, raw in raw_props(text).items()}


class KeyLine(NamedTuple):
    """Where a frontmatter key and its list's items stand, for an edit of their lines."""
    line: int  # in text.split("\n")
    key: str
    start: int  # of the value on that line, its comment and CR outside
    end: int
    value: list[str] | str  # as props gives it, items below the line too
    items: tuple[str, ...]  # the value on that line, or its inline list's items, quotes kept
    places: tuple[Item, ...] = ()  # a list's items, on that line or below it, empty ones too


def key_lines(text: str) -> tuple[KeyLine, ...]:
    """Every line that holds a key, a repeated key's too, in order."""
    def items(value: str) -> tuple[str, ...]:
        inline = _inline_items(value)
        return tuple(i for i in ([value] if inline is None else inline) if unquoted(i))

    def places(k: _Key) -> tuple[Item, ...]:
        written = k.raw.value
        return k.below or tuple(Item(k.line, k.start + start, k.start + end, unquoted(written[start:end]))
                                for start, end in _inline_spans(written) or ())

    return tuple(KeyLine(k.line, k.name, k.start, k.end, _typed(k.raw), items(k.raw.value), places(k))
                 for k in _keys(text))
