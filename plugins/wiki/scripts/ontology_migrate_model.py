"""ontology_migrate_model.py: what `ontology migrate` would change, as pure
functions of the data model, the pages' texts and git's state.

`plan` rewrites, on the frontmatter lines concerned and nowhere else:
- a deprecated type, field or relation to the live one that replaces it;
- an enum's replaced value;
- a relation written on its key's line to a block list of quoted links.
It moves a page to its type's folder when the page is retyped here, when that
folder differs from the committed model's, or when `--moves` asks for it.

A page is changed whole or refused whole: one retyped but not moved would
not be planned again. What takes a decision is listed to do by hand. Paths
are relative to the wiki's root (`wiki/people/x.md`).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from typing import NamedTuple

from hookjson import lower
from wikitext import _DIR_CUT, _LINK, _LINK_CUT, _SP, links_of

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from ontology import Ontology
    from pagelib import KeyLine

WIKI = "wiki/"
TEMPLATES = "templates/"
INDEX = "wiki/index.md"
MOVES, APPLY = "--moves", "--apply"

# The value or item goes on below its key's line, which `props` doesn't read.
_GOES_ON = re.compile(r"[ \t]|-[ \t]")
_NO_CONTENT = re.compile(r"\s*(?:#.*)?", re.DOTALL)
_NOT_PLAIN = re.compile(r"""[-?:,\[\]{}#&*!|>'"%@`=~]|.*(?::\s|\s\#|:$)|(?:true|false|yes|no|on|off|null)$""",
                        re.IGNORECASE)
