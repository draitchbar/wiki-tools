"""wc_pages.py: the wiki-context server's shared types and its page reader.

Pure: no I/O. The types every wc_* module shares (Config, Commit, Page,
Snapshot, ToolError), the Source protocol that wc_git's Clone and the tests'
FakeSource implement, the served set, path confinement, and the reader:
frontmatter (the subset of `frontmatter.props`, copied, because this server
never imports the wiki plugin), sections and their slugs, and links.

A slug: the heading NFC-normalised and casefolded; letters, marks and
digits of any script kept (but the invisible characters the guard refuses
in a call), every other run one `-`, ends trimmed; an empty one is
`section-<n>` (n the heading's place on the page), a taken one gets the
first free `-2`, `-3`, ...
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

E_BAD_REF = "ref {ref} is not a commit in this clone"
E_NOT_IN_CLONE = "commit {x} not in this clone"
NOT_IN_CLONE = "not-in-clone"
NOT_IN_HISTORY = "not-in-history"

DEFAULT_REF = "HEAD"
SUMMARY_CHARS = 200
SERVED_MODES = frozenset({"100644", "100755"})
ONTOLOGY = "ontology.md"

PropValue = str | list[str]


@dataclass(frozen=True)
class ToolError:
    message: str  # one line, never an absolute folder; 1b sends it as the isError text
    kind: str = ""  # "", NOT_IN_CLONE, NOT_IN_HISTORY or one of wc_git's for open_clone
    detail: str = ""  # git's first stderr line, for check's stderr only


def with_slashes(path: str, windows: bool) -> str:
    """path with forward slashes; elsewhere a backslash is part of a name."""
    return path.replace("\\", "/") if windows else path


@dataclass(frozen=True)
class Config:
    folder: str  # the wiki clone's top, absolute, forward slashes
    ref: str = DEFAULT_REF
    cite_key: str = "team"

    @property
    def name(self) -> str:
        return self.folder.rstrip("/").rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Commit:
    sha: str  # 40 hex, lower case
    date: str  # committer date, YYYY-MM-DD


@dataclass(frozen=True)
class Change:
    """A page's last change at or before a commit."""
    sha: str
    date: str


@dataclass(frozen=True)
class Section:
    heading: str
    level: int
    slug: str
    start: int  # 1-based line of the heading in Page.lines
    end: int  # last line, inclusive


@dataclass(frozen=True)
class Link:
    target: str  # as written, before |, without a #anchor
    text: str
    line: int  # 1-based


@dataclass(frozen=True)
class Page:
    path: str
    lines: tuple[str, ...]
    body_start: int
    props: dict[str, PropValue]
    frontmatter_problem: str  # "", "no closing ---" or "line <n> not read"
    title: str
    type: str
    aliases: tuple[str, ...]
    sources: tuple[str, ...]
    updated: str
    summary: str
    sections: tuple[Section, ...]
    links: tuple[Link, ...]


@dataclass(frozen=True)
class Snapshot:
    commit: Commit
    pages: dict[str, Page]  # served path -> Page, keys in UTF-8 byte order


class Source(Protocol):
    def resolve(self, rev: str) -> Commit | ToolError: ...
    def snapshot(self, commit: Commit) -> Snapshot | ToolError: ...
    def last_changed(self, sha: str, path: str) -> Change | None: ...  # never raises
    def is_ancestor(self, older: str, newer: str) -> bool: ...  # never raises; equal -> True
    def pushed(self, sha: str) -> bool: ...  # never raises


def byte_order(paths: Iterable[str]) -> tuple[str, ...]:
    """The paths, each once, in UTF-8 byte order (git's)."""
    return tuple(sorted(set(paths), key=lambda p: p.encode("utf-8", "surrogatepass")))


# --- the served set and confinement ----------------------------------------

_SERVED_PATH = re.compile(r"wiki/(?:[^/]+/)*[^/]+\.md", re.DOTALL)
HEX = re.compile(r"[0-9a-fA-F]{7,40}")  # a commit as given: `at`, or a rev git may know as a commit
DRIVE = re.compile(r"[A-Za-z]:")


