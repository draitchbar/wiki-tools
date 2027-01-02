"""ontology/migrate_model.py: what `ontology migrate` would change, as pure
functions of the data model, the pages' texts and git's state.

`plan` rewrites, on the frontmatter lines concerned and nowhere else:
- a deprecated type, field or relation to the live one that replaces it on
  a page of its type, the type itself replaced first;
- an enum's replaced value;
- the replaced items of a list, of which each value then stands once;
- a relation written on its key's line to a block list of quoted links.
It moves a page to its type's folder when the page is retyped here, when that
folder differs from the committed model's, or when `--moves` asks for it.

A page is changed whole or refused whole: one retyped but not moved would
not be planned again. What takes a decision is listed to do by hand. Paths
are relative to the wiki's root (`wiki/people/x.md`).
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, replace
from typing import NamedTuple

from wikiplugin.ontology.migrate_lines import (
    GOES_ON,
    Edit,
    Edited,
    edited_items,
    next_content,
    relation_links,
    written_like,
)
from wikiplugin.ontology.migrate_links import code, file_name, folder_of, link_notes
from wikiplugin.shared.wikitext import _SP

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence

    from wikiplugin.ontology.ontology import Ontology
    from wikiplugin.shared.frontmatter import KeyLine

WIKI = "wiki/"
TEMPLATES = "templates/"
MOVES, APPLY = "--moves", "--apply"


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
    unwatched: frozenset[str] = frozenset()  # git is told not to look for changes


def git_state(ls_files: str, status: str) -> Git:
    """From `ls-files -v -z` and `status --porcelain=v2 -z`."""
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
    files = [(entry[0], entry[2:]) for entry in ls_files.split("\0") if entry]
    # A lower-case tag is assume-unchanged, S skip-worktree.
    return Git(frozenset(path for _, path in files), frozenset(changed), frozenset(gone),
               frozenset(path for tag, path in files if tag.islower() or tag == "S"))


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
    read: Callable[[str], tuple[KeyLine, ...]]  # a page's text -> its keys
    moves: frozenset[str] | None = frozenset()  # the pages --moves asks for, None for all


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

def _is_old_key(model: Ontology, key: str) -> bool:
    return key in model.deprecated and model.deprecated[key].kind != "type"


def _live_key(model: Ontology, key: str, page_type: str) -> str | None:
    """The key that replaces a deprecated one on a page of the type, None
    when none does or it doesn't fit the type; any other key is its own."""
    if not _is_old_key(model, key):
        return key
    return None if model.misfit(key, page_type) else model.replacement(key, page_type)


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

def _new_value(model: Ontology, name: str, key: KeyLine) -> str | None:
    """The live value of a type or enum key that holds a replaced one."""
    if not isinstance(key.value, str) or key.start == key.end:
        return None
    if name == "type":
        live = _live_type(model, key.value)
        return live if live != key.value else None
    field = model.fields.get(name)
    return field.replaced_values.get(key.value) if field and field.kind == "enum" else None


def _edited(model: Ontology, page_type: str, key: KeyLine, lines: Sequence[str]) -> Edited:
    name = _live_key(model, key.key, page_type) or key.key
    items = edited_items(model, name, key, lines)
    edits = [Edit("key", name, key.key, name)] if name != key.key else []
    (line,) = items.lines.get(key.line, [lines[key.line]])
    head, written, tail = name + line[len(key.key):key.start], line[key.start:key.end], line[key.end:]
    below = lines[next_content(lines, key.line)]
    if name in model.relations and not GOES_ON.match(below) and (links := relation_links(key)):
        cr = "\r" if line.endswith("\r") else ""
        return Edited(name, [key.value] if isinstance(key.value, str) else key.value,
                       {key.line: [head.rstrip(_SP) + tail, *(f"  - {link}{cr}" for link in links)]},
                       (*edits, Edit("list", name)))
    value = items.value
    if (new := _new_value(model, name, key)) is not None:
        edits.append(Edit("type" if name == "type" else "value", name, str(key.value), new))
        value, written = new, written_like(written, new)
    return Edited(name, value, {**items.lines, key.line: [head + written + tail]}, (*edits, *items.edits), items.notes)