_HEADING = re.compile(r"##[ \t]+(.*?)[ \t#]*")
_MD_LINK = re.compile(r"\]\([ \t]*(<[^>\n]*>|(?:[^()\s]|\([^()\s]*\))+)")
_NOT_RELATIVE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|[/\\#]")
_PERCENT = re.compile(r"(?:%[0-9A-Fa-f]{2})+")


# --- the arguments -------------------------------------------------------------

class Options(NamedTuple):
    apply: bool
    moves: tuple[str, ...] | None  # the pages --moves names, () for all, None without it


def arguments(args: Iterable[str]) -> Options | None:
    """The command's arguments, None for bad usage."""
    options: list[str] = []
    pages: list[str] = []
    for arg in args:
        if arg.startswith("-"):
            options.append(arg)
        elif options[-1:] == [MOVES]:
            pages.append(arg)
        else:
            return None
    if len(set(options)) < len(options) or not {MOVES, APPLY}.issuperset(options):
        return None
    return Options(APPLY in options, tuple(pages) if MOVES in options else None)


# --- git's state -----------------------------------------------------------------

@dataclass(frozen=True)
class Git:
    tracked: frozenset[str]  # in the index
    changed: frozenset[str]  # not as committed; an exact staged rename is
    gone: frozenset[str]  # tracked, no longer on disk


def git_state(ls_files: str, status: str) -> Git:
    """From `ls-files -z` and `status --porcelain=v2 -z`."""
    changed: list[str] = []
    gone: list[str] = []
    entries = iter(status.split("\0"))
    for entry in entries:
        kind = entry[:2]
        if kind == "2 ":
            _, xy, *_, head, index, _, path = entry.split(" ", 9)
            next(entries, "")  # the old path, a field of its own
            if xy != "R." or head != index:
                changed.append(path)
        elif kind in ("1 ", "u "):
            fields = entry.split(" ", 8 if kind == "1 " else 10)
            xy, path = fields[1], fields[-1]
            changed.append(path)
        else:
            continue
        if xy[1] == "D":
            gone.append(path)
    return Git(frozenset(filter(None, ls_files.split("\0"))), frozenset(changed), frozenset(gone))


def _name(path: str) -> str:
    return path.rpartition("/")[2]


def _parent(path: str) -> str:
    return path.rpartition("/")[0]


def _cut_off(git: Git, path: str) -> str:
    """Where a page moved without git's index knowing it came from, "" if it wasn't."""
    if path in git.tracked or not path.startswith(WIKI):
        return ""
    return min((p for p in git.gone if p.startswith(WIKI) and _name(p) == _name(path)), default="")


def _put_back(old: str) -> str:
    return (f"not in git, and `{old}` is gone, as after a move that was cut off: "
            f"move the file back there (without git), then run this again")


def _blocked(git: Git, path: str) -> str:
    """Why git couldn't give the page back as it is now, "" when it could."""
    if old := _cut_off(git, path):
        return _put_back(old)
    if path not in git.tracked:
        return "not in git (new, or ignored): commit it first"
    if path in git.changed:
        return "has uncommitted changes: commit them first, or change it by hand"
    return ""


# --- what goes in and comes out ----------------------------------------------------

@dataclass(frozen=True)
class Page:
    path: str
    text: str
    keys: tuple[KeyLine, ...]

    @property
    def type_name(self) -> str:
        value = next((k.value for k in reversed(self.keys) if k.key == "type"), "")
        return value if isinstance(value, str) else ""


@dataclass(frozen=True)
class Facts:
    model: Ontology
    committed: Ontology | None  # HEAD's model
    pages: tuple[Page, ...]
    templates: tuple[str, ...]  # the file names in templates/
    links: Mapping[str, str]  # the other files whose links are read: path -> text
    git: Git
    moves: frozenset[str] | None = frozenset()  # the pages --moves asks for, None for all


class Edit(NamedTuple):
    what: str  # "type", "key", "value" or "list"
    name: str  # the key, as it is afterwards
    old: str = ""
    new: str = ""


class Change(NamedTuple):
    path: str
    target: str  # path itself when the page stays
    edits: tuple[Edit, ...]
    before: str
    after: str


class Rename(NamedTuple):
    path: str
    target: str


class Refusal(NamedTuple):
    path: str
    reason: str


class Outside(NamedTuple):
    path: str
    page_type: str
    folder: str


@dataclass(frozen=True)
class Plan:
    version: int
    pages: tuple[Change, ...] = ()
    templates: tuple[Rename, ...] = ()
    refused: tuple[Refusal, ...] = ()
    by_hand: tuple[str, ...] = ()  # a page under its path after the move
    outside: tuple[Outside, ...] = ()


# --- terms -------------------------------------------------------------------------

def _live_key(model: Ontology, key: str) -> str | None:
    """The key that replaces a deprecated one, None when it was dropped; any
    other key is its own."""
    old = model.deprecated.get(key)
    return model.replacement(key) if old and old.kind != "type" else key


def _live_type(model: Ontology, name: str) -> str | None:
    """The live type that name is or was replaced by."""
    old = model.deprecated.get(name)
    live = model.replacement(name) if old and old.kind == "type" else name
    return live if live in model.types else None


def _folder(model: Ontology, page_type: str) -> str:
    return WIKI + model.types[page_type].folder


def _is_inside(path: str, folder: str) -> bool:
    return path.startswith(folder + "/")


def is_settled(model: Ontology, page: Page) -> bool:
    """Whether the page lies in its type's folder."""
    live = _live_type(model, page.type_name)
    return live is not None and _is_inside(page.path, _folder(model, live))


# --- one page's lines ----------------------------------------------------------------

def _double_quoted(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _is_quoted(written: str, quote: str) -> bool:
    return len(written) > 1 and written[0] == written[-1] == quote


def _written_like(old: str, value: str) -> str:
    """value in old's quotes, or in double ones where YAML would misread it."""
    if _is_quoted(old, "'"):
        return "'" + value.replace("'", "''") + "'"
    return _double_quoted(value) if _is_quoted(old, '"') or _NOT_PLAIN.match(value) else value


def _new_value(model: Ontology, name: str, key: KeyLine) -> str | None:
    """The live value of a type or enum key that holds a replaced one."""
    if not isinstance(key.value, str) or key.start == key.end:
        return None
    if name == "type":
        live = _live_type(model, key.value)
        return live if live != key.value else None
    return model.fields[name].replaced_values.get(key.value) if name in model.fields else None


def _links(key: KeyLine) -> list[str]:
    """The links on a relation's own line as quoted items, [] when it holds
    anything else."""
    values = [key.value] if isinstance(key.value, str) else key.value
    if key.start == key.end or not all(_LINK.fullmatch(v) and links_of(v) for v in values):
        return []
    return [written if _is_quoted(written, '"') else _double_quoted(value)
            for written, value in zip(key.items, values, strict=True)]


def _edited_line(model: Ontology, key: KeyLine, line: str, below: str) -> tuple[list[str], list[Edit]]:
    """The lines that replace a key's line, and what changed in it; below:
    the next line with content."""
    name = _live_key(model, key.key) or key.key
    edits = [Edit("key", name, key.key, name)] if name != key.key else []
    head, written, tail = name + line[len(key.key):key.start], line[key.start:key.end], line[key.end:]
    if name in model.relations and not _GOES_ON.match(below) and (links := _links(key)):
        cr = "\r" if line.endswith("\r") else ""
        return [head.rstrip(_SP) + tail, *(f"  - {link}{cr}" for link in links)], [*edits, Edit("list", name)]
    if (new := _new_value(model, name, key)) is not None:
        edits.append(Edit("type" if name == "type" else "value", name, str(key.value), new))
        written = _written_like(written, new)
    return [head + written + tail], edits


def _twice(model: Ontology, page: Page, edited: Iterable[str]) -> str:
    """The reason a page is refused whose keys would end as one, "" if none do."""
    keys = [(k.key, _live_key(model, k.key) or k.key) for k in page.keys]
    count = Counter(live for _, live in keys)
    name = next((n for n in edited if count[n] > 1), "")
    if not name:
        return ""
    written = dict.fromkeys(key for key, live in keys if live == name)
    return (f"holds {' and '.join(f'`{k}`' for k in written)}, which both end as `{name}`: keep one, by hand" if len(written) > 1
            else f"holds `{name if name in written else next(iter(written))}` twice: keep one, by hand")


@dataclass(frozen=True)
class _Draft:
    """One page's change before the pages are seen together."""
    page: Page
    live: str | None  # its type afterwards
    edits: tuple[Edit, ...]
    after: str
    is_due: bool  # to be in its type's folder after this run
    target: str
    refusal: str = ""

    @property
    def is_moved(self) -> bool:
        return self.target != self.page.path

    @property
    def is_change(self) -> bool:
        return bool(self.edits) or self.is_moved


def _target(facts: Facts, page: Page, live: str) -> str:
    """The page's path in its live type's folder, the path below its old
    type's committed folder kept."""
    folder = _folder(facts.model, live)
    if _is_inside(page.path, folder):
        return page.path
    committed = facts.committed
    old = _folder(committed, page.type_name) if committed and page.type_name in committed.types else ""
    return f"{folder}/{page.path[len(old) + 1:] if old and _is_inside(page.path, old) else _name(page.path)}"


def _is_new_folder(facts: Facts, live: str) -> bool:
    committed = facts.committed
    return bool(committed and live in committed.types and _folder(committed, live) != _folder(facts.model, live))


def _draft(facts: Facts, page: Page) -> _Draft:
    model = facts.model
    lines = page.text.split("\n")
    below = {k.line: next(ln for ln in lines[k.line + 1:] if not _NO_CONTENT.fullmatch(ln)) for k in page.keys}
    changed = {k.line: _edited_line(model, k, lines[k.line], below[k.line]) for k in page.keys}
    edits = tuple(e for _, found in changed.values() for e in found)
    live = _live_type(model, page.type_name)
    asked = facts.moves is None or page.path in facts.moves
    is_due = live is not None and (asked or live != page.type_name or _is_new_folder(facts, live))
    draft = _Draft(page, live, edits, "\n".join(ln for i, line in enumerate(lines) for ln in changed.get(i, ([line],))[0]),
                   is_due, _target(facts, page, live) if live and is_due else page.path)
    return replace(draft, refusal=_twice(model, page, (e.name for e in edits)) or _refusal(facts, draft))


# --- refusals --------------------------------------------------------------------------

def _folded(path: str) -> str:
    """As Windows and macOS compare paths."""
    return unicodedata.normalize("NFC", path).casefold()


def _refusal(facts: Facts, draft: _Draft) -> str:
    """Why the page can't be changed, whatever the others do, "" if it can."""
    path = draft.page.path
    if draft.live is None and facts.moves and path in facts.moves:
        return "it has no type of the data model, so no folder to move to: settle its `type` first"
    if not draft.is_change:
        return _put_back(old) if draft.is_due and (old := _cut_off(facts.git, path)) else ""
    if blocked := _blocked(facts.git, path):
        return blocked
    if draft.is_moved and draft.live and _is_inside(_folded(path), _folded(_folder(facts.model, draft.live))):
        return (f"its folder differs from `{_parent(draft.target)}/` only in upper and lower case: rename the folder by "
                "hand, through another name")
    return ""


def _together(facts: Facts, drafts: Iterable[_Draft]) -> tuple[_Draft, ...]:
    """The drafts, those refused whose target isn't free."""
    drafts = tuple(drafts)
    taken = {_folded(p) for p in (*(d.page.path for d in drafts), *facts.links, *facts.git.tracked)}
    wanted = Counter(_folded(d.target) for d in drafts if d.is_moved and not d.refusal)

    def refusal(d: _Draft) -> str:
        if d.refusal or not d.is_moved:
            return d.refusal
        if d.target in facts.git.gone:
            return f"`{d.target}` is deleted but not committed: commit that, or restore it, first"
        if _folded(d.target) in taken:
            return f"`{d.target}` exists already: merge the two pages, or rename one, by hand"
        if wanted[_folded(d.target)] > 1:
            return f"another page would move to `{d.target}` too: merge the two, or rename one, by hand"
        return ""

    return tuple(replace(d, refusal=refusal(d)) for d in drafts)


# --- templates -----------------------------------------------------------------------------

def _template_names(model: Ontology) -> Iterator[tuple[str, str]]:
    """A deprecated type's template file -> its live type's."""
    for name in model.deprecated:
        if (live := _live_type(model, name)) and live != name:
            yield f"{name}.md", f"{live}.md"


@dataclass(frozen=True)
class _Templates:
    renames: tuple[Rename, ...]
    refused: tuple[Refusal, ...]
    by_hand: tuple[str, ...]


def _templates(facts: Facts) -> _Templates:
    renames: list[Rename] = []
    refused: list[Refusal] = []
    by_hand: list[str] = []
    pairs = list(_template_names(facts.model))
    sources = Counter(new for old, new in pairs if old in facts.templates)
    for old, new in pairs:
        path, target = TEMPLATES + old, TEMPLATES + new
        others = {_folded(t) for t in facts.templates if t != old}
        if old not in facts.templates:
            if path in facts.git.gone and new in facts.templates and target not in facts.git.tracked:
                refused.append(Refusal(target, _put_back(path)))
        elif _folded(new) in others:
            by_hand.append(f"`{path}`: merge its body into `{target}`, then `git rm` it")
        elif path not in facts.git.tracked:
            refused.append(Refusal(path, _blocked(facts.git, path)))
        elif target in facts.git.gone:
            refused.append(Refusal(path, f"`{target}` is deleted but not committed: commit that, or restore it, first"))
        elif sources[new] > 1:
            refused.append(Refusal(path, f"another template would become `{target}` too: merge them by hand"))
        else:
            renames.append(Rename(path, target))
    return _Templates(tuple(renames), tuple(refused), tuple(by_hand))


# --- by hand ---------------------------------------------------------------------------------

def _code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


def _dropped(model: Ontology, page: Page) -> list[str]:
    """The page's terms that were dropped without a replacement."""
    old = model.deprecated.get(page.type_name)
    types = [page.type_name] if old and old.kind == "type" and model.replacement(page.type_name) is None else []
    return [*types, *dict.fromkeys(k.key for k in page.keys if _live_key(model, k.key) is None)]


def _unfit(model: Ontology, page: Page, live: str) -> Iterator[str]:
    """How a retyped page doesn't fit its new type."""
    keys = [(name, k) for k in page.keys if (name := _live_key(model, k.key))]
    undeclared = dict.fromkeys(name for name, _ in keys if name not in model.allowed(live))
    held = {name for name, k in keys if (k.value.strip() if isinstance(k.value, str) else k.value)}
    lacks = [n for n in model.types[live].required if n not in held]
    if lacks:
        yield f"lacks {_code(lacks)}, required for type `{live}`"
    if undeclared:
        yield f"holds {_code(undeclared)}, not declared for type `{live}`"


def _page_notes(facts: Facts, draft: _Draft) -> Iterator[str]:
    where = draft.page.path if draft.refusal else draft.target
    if dropped := _dropped(facts.model, draft.page):
        yield f"`{where}`: holds {_code(dropped)}, dropped without a replacement: choose another type, or move or remove the value"
    if draft.live and draft.live != draft.page.type_name and not draft.refusal:
        yield from (f"`{where}`: {unfit}" for unfit in _unfit(facts.model, draft.page, draft.live))


def _index_rows(index: str, slugs: Iterable[str]) -> Iterator[str]:
    """The moved pages' rows of index.md, a line per section."""
    rows: dict[str, list[str]] = {}
    section = ""
    for line in index.replace("\r", "").split("\n"):
        if m := _HEADING.fullmatch(line):
            section = m.group(1)
        rows.setdefault(section, []).extend(slug for slug in links_of(line.replace("\\|", "|")) if slug in slugs)
    for heading, found in rows.items():
        if found:
            links = ", ".join(f"`[[{slug}]]`" for slug in dict.fromkeys(found))
            under = f"under `## {heading}`" if heading else "above its sections"
            yield f"`{INDEX}`: {links}, {under}, moved: check that each row's section still fits"


def _unescaped(link: str) -> str:
    """A Markdown link's path: no angle brackets, heading, query or %20."""
    path = re.split(r"[#?]", link.removeprefix("<").removesuffix(">"), maxsplit=1)[0]
    return _PERCENT.sub(lambda m: bytes.fromhex(m.group().replace("%", "")).decode("utf-8", "replace"), path)


def _path_links(text: str, slugs: Iterable[str]) -> list[str]:
    """The links to the moved pages that name a folder or a file."""
    wiki = [m.group() for m in _LINK.finditer(text)
            if "/" in (target := _LINK_CUT.sub("", m.group()[2:-2], count=1).rstrip("\\"))
            and lower(_DIR_CUT.sub("", target, count=1).strip(_SP).removesuffix(".md")) in slugs]
    markdown = [f"]({m.group(1)})" for m in _MD_LINK.finditer(text)
                if "://" not in m.group(1) and (path := _unescaped(m.group(1))).endswith(".md")
                and lower(_name(path).removesuffix(".md")) in slugs]
    return list(dict.fromkeys(wiki + markdown))


def _resolved(folder: str, link: str) -> tuple[str, ...]:
    """The path a relative link means in a page of the folder."""
    parts: list[str] = []
    for part in f"{folder}/{link}".split("/"):
        if part == ".." and parts and parts[-1] != "..":
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return tuple(parts)


def _broken_by_move(change: Change) -> list[str]:
    """The moved page's relative links that mean another path in its new folder."""
    links = dict.fromkeys(m.group(1) for m in _MD_LINK.finditer(change.after))
    return [f"]({link})" for link in links
            if (path := _unescaped(link)) and not _NOT_RELATIVE.match(path)
            and _resolved(_parent(change.path), path) != _resolved(_parent(change.target), path)]


def _link_notes(facts: Facts, moved: Iterable[Change]) -> Iterator[str]:
    """What links to the moved pages by path, and from them."""
    changes = {c.path: c for c in moved}
    slugs = {lower(_name(p).removesuffix(".md")) for p in changes}
    if not slugs:
        return
    yield from _index_rows(facts.links.get(INDEX, ""), slugs)
    for path, text in (*facts.links.items(), *((p.path, p.text) for p in facts.pages)):
        if links := _path_links(text, slugs):
            where = changes[path].target if path in changes else path
            yield f"`{where}`: links by path to a moved page: {_code(links)}"
    for change in changes.values():
        if links := _broken_by_move(change):
            yield f"`{change.target}`: relative links written for `{_parent(change.path)}/`: {_code(links)}"


# --- the plan -----------------------------------------------------------------------------------

def _outside(facts: Facts, drafts: Iterable[_Draft]) -> Iterator[Outside]:
    for d in drafts:
        if d.live and not d.is_moved and not d.refusal and not _is_inside(d.page.path, _folder(facts.model, d.live)):
            yield Outside(d.page.path, d.live, _folder(facts.model, d.live) + "/")


def plan(facts: Facts) -> Plan:
    drafts = _together(facts, (_draft(facts, p) for p in facts.pages))
    changes = tuple(Change(d.page.path, d.target, d.edits, d.page.text, d.after)
                    for d in drafts if d.is_change and not d.refusal)
    templates = _templates(facts)
    return Plan(facts.model.version, changes, templates.renames,
                (*(Refusal(d.page.path, d.refusal) for d in drafts if d.refusal), *templates.refused),
                (*(note for d in drafts for note in _page_notes(facts, d)),
                 *_link_notes(facts, (c for c in changes if c.target != c.path)), *templates.by_hand),
                tuple(_outside(facts, drafts)))