def _has_control(path: str) -> bool:
    return any(unicodedata.category(c) == "Cc" for c in path)


def served(entries: Iterable[tuple[str, str, str]]) -> tuple[str, ...]:
    """The served paths of a commit's tree entries (mode, type, path):
    regular blobs at ontology.md or wiki/**/*.md, no control character in
    the path (results stay one line a path), in byte order."""
    return byte_order(path for mode, kind, path in entries
                      if mode in SERVED_MODES and kind == "blob" and not _has_control(path)
                      and (path == ONTOLOGY or _SERVED_PATH.fullmatch(path)))


def _refusal(path: str) -> str:
    segments = path.split("/")
    checks = (
        (path == "", "empty"),
        (_has_control(path), "has a control character"),
        (path.startswith("/"), "absolute"),
        (bool(DRIVE.match(path)), "a drive"),
        (":" in path, "has ':'"),
        ("." in segments or ".." in segments, "has a '.' or '..' segment"),
    )
    return next((why for failed, why in checks if failed), "")


# What can end a line: the control characters (category Cc, U+0085 among
# them), U+2028 and U+2029.
_BREAK = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def one_line(text: str) -> str:
    """text with each character that can end a line as an escape (\\x0a,
    \\u2028), so a result line or message that quotes it stays one line."""
    return _BREAK.sub(lambda m: f"\\x{ord(m.group()):02x}" if ord(m.group()) < 256 else f"\\u{ord(m.group()):04x}",
                      text)


def _slashed(arg: str) -> str:
    path = arg.replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def refusal_reason(arg: str) -> str:
    """Why normal_path refuses a path argument; "" when it doesn't."""
    return _refusal(_slashed(arg))


def refused(arg: str, why: str) -> ToolError:
    """The refusal of a path argument, naming it and why."""
    return ToolError(f'path "{one_line(arg)}" refused: {why}')


def normal_path(arg: str) -> str | ToolError:
    """A path argument as a repository-relative path with forward slashes,
    or the refusal naming it."""
    why = refusal_reason(arg)
    return refused(arg, why) if why else _slashed(arg).removesuffix("/")


@dataclass(frozen=True)
class PathItem:
    """An item of a component's `paths`: `<path>`, or `<repository>: <path>`."""
    written: str
    repository: str  # as a --repo value names one; "" for a path in every repository
    path: str


def path_item(written: str) -> PathItem:
    """The item's parts, its path not checked. What stands before the first
    `: ` is a repository when it could be a relative path; a drive is none."""
    repository, colon, path = written.partition(": ")
    if not colon or DRIVE.match(written) or refusal_reason(repository):
        return PathItem(written, "", written)
    return PathItem(written, repository, path.lstrip(" "))


# --- frontmatter: the plugin's frontmatter.props's grammar ------------------
# Copied from plugins/wiki/scripts/wikiplugin/shared/frontmatter.py and wikitext.py (_SP, _LINK);
# tests/test_wiki_context_pages.py runs both readers over one table.

_SP = " \t\n\v\f\r"
_LINK = re.compile(r"\[\[[^\]\n]+\]\]")
_FENCE = re.compile(r"---[ \t\n\v\f\r]*")
_PROP = re.compile(r"([A-Za-z0-9_-]+):(.*)", re.ASCII | re.DOTALL)
_KEY_LINE = re.compile(r"([^ \t#-].*?):(?:[ \t]|$)")
_ITEM = re.compile(r"([ \t]*)-(?:[ \t]+(.*))?", re.DOTALL)
_NESTED = re.compile(r"[ \t]+[^\s-][^:]*:(?:\s|$)")
_DQ_ESC = re.compile(r'\\(["\\])')
_NO_COMMENT = re.compile(r"""(?:(?<![^ \t,\[])(?:"(?:\\.|[^"\\])*"|'(?:''|[^'])*')|(?<=[^ \t])\#|[^#])*""", re.DOTALL)
_INLINE_ITEM = re.compile(r"""\s*("(?:\\.|[^"\\])*"|'(?:''|[^'])*'|(?:\[\[[^\]]*\]\]|[^,])*?)\s*(?:,|\Z)""",
                          re.DOTALL)