def _misread(facts: Facts, page: Page, edited: Sequence[Edited], after: str) -> str:
    """The reason a page is refused whose rewritten list wouldn't be read as
    it was meant, naming the keys that are read differently; "" for any
    other page."""
    lists = [e.name for k, e in zip(page.keys, edited, strict=True) if isinstance(k.value, list) and e.value != k.value]
    meant = [(e.name, e.value) for e in edited]
    if not lists or (found := [(k.key, k.value) for k in facts.read(after)]) == meant:
        return ""
    differ = [name for name, value in meant if (name, value) not in found]
    differ += [name for name, value in found if (name, value) not in meant]
    return f"{code(dict.fromkeys(differ or lists))} would not be read back as meant: change this by hand"


def _twice(model: Ontology, page: Page, edited: Iterable[str]) -> str:
    """The reason a page is refused whose keys would end as one, "" if none do."""
    keys = [(k.key, _live_key(model, k.key, page.type_name) or k.key) for k in page.keys]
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
    notes: tuple[str, ...] = ()  # the list items to do by hand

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
    old_type = _live_type(committed, page.type_name) if committed else None
    old = _folder(committed, old_type) if committed and old_type else ""
    return f"{folder}/{page.path[len(old) + 1:] if old and _is_inside(page.path, old) else file_name(page.path)}"


def _is_new_folder(facts: Facts, live: str) -> bool:
    committed = facts.committed
    return bool(committed and live in committed.types and _folder(committed, live) != _folder(facts.model, live))


def _draft(facts: Facts, page: Page) -> _Draft:
    model = facts.model
    lines = page.text.split("\n")
    edited = [_edited(model, page.type_name, k, lines) for k in page.keys]
    changed = {number: new for e in edited for number, new in e.lines.items()}
    edits = tuple(edit for e in edited for edit in e.edits)
    after = "\n".join(ln for i, line in enumerate(lines) for ln in changed.get(i, [line]))
    live = _live_type(model, page.type_name)
    asked = facts.moves is None or page.path in facts.moves
    is_due = live is not None and (asked or live != page.type_name or _is_new_folder(facts, live))
    draft = _Draft(page, live, edits, after, is_due, _target(facts, page, live) if live and is_due else page.path,
                   notes=tuple(note for e in edited for note in e.notes))
    # Which of two types a key is replaced for is a person's to say.
    by_type = ["type"] if any(e.what == "key" and model.replacements(e.old) for e in edits) else []
    return replace(draft, refusal=_twice(model, page, [*(e.name for e in edits), *by_type])
                   or _misread(facts, page, edited, after) or _refusal(facts, draft))


# --- refusals --------------------------------------------------------------------------

def _folded(path: str) -> str:
    """As Windows and macOS compare paths."""
    return unicodedata.normalize("NFC", path).casefold()


def _put_back(old: str) -> str:
    return (f"not in git, while `{old}` is gone: if a move from there was cut off, move the file back (without git) "
            "and run this again; otherwise commit it first")


def _cut_off(facts: Facts, page: Page, live: str | None) -> str:
    """The path from which a move of the page may have been cut off before
    git's index had it, "" if there is none."""
    if live is None or page.path in facts.git.tracked:
        return ""
    return min((p for p in facts.git.gone if p.startswith(WIKI) and file_name(p) == file_name(page.path)
                and _target(facts, replace(page, path=p), live) == page.path), default="")


def _untracked(git: Git, path: str, on_disk: Iterable[str]) -> str:
    """The reason for a path git's index doesn't have. Windows and macOS
    find a file under its index name also when the disk has another case."""
    twin = next((p for p in git.tracked.difference(on_disk) if p.casefold() == path.casefold()), "")
    if twin:
        return (f"git has it as `{twin}`, which differs only in upper and lower case: rename the file or folder on disk "
                "to that, through another name, then run this again")
    return "not in git (new, or ignored): commit it first, or change it by hand"


def _blocked(facts: Facts, page: Page, live: str | None) -> str:
    """Why git couldn't give the page back as it is now, "" when it could."""
    if page.path not in facts.git.tracked:
        old = _cut_off(facts, page, live)
        return _put_back(old) if old else _untracked(facts.git, page.path, (p.path for p in facts.pages))
    if page.path in facts.git.changed:
        return "has uncommitted changes: commit them first, or change it by hand"
    if page.path in facts.git.unwatched:
        return ("may have uncommitted changes, which git is told not to look for: clear that with `git update-index "
                "--no-assume-unchanged` or `--no-skip-worktree`, then see `git status`")
    return ""


