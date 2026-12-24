"""pagelib.py: reading a wiki's pages, shared by lint, ontology and query.

The page list, slugs and link targets are lint's identities of a page and a
link (lint.py's docstring has their rules). `props` reads a page's
frontmatter by the grammar the wikis use, which is less than YAML:
- `key: value`, one pair of quotes stripped (escapes undone as YAML does);
- `key: [a, "b, c"]`;
- `key:` with `- item` lines below it, all at the first item's indent.
A comment (`#` first or after a space, outside quotes) is dropped. A nested
map gives its key no value; any other line is ignored.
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

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable

_SP = " \t\n\v\f\r"  # [[:space:]] as awk and sed take it here
_LINK = re.compile(r"\[\[[^\]\n]+\]\]")
_LINK_CUT = re.compile(r"[|#].*", re.DOTALL)
_DIR_CUT = re.compile(r".*/", re.DOTALL)

# A run of + or # that doesn't end a word (fold): at its start, or inside it.
_NOT_AT_END = re.compile(r"(?<!\S)[+#]+|[+#]+(?=[^\s+#])")

_FENCE = re.compile(r"---[ \t\n\v\f\r]*")
_PROP = re.compile(r"([A-Za-z0-9_-]+):(.*)", re.ASCII | re.DOTALL)
_ITEM = re.compile(r"([ \t]*)-(?:[ \t]+(.*))?", re.DOTALL)
_NESTED = re.compile(r"[ \t]+[^\s-][^:]*:(?:\s|$)")
_DQ_ESC = re.compile(r'\\(["\\])')
# A value up to its comment; a quote opens only where an item can start.
_NO_COMMENT = re.compile(r"""(?:(?<![^ \t,\[])(?:"(?:\\.|[^"\\])*"|'(?:''|[^'])*')|(?<=[^ \t])\#|[^#])*""", re.DOTALL)
# An inline list's next item: quoted, or plain up to a comma outside a [[link]].
_INLINE_ITEM = re.compile(r"""\s*("(?:\\.|[^"\\])*"|'(?:''|[^'])*'|(?:\[\[[^\]]*\]\]|[^,])*?)\s*(?:,|\Z)""",
                          re.DOTALL)


def _key(s: str) -> bytes:
    return contract._bytes_key(s)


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
    b = p.rsplit("/", 1)[-1]
    if b.endswith(".md"):
        b = b[:-3]
    return lower(b)


def fold(name: str) -> str:
    """A name as two names are compared: NFKC, casefolded, every run of
    characters that are not letters, digits or marks one space. A run of `+`
    or `#` that ends a word stays, so C, C++ and C# are three names; in
    `Offer #2` and `a+b` it is a space."""
    kept = (c if unicodedata.category(c)[0] in "LMN" or c in "+#" else " "
            for c in unicodedata.normalize("NFKC", name).casefold())
    return " ".join(_NOT_AT_END.sub(" ", "".join(kept)).split())


def links_of(text: str) -> list[str]:
    """The link targets of a page, in order (duplicates kept)."""
    res: list[str] = []
    for ln in text.split("\n"):
        for m in _LINK.finditer(ln):
            t = _LINK_CUT.sub("", m.group(0)[2:-2], count=1)
            t = _DIR_CUT.sub("", t, count=1).strip(_SP)
            t = lower(t)
            if t:
                res.append(t)
    return res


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


def raw_props(text: str) -> dict[str, RawProp]:
    """The frontmatter's keys as written; of a repeated key, the last."""
    found: dict[str, RawProp] = {}
    key = ""  # the key whose items may follow ("": none)
    indent = ""
    for ln in frontmatter(text):
        if prop := _PROP.fullmatch(ln):
            name, value = prop.group(1), _uncommented(prop.group(2))
            found[name] = RawProp(value, ())
            key = "" if value else name
        elif not key:
            continue
        elif item := _ITEM.fullmatch(ln):
            raw = found[key]
            indent = indent if raw.items else item.group(1)
            if item.group(1) == indent:
                found[key] = raw._replace(items=(*raw.items, _uncommented(item.group(2) or "")))
        elif not found[key].items and _NESTED.match(ln):
            found[key] = found[key]._replace(nested=True)
            key = ""
    return found


def unquoted(s: str) -> str:
    """s without its one pair of quotes, their escapes undone."""
    if len(s) < 2 or s[0] != s[-1] or s[0] not in "\"'":
        return s
    return _DQ_ESC.sub(r"\1", s[1:-1]) if s[0] == '"' else s[1:-1].replace("''", "'")


def _values(items: Iterable[str]) -> list[str]:
    return [v for v in map(unquoted, items) if v]


def _typed(raw: RawProp) -> list[str] | str:
    v = raw.value
    if raw.items:
        return _values(raw.items)
    if v.startswith("{") and v.endswith("}"):
        return ""
    if v.startswith("[") and v.endswith("]") and not _LINK.fullmatch(v):
        return _values(m.group(1) for m in _INLINE_ITEM.finditer(v[1:-1]))
    return unquoted(v)


def props(text: str) -> dict[str, list[str] | str]:
    """The page's frontmatter values, a list for a list (its empty items
    left out)."""
    return {key: _typed(raw) for key, raw in raw_props(text).items()}