@dataclass(frozen=True)
class _Raw:
    """A key as written: the text after its colon and the items below it."""
    value: str
    items: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Frontmatter:
    keys: tuple[tuple[str, _Raw], ...]  # in order, a repeated key's too
    closed: bool  # an opening fence and a closing one
    lines: int  # lines from the file's top through the closing fence (0 without)
    unread: int  # the first frontmatter line not read, from the file's top (0: none)


def _uncommented(s: str) -> str:
    m = _NO_COMMENT.match(s.strip(_SP))
    return m.group().rstrip(_SP) if m else ""


def _split(text: str) -> list[str]:
    return [ln.removesuffix("\r") for ln in text.removeprefix("\ufeff").split("\n")]


def _fenced(lines: Sequence[str]) -> tuple[Sequence[str], bool]:
    """The lines between the --- fences, and whether both are there."""
    if not _FENCE.fullmatch(lines[0]):
        return [], False
    end = next((i for i, ln in enumerate(lines[1:], 1) if _FENCE.fullmatch(ln)), 0)
    return (lines[1:end], True) if end else ([], False)


def _quiet(ln: str) -> bool:
    """A blank or comment line, which holds nothing to read."""
    return not ln.strip(_SP) or ln.lstrip(" \t").startswith("#")


def _closes(ln: str, raw: _Raw) -> bool:
    """Whether a line below an open key ends its items: a nested map's
    first line, or a line that reads as another key."""
    return bool((not raw.items and _NESTED.match(ln)) or _KEY_LINE.match(ln))


def _frontmatter(lines: Sequence[str]) -> _Frontmatter:
    """frontmatter._keys's walk; also the first line that gives nothing."""
    fm, closed = _fenced(lines)
    keys: list[tuple[str, _Raw]] = []
    unread: list[int] = []
    is_open = False  # whether items may follow the last key
    indent = ""
    for number, ln in enumerate(fm, 2):
        prop = _PROP.fullmatch(ln)
        item = _ITEM.fullmatch(ln) if is_open and not prop else None
        if prop:
            keys.append((prop.group(1), _Raw(_uncommented(prop.group(2)))))
            is_open = not keys[-1][1].value
        elif item and item.group(1) == (indent if keys[-1][1].items else item.group(1)):
            name, raw = keys[-1]
            indent = item.group(1)
            keys[-1] = (name, _Raw(raw.value, (*raw.items, _uncommented(item.group(2) or ""))))
        else:  # read by nothing; a nested map or another key ends the items
            closing = is_open and not item and _closes(ln, keys[-1][1])
            if item or closing or not _quiet(ln):
                unread.append(number)
            is_open = is_open and not closing
    return _Frontmatter(tuple(keys), closed, len(fm) + 2 if closed else 0, unread[0] if unread else 0)


def unquoted(s: str) -> str:
    """s without its one pair of quotes, their escapes undone."""
    if len(s) < 2 or s[0] != s[-1] or s[0] not in "\"'":
        return s
    return _DQ_ESC.sub(r"\1", s[1:-1]) if s[0] == '"' else s[1:-1].replace("''", "'")


def _values(items: Iterable[str]) -> list[str]:
    return [v for v in map(unquoted, items) if v]


def _typed(raw: _Raw) -> PropValue:
    v = raw.value
    if raw.items:
        return _values(raw.items)
    if v.startswith("{") and v.endswith("}"):
        return ""
    if v.startswith("[") and v.endswith("]") and not _LINK.fullmatch(v):
        return _values(m.group(1) for m in _INLINE_ITEM.finditer(v[1:-1]))
    return unquoted(v)