def _refusal(facts: Facts, draft: _Draft) -> str:
    """Why the page can't be changed, whatever the others do, "" if it can."""
    path = draft.page.path
    if draft.live is None and facts.moves and path in facts.moves:
        return "it has no type of the data model, so no folder to move to: settle its `type` first"
    if not draft.is_change:
        return _put_back(old) if draft.is_due and (old := _cut_off(facts, draft.page, draft.live)) else ""
    if blocked := _blocked(facts, draft.page, draft.live):
        return blocked
    if draft.is_moved and draft.live and _is_inside(_folded(path), _folded(_folder(facts.model, draft.live))):
        return (f"its folder differs from `{folder_of(draft.target)}/` only in upper and lower case: rename the folder by "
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
            refused.append(Refusal(path, _untracked(facts.git, path, (TEMPLATES + t for t in facts.templates))))
        elif target in facts.git.gone:
            refused.append(Refusal(path, f"`{target}` is deleted but not committed: commit that, or restore it, first"))
        elif sources[new] > 1:
            refused.append(Refusal(path, f"another template would become `{target}` too: merge them by hand"))
        else:
            renames.append(Rename(path, target))
    return _Templates(tuple(renames), tuple(refused), tuple(by_hand))


# --- by hand ---------------------------------------------------------------------------------

def _dropped(model: Ontology, page: Page) -> list[str]:
    """The page's terms that were dropped without a replacement on any page."""
    old = model.deprecated.get(page.type_name)
    types = [page.type_name] if old and old.kind == "type" and model.replacement(page.type_name) is None else []
    return [*types, *dict.fromkeys(k.key for k in page.keys if _is_old_key(model, k.key)
                                   and model.replacement(k.key) is None and not model.replacements(k.key))]


def _kept_by_type(model: Ontology, page: Page) -> Iterator[str]:
    """Why a key replaced per type stays on this page, for each that does."""
    of_type = f"type `{_live_type(model, page.type_name) or page.type_name}`" if page.type_name else "a page without a type"
    for key in dict.fromkeys(k.key for k in page.keys if _is_old_key(model, k.key)):
        if misfit := model.misfit(key, page.type_name):
            yield (f"holds `{key}`, whose replacement for type `{misfit.page_type}`, `{misfit.term}`, the type doesn't "
                   f"list: correct `deprecated.{misfit.entry}.replaced_by`")
        elif model.replacements(key) and model.replacement(key, page.type_name) is None:
            yield f"holds `{key}`, which has no replacement for {of_type}"


def _unfit(model: Ontology, page: Page, live: str) -> Iterator[str]:
    """How a retyped page doesn't fit its new type."""
    keys = [(name, k) for k in page.keys if (name := _live_key(model, k.key, page.type_name))]
    undeclared = dict.fromkeys(name for name, _ in keys if name not in model.allowed(live))
    held = {name for name, k in keys if (k.value.strip() if isinstance(k.value, str) else k.value)}
    lacks = [n for n in model.types[live].required if n not in held]
    if lacks:
        yield f"lacks {code(lacks)}, required for type `{live}`"
    if undeclared:
        yield f"holds {code(undeclared)}, not declared for type `{live}`"


def _page_notes(facts: Facts, draft: _Draft) -> Iterator[str]:
    where = draft.page.path if draft.refusal else draft.target
    if dropped := _dropped(facts.model, draft.page):
        yield f"`{where}`: holds {code(dropped)}, dropped without a replacement: choose another type, or move or remove the value"
    yield from (f"`{where}`: {kept}" for kept in _kept_by_type(facts.model, draft.page))
    if not draft.refusal:
        yield from (f"`{where}`: {note}" for note in draft.notes)
    if draft.live and draft.live != draft.page.type_name and not draft.refusal:
        yield from (f"`{where}`: {unfit}" for unfit in _unfit(facts.model, draft.page, draft.live))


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
                 *link_notes({c.path: (c.target, c.after) for c in changes if c.target != c.path},
                              {**facts.links, **{p.path: p.text for p in facts.pages}}), *templates.by_hand),
                tuple(_outside(facts, drafts)))
