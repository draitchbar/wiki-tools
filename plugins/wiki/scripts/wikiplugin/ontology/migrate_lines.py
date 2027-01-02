"""ontology/migrate_lines.py: how `ontology migrate` writes a value, a
relation's links and a list's items on a page's frontmatter lines, quotes,
comments and line endings kept. Pure functions of the lines and where
frontmatter.key_lines says the keys and items stand."""

from __future__ import annotations

import re
from typing import NamedTuple

from wikiplugin.shared.wikitext import _LINK, links_of

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from wikiplugin.ontology.ontology import Ontology
    from wikiplugin.shared.frontmatter import Item, KeyLine

# The value or item goes on below its key's line, which `props` doesn't read.
GOES_ON = re.compile(r"[ \t]|-[ \t]")
_NO_CONTENT = re.compile(r"\s*(?:#.*)?", re.DOTALL)
_NOT_PLAIN = re.compile(r"""[-?:,\[\]{}#&*!|>'"%@`=~]|.*(?::\s|\s\#|:$)|(?:true|false|yes|no|on|off|null)$""",
                        re.IGNORECASE)
_FLOW = re.compile(r"[,\[\]{}]")
# An unquoted item of an inline list that is part of a nested list or map, or of an unclosed quote.
_PART = re.compile(r"""["']|.*[\[\]{}]""")


class Edit(NamedTuple):
    what: str  # "type", "key", "value", "list" or "repeat"
    name: str  # the key, as it is afterwards
    old: str = ""
    new: str = ""


def _double_quoted(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _is_quoted(written: str, quote: str) -> bool:
    return len(written) > 1 and written[0] == written[-1] == quote


def written_like(old: str, value: str) -> str:
    """value in old's quotes, or in double ones where YAML would misread it."""
    if _is_quoted(old, "'"):
        return "'" + value.replace("'", "''") + "'"
    return _double_quoted(value) if _is_quoted(old, '"') or _NOT_PLAIN.match(value) else value


def _item_like(old: str, value: str, *, is_inline: bool) -> str:
    """value as an item of a list, written like old."""
    written = written_like(old, value)
    return _double_quoted(value) if is_inline and written == value and _FLOW.search(value) else written


def relation_links(key: KeyLine) -> list[str]:
    """The links on a relation's own line as quoted items, [] when it holds
    anything else."""
    values = [key.value] if isinstance(key.value, str) else key.value
    if key.start == key.end or not all(_LINK.fullmatch(v) and links_of(v) for v in values):
        return []
    return [written if _is_quoted(written, '"') else _double_quoted(value)
            for written, value in zip(key.items, values, strict=True)]


class Edited(NamedTuple):
    """A key after its edit."""
    name: str
    value: list[str] | str  # as the changed page must give it
    lines: Mapping[int, Sequence[str]]  # a line's number -> the lines that replace it
    edits: tuple[Edit, ...] = ()
    notes: tuple[str, ...] = ()  # what is left to do by hand


def next_content(lines: Sequence[str], number: int) -> int:
    """The next line that isn't blank or a comment; the closing fence is one."""
    return next(i for i, ln in enumerate(lines[number + 1:], number + 1) if not _NO_CONTENT.fullmatch(ln))


def _has_comment(lines: Sequence[str], item: Item) -> bool:
    """Whether a comment belongs to an item on a line of its own: behind it,
    above it, or below it and indented deeper, blank lines between or not."""
    def indent(line: str) -> int:
        return len(line) - len(line.lstrip())

    line = lines[item.line]
    above = next(ln for ln in reversed(lines[:item.line]) if ln.strip())
    below = next(ln for ln in lines[item.line + 1:] if ln.strip())
    return bool(line[item.end:].strip() or above.lstrip().startswith("#")
                or (below.lstrip().startswith("#") and indent(below) > indent(line)))


def _stuck(key: KeyLine, lines: Sequence[str], value: str, same: Sequence[Item]) -> str:
    """Why the items that end as value can't be made one, "" if they can."""
    own = {i.line for i in key.places}
    after = {i.line: next_content(lines, i.line) for i in same}
    if any(n not in own and GOES_ON.match(lines[n]) for n in after.values()):
        return "an item goes on below its line"
    if own == {key.line}:
        written = (lines[i.line][i.start:i.end] for i in key.places)
        is_nested = any(_PART.match(w) and not (_is_quoted(w, '"') or _is_quoted(w, "'") or _LINK.fullmatch(w)) for w in written if w)
        return "the list isn't a plain one" if is_nested else ""
    return f"removing a second `{value}` would take a comment with it" if any(_has_comment(lines, i) for i in same[1:]) else ""


def edited_items(model: Ontology, name: str, key: KeyLine, lines: Sequence[str]) -> Edited:
    """A list with its replaced items rewritten, each value once, at its
    first place; the items of a value that is stuck stay as they are."""
    field = model.fields.get(name)
    replaced = field.replaced_values if field and field.kind == "list" else {}
    if not any(i.value in replaced for i in key.places):
        return Edited(name, key.value, {})
    ends = [(i, replaced.get(i.value, i.value)) for i in key.places]
    same = {new: [i for i, end in ends if end == new] for _, new in ends if new}
    stuck = {new: why for new, items in same.items() if (why := _stuck(key, lines, new, items))}
    notes = tuple(dict.fromkeys(f"holds `{i.value}` in `{name}`, now `{new}`: change it by hand, since {stuck[new]}"
                                for i, new in ends if new in stuck and i.value in replaced))
    if all(new in stuck for i, new in ends if i.value in replaced):
        return Edited(name, key.value, {}, notes=notes)
    repeated = tuple(f"holds `{new}` more than once in `{name}`: settle it by hand, since {why}" for new, why in stuck.items()
                     if len(same[new]) > 1 and not any(i.value in replaced for i in same[new]))
    changed: dict[int, list[str]] = {}
    edits: list[Edit] = []
    value: list[str] = []
    # From the end, so that the places before an item still hold.
    for at, (item, new) in reversed([*enumerate(ends)]):
        if not new or new in stuck:
            value += [item.value] if item.value else []
            continue
        (line,) = changed.get(item.line, [lines[item.line]])
        is_inline = item.line == key.line
        if item != same[new][0]:
            edits.append(Edit("repeat", name, new))
            changed[item.line] = [line[:key.places[at - 1].end] + line[item.end:]] if is_inline else []
        else:
            value.append(new)
            if new != item.value:
                written = _item_like(line[item.start:item.end], new, is_inline=is_inline)
                changed[item.line] = [line[:item.start] + written + line[item.end:]]
        if new != item.value:
            edits.append(Edit("value", name, item.value, new))
    return Edited(name, value[::-1], changed, tuple(edits[::-1]), (*notes, *repeated))