def _props(fm: _Frontmatter) -> dict[str, PropValue]:
    return {key: _typed(raw) for key, raw in dict(fm.keys).items()}


def props(text: str) -> dict[str, PropValue]:
    """The page's frontmatter values, a list for a list; as frontmatter.props."""
    return _props(_frontmatter(_split(text)))


def _problem(fm: _Frontmatter, lines: Sequence[str]) -> str:
    if _FENCE.fullmatch(lines[0]) and not fm.closed:
        return "no closing ---"
    return f"line {fm.unread} not read" if fm.unread else ""


def _items(value: PropValue | None) -> tuple[str, ...]:
    if isinstance(value, list):
        return tuple(value)
    return (value,) if value else ()


def values(page: Page, key: str) -> tuple[str, ...]:
    """A key's items as written (a scalar is one item, an empty one none)."""
    return _items(page.props.get(key))


def value(page: Page, key: str) -> str:
    """A key's scalar, or a list's first item; "" when absent or empty."""
    return next(iter(values(page, key)), "")


# --- sections and slugs ---------------------------------------------------------

# A local copy of guard._CF_INVISIBLE's set (plugins/wiki/scripts/wikiplugin/guard/guard.py):
# letters and marks the guard refuses in a call, so no slug holds one.
INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\ufe00-\ufe0f\uffa0"
                       "\U000e0100-\U000e01ef]")


def _kept(c: str) -> bool:
    return unicodedata.category(c)[0] in "LMN" and not INVISIBLE.match(c)


def _base_slug(heading: str) -> str:
    folded = unicodedata.normalize("NFC", heading).casefold()
    return "-".join("".join(c if _kept(c) else " " for c in folded).split())


def slugs(headings: Sequence[str]) -> tuple[str, ...]:
    """Each heading's slug on one page, in order."""
    taken: set[str] = set()
    found: list[str] = []
    for n, heading in enumerate(headings, 1):
        base = _base_slug(heading) or f"section-{n}"
        slug = next(s for s in (base, *(f"{base}-{i}" for i in range(2, len(headings) + 2))) if s not in taken)
        taken.add(slug)
        found.append(slug)
    return tuple(found)


_CODE_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*))?")
_CLOSING = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")
_LIST = re.compile(r"[ \t]*(?:[-*+]|[0-9]+[.)])(?:[ \t]|$)")
_LINK_PARTS = re.compile(r"\[\[([^\]\n]+)\]\]")


def _outside_fences(lines: Sequence[str], start: int) -> list[tuple[int, str]]:
    """(1-based number, line) of each line from start on that is neither in
    a code fence nor a fence line itself."""
    found: list[tuple[int, str]] = []
    fence = ""
    for number, ln in enumerate(lines[start - 1:], start):
        m = _CODE_FENCE.match(ln)
        if fence:
            fence = "" if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                and not ln[m.end():].strip() else fence
        elif m:
            fence = m.group(1)
        else:
            found.append((number, ln))
    return found


def _heading(ln: str) -> tuple[int, str] | None:
    m = _HEADING.fullmatch(ln)
    if not m:
        return None
    return len(m.group(1)), _CLOSING.sub("", (m.group(2) or "").strip()).strip()


def _sections(body: Sequence[tuple[int, str]], last: int) -> tuple[Section, ...]:
    found = [(number, h) for number, ln in body if (h := _heading(ln))]
    names = slugs([text for _, (_, text) in found])

    def end(i: int) -> int:
        level = found[i][1][0]
        return next((n - 1 for n, (lv, _) in found[i + 1:] if lv <= level), last)

    return tuple(Section(text, level, slug, number, end(i))
                 for i, ((number, (level, text)), slug) in enumerate(zip(found, names, strict=True)))


def link_target(value: str) -> str:
    """The target of a link as written (`[[t#a|x]]`, or a plain name)."""
    inner = value.strip(_SP)
    if inner.startswith("[[") and inner.endswith("]]"):
        inner = inner[2:-2]
    return inner.split("|", 1)[0].split("#", 1)[0].strip(_SP)


def _link(inner: str, number: int) -> Link:
    written, bar, text = inner.partition("|")
    target = link_target(written)
    return Link(target, text.strip(_SP) if bar else target, number)


def _links(body: Sequence[tuple[int, str]]) -> tuple[Link, ...]:
    found = (_link(m.group(1), number) for number, ln in body for m in _LINK_PARTS.finditer(ln))
    return tuple(link for link in found if link.target)


def _summary(body: Sequence[tuple[int, str]]) -> str:
    """The first paragraph; a fence (a gap in body's numbers) ends one too."""
    paragraph: list[str] = []
    last = 0
    for number, ln in body:
        prose = ln.strip(_SP) and not _heading(ln) and not _LIST.match(ln)
        if paragraph and (not prose or number != last + 1):
            break
        if prose:
            paragraph.append(ln.strip(_SP))
        last = number
    return " ".join(" ".join(paragraph).split())[:SUMMARY_CHARS].rstrip()


def stem(path: str) -> str:
    """A path's file name without `.md`, as a link by name gives it."""
    return path.rsplit("/", 1)[-1].removesuffix(".md")


def parse_page(path: str, text: str) -> Page:
    lines = _split(text)
    fm = _frontmatter(lines)
    found = _props(fm)
    body = _outside_fences(lines, fm.lines + 1)
    sections = _sections(body, len(lines))
    title = found.get("title")
    h1 = next((s.heading for s in sections if s.level == 1 and s.heading), "")
    return Page(
        path=path, lines=tuple(lines), body_start=fm.lines + 1, props=found,
        frontmatter_problem=_problem(fm, lines),
        title=title.strip(_SP) if isinstance(title, str) and title.strip(_SP) else h1 or stem(path),
        type=next(iter(_items(found.get("type"))), ""),
        aliases=_items(found.get("aliases")), sources=_items(found.get("sources")),
        updated=next(iter(_items(found.get("updated"))), ""),
        summary=_summary(body), sections=sections, links=_links(body))


# --- links ------------------------------------------------------------------------

_UP = re.compile(r"\A(?:\.\.?/)+")


def _first_by(pages: Sequence[Page], names: Callable[[Page], Iterable[str]]) -> dict[str, str]:
    """Each casefolded name -> the first page (in the given order) it names."""
    index: dict[str, str] = {}
    for page in pages:
        for name in names(page):
            index.setdefault(name.casefold(), page.path)
    return index


def resolver(snapshot: Snapshot) -> Callable[[str], str | None]:
    """resolve_link for many targets in one snapshot: its indexes built once."""
    pages = [snapshot.pages[p] for p in sorted(byte_order(snapshot.pages), key=lambda p: p == ONTOLOGY)]
    by_path = _first_by(pages, lambda p: (p.path.removeprefix("wiki/").removesuffix(".md"),))
    tiers = (_first_by(pages, lambda p: (stem(p.path),)), _first_by(pages, lambda p: (p.title,)),
             _first_by(pages, lambda p: p.aliases))

    def by_name(name: str) -> str | None:
        return next((tier[name] for tier in tiers if name in tier), None) if name else None

    def resolve(target: str) -> str | None:
        name = target.strip(_SP).casefold()
        if _UP.sub("", name) == ONTOLOGY and ONTOLOGY in snapshot.pages:
            return ONTOLOGY
        if "/" not in name:
            return by_name(name)
        wanted = _UP.sub("", name).removeprefix("wiki/").removesuffix(".md")
        return by_path.get(wanted) or by_name(name.rsplit("/", 1)[-1].removesuffix(".md"))

    return resolve


def resolve_link(target: str, snapshot: Snapshot) -> str | None:
    """The served path a link target names, or None: a target with `/` by
    its path below wiki/ (else its last segment); one without by stem, then
    title, then alias, casefolded; of several, the first in byte order.
    ontology.md is the data model, no page: any wiki page comes before it
    in each of these, and `ontology.md` itself names it."""
    return resolver(snapshot)(target)
