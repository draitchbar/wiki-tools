"""wc_queries.py: the wiki-context server's four tools as functions, and
verify and drift for the citing wiki's wrapper.

Pure but for the Source it is given: every read goes through Ctx.source at
one commit (the configured ref's, or the call's `at`). A tool returns the
ToolResult wc_render makes, or a ToolError; an expected outcome is a value.

The page shape a team wiki gives its components and decisions has fixed
names (wc_names'); when a commit's pages are opened (`wiki_of`), what its
ontology.md calls them is put under those. On a wiki without them, tier 1 is
empty and the rest works.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

import wc_names
import wc_render
from wc_names import Names
from wc_pages import (
    DRIVE,
    HEX,
    NOT_IN_CLONE,
    NOT_IN_HISTORY,
    ONTOLOGY,
    Commit,
    Config,
    Page,
    Section,
    Snapshot,
    Source,
    ToolError,
    byte_order,
    link_target,
    normal_path,
    one_line,
    refusal_reason,
    refused,
    resolver,
    value,
    values,
)
from wc_render import Drift, Standing, ToolResult

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence

COMPONENT, DECISION = wc_names.KINDS
PATHS, EXPLAINS, SUPERSEDES, STATUS, STATUS_AS_OF = wc_names.KEYS
REJECTED, SUPERSEDED = "rejected", "superseded"  # `status` values; without an ontology.md any other is current
STATUS_ORDER = (wc_render.CURRENT, wc_render.OWN, wc_render.UNKNOWN, wc_render.SUPERSEDED, wc_render.REJECTED)
COMPONENT_SECTIONS = ("Decisions", "Conventions", "Pitfalls")

PATHS_MOST = 20
QUERY_CHARS = 200

E_PATHS = f"give 1 to {PATHS_MOST} paths, not {{n}}"
E_NO_QUERY = "give a query"
E_QUERY_LONG = f"query too long: {{n}} characters, at most {QUERY_CHARS}"
E_AT = 'at "{x}" refused: give a commit as 7 to 40 hex digits'
E_NOT_HISTORY = "commit {x} is not in the history of {ref}"
E_NOT_SERVED = 'no page "{path}" at {sha12}: only wiki/**/*.md and ontology.md are served'
E_SECTION = 'no section "{s}" in {path}; {has}'
E_DRIFT_AT = "drift needs at: the commit the citation was made at"
OUTSIDE_ROOTS = "outside the project roots"

GONE_NOTES = {NOT_IN_CLONE: "commit not in this clone", NOT_IN_HISTORY: "commit not in the history of {ref}"}

_TICKET = re.compile(r"(?<![\w-])[A-Z][A-Z0-9]+-[0-9]+(?![\w-])")
_WORD = re.compile(r"\w+")


@dataclass(frozen=True)
class Ctx:
    source: Source
    config: Config
    roots: tuple[str, ...] = ()  # the session's project folders, absolute
    share: int = 1  # how many wikis answer the call
    keyed: bool = False  # whether the server has several wikis


@dataclass(frozen=True)
class Wiki:
    """One commit's pages, under the fixed names, with what every query
    derives from them."""
    snapshot: Snapshot
    names: Names | None  # its ontology.md's; None without one
    resolve: Callable[[str], str | None]  # a link target's page path
    superseded_by: dict[str, str]  # a page's path -> the first page (by path) whose `supersedes` names it

    @property
    def pages(self) -> dict[str, Page]:
        return self.snapshot.pages

    def ordered(self) -> list[Page]:
        return [self.pages[path] for path in byte_order(self.pages)]

    def not_used(self, *, name_commit: bool = False) -> tuple[str, ...]:
        """The line saying its ontology.md can't be used, if so."""
        return wc_render.not_used(self.names.not_used if self.names else "",
                                  self.snapshot.commit.sha if name_commit else "")


def wiki_of(written: Snapshot) -> Wiki:
    names = wc_names.of(written)
    snapshot = wc_names.fixed(names, written) if names else written
    resolve = resolver(snapshot)
    pairs = [(target, path) for path in byte_order(snapshot.pages)
             for item in values(snapshot.pages[path], SUPERSEDES)
             if (target := resolve(link_target(item))) and target != path]
    return Wiki(snapshot, names, resolve, dict(reversed(pairs)))


def kind(page: Page) -> str:
    """The page's type, case folded as its status is; on an opened page
    (wiki_of) the fixed one it stands for."""
    return value(page, wc_names.TYPE).strip().casefold()


def counts(snapshot: Snapshot) -> tuple[tuple[str, int], ...]:
    """(type, pages) by type name, the untyped ("") last; ontology.md is
    served but is no page to count."""
    kinds = [kind(page) for path, page in snapshot.pages.items() if path != ONTOLOGY]
    return tuple((kind, kinds.count(kind)) for kind in sorted(set(kinds), key=lambda k: (not k, k)))


def named_section(page: Page, name: str) -> Section | None:
    """The page's first section with this heading, case folded."""
    return next((s for s in page.sections if s.heading.strip().casefold() == name.casefold()), None)


# --- the commit a call reads ---------------------------------------------------------

def _at(ctx: Ctx, ref: Commit, at: str | None) -> Commit | ToolError:
    """The commit a call serves: the ref's, or its `at`, which must be in
    the ref's history."""
    if at is None:
        return ref
    if not HEX.fullmatch(at):
        return ToolError(E_AT.format(x=one_line(at)))
    commit = ctx.source.resolve(at)
    if isinstance(commit, ToolError) or ctx.source.is_ancestor(commit.sha, ref.sha):
        return commit
    return ToolError(E_NOT_HISTORY.format(x=at, ref=ctx.config.ref), NOT_IN_HISTORY)


def _wiki(ctx: Ctx, commit: Commit) -> Wiki | ToolError:
    snapshot = ctx.source.snapshot(commit)
    return snapshot if isinstance(snapshot, ToolError) else wiki_of(snapshot)


def _open(ctx: Ctx, at: str | None) -> Wiki | ToolError:
    ref = ctx.source.resolve(ctx.config.ref)
    commit = ref if isinstance(ref, ToolError) else _at(ctx, ref, at)
    return commit if isinstance(commit, ToolError) else _wiki(ctx, commit)


# --- decisions ---------------------------------------------------------------------------

def live_end(wiki: Wiki, path: str) -> str:
    """The page at the live end of path's supersede chain, "" when nothing
    supersedes it; a cycle ends at the last page before one repeats."""
    end, seen = path, {path}
    while (after := wiki.superseded_by.get(end)) and after not in seen:
        end, seen = after, seen | {after}
    return end if end != path else ""


def standing(wiki: Wiki, page: Page) -> Standing:
    end = live_end(wiki, page.path)
    if end:
        return Standing(wc_render.SUPERSEDED, wiki.pages[end].title, end)
    if wiki.names:
        status, word = wiki.names.status(page.type, values(page, STATUS))
        return Standing(status, word=word)
    words = {SUPERSEDED: wc_render.SUPERSEDED, REJECTED: wc_render.REJECTED}
    return Standing(words.get(value(page, STATUS).strip().casefold(), wc_render.CURRENT))


def _explains(wiki: Wiki, page: Page, path: str) -> bool:
    return any(wiki.resolve(link_target(item)) == path for item in values(page, EXPLAINS))


def decisions_of(wiki: Wiki, component: Page) -> tuple[wc_render.DecisionLine, ...]:
    """The decisions about a component: those whose `explains` names it and
    those its Decisions section links, each once; current, the wiki's own
    words, unknown, superseded, rejected, in each group the newest
    `status_as_of` first, then by title."""
    section = named_section(component, COMPONENT_SECTIONS[0])
    linked = [wiki.resolve(link.target) for link in component.links
              if section and section.start <= link.line <= section.end]
    explaining = [page.path for page in wiki.ordered() if _explains(wiki, page, component.path)]
    found = [wiki.pages[path] for path in dict.fromkeys([*explaining, *filter(None, linked)])
             if kind(wiki.pages[path]) == DECISION]
    lines = [wc_render.DecisionLine(standing(wiki, page), page.title, value(page, STATUS_AS_OF), page.path)
             for page in sorted(found, key=lambda p: (p.title, p.path))]
    newest_first = sorted(lines, key=lambda d: d.as_of, reverse=True)
    return tuple(sorted(newest_first, key=lambda d: STATUS_ORDER.index(d.standing.status)))


# --- context_for_files ------------------------------------------------------------------

def _relative(roots: Sequence[str], arg: str) -> str | ToolError:
    """A file argument as a repository-relative path: an absolute one must
    be below one of the roots (compared at a `/` boundary, case folded for a
    root on a drive)."""
    path = arg.replace("\\", "/")
    if not roots or not (path.startswith("/") or DRIVE.match(path)):
        return normal_path(arg)

    def below(root: str) -> bool:
        head, rest = path[:len(root)], path[len(root):]
        same = head.casefold() == root.casefold() if DRIVE.match(root) else head == root
        return same and rest[:1] in ("", "/")

    tops = [root.replace("\\", "/").rstrip("/") for root in roots]
    top = next((root for root in tops if below(root)), None)
    if top is None:
        return refused(arg, OUTSIDE_ROOTS)
    inside = normal_path(path[len(top) + 1:])
    return refused(arg, refusal_reason(path[len(top) + 1:])) if isinstance(inside, ToolError) else inside


def _files(roots: Sequence[str], paths: Sequence[str]) -> tuple[str, ...] | ToolError:
    """The call's files, each once; the first refused one refuses the call."""
    if not 1 <= len(paths) <= PATHS_MOST:
        return ToolError(E_PATHS.format(n=len(paths)))
    found = [_relative(roots, arg) for arg in paths]
    refused = next((f for f in found if isinstance(f, ToolError)), None)
    return refused or tuple(dict.fromkeys(f for f in found if isinstance(f, str)))


def prefixes(page: Page) -> tuple[str, ...]:
    """A component's `paths` items, normalised; a refused one is left out."""
    return tuple(q for item in values(page, PATHS) if isinstance(q := normal_path(item), str))


def _under(prefix: str, file: str) -> bool:
    return file == prefix or file.startswith(prefix + "/")


def _longest(items: Iterable[str], files: Sequence[str], fold: Callable[[str], str]) -> str:
    """The longest of a component's items that one of the files is at or under."""
    return max((q for q in items if any(_under(fold(q), fold(f)) for f in files)), key=len, default="")


def _tier1(wiki: Wiki, files: Sequence[str]) -> list[tuple[Page, str, bool]]:
    """(component, its matching item, case folded?): exact matches, then
    case-folded ones for the files no component matches exactly; in each,
    the longest item first, then by path."""
    components = [(page, prefixes(page)) for page in wiki.ordered() if kind(page) == COMPONENT]
    exact = [(page, q, False) for page, items in components if (q := _longest(items, files, str))]
    unmatched = [f for f in files if not any(_under(q, f) for _, items in components for q in items)]
    folded = [(page, q, True) for page, items in components
              if not _longest(items, files, str) and (q := _longest(items, unmatched, str.casefold))]
    return [*sorted(exact, key=lambda m: -len(m[1])), *sorted(folded, key=lambda m: -len(m[1]))]


def _below_heading(page: Page, section: Section) -> tuple[str, ...]:
    return _trimmed(page.lines[section.start:section.end])


def _trimmed(lines: Sequence[str]) -> tuple[str, ...]:
    """lines without the blank ones at both ends."""
    filled = [i for i, ln in enumerate(lines) if ln.strip()]
    return tuple(lines[filled[0]:filled[-1] + 1]) if filled else ()


def _component(wiki: Wiki, page: Page, match: str, folded: bool) -> wc_render.ComponentBlock:
    """A component's block, in full."""
    sections = tuple(wc_render.SectionText(name.casefold(), section.slug, _below_heading(page, section))
                     for name in COMPONENT_SECTIONS[1:] if (section := named_section(page, name)))
    return wc_render.ComponentBlock(page.title, page.path, match, folded, sections, decisions_of(wiki, page))


def _path_token(files: Sequence[str]) -> re.Pattern[str]:
    """One of the files as a whole path token."""
    return re.compile(r"(?<![\w./-])(?:" + "|".join(map(re.escape, files)) + r")(?![\w/-]|\.\w)")


def _mention(wiki: Wiki, page: Page, token: re.Pattern[str]) -> wc_render.Mention | None:
    """Where a page names one of the files: body lines, and its frontmatter's
    lines when a `sources` item does."""
    cited = any(token.search(item) for item in page.sources)
    front = page.lines[:page.body_start - 1] if cited else ()
    body = page.lines[page.body_start - 1:]
    lines = tuple((n, ln) for n, ln in (*enumerate(front, 1), *enumerate(body, page.body_start)) if token.search(ln))
    first = next((n for n, _ in lines if n >= page.body_start), 0)
    inner = [s.slug for s in page.sections if s.start <= first <= s.end]
    named = {file for text in (*page.sources, *body) for file in token.findall(text)}
    return wc_render.Mention(page.title, page.path, inner[-1] if inner else None, lines, len(named),
                             standing(wiki, page) if kind(page) == DECISION else None) if named else None


def _mention_rank(mention: wc_render.Mention) -> tuple[int, int]:
    """Decisions first, by status; then the page naming more of the files.
    Not by matching lines: logs and indexes would win."""
    status = STATUS_ORDER.index(mention.standing.status) if mention.standing else len(STATUS_ORDER)
    return status, -mention.files


def context_for_files(ctx: Ctx, paths: Sequence[str], at: str | None = None) -> ToolResult | ToolError:
    wiki = _open(ctx, at)
    if isinstance(wiki, ToolError):
        return wiki
    files = _files(ctx.roots, paths)
    if isinstance(files, ToolError):
        return files
    # Only the first CONTEXT_PAGES blocks can be shown: the rest are named, so not filled.
    matches = _tier1(wiki, files)
    components = (*(_component(wiki, *match) for match in matches[:wc_render.CONTEXT_PAGES]),
                  *(wc_render.ComponentBlock(page.title, page.path, match, folded, (), ())
                    for page, match, folded in matches[wc_render.CONTEXT_PAGES:]))
    listed = {c.path for c in components} | {d.path for c in components for d in c.decisions}
    token = _path_token(files)
    found = (_mention(wiki, page, token) for page in wiki.ordered() if page.path not in listed)
    mentions = tuple(sorted(filter(None, found), key=_mention_rank))
    view = wc_render.ContextView(files, components, mentions, wiki.not_used())
    return wc_render.context(ctx.config, wiki.snapshot.commit, view, ctx.share)


# --- search_wiki ----------------------------------------------------------------------------

def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold()))


@dataclass(frozen=True)
class Query:
    text: str
    keys: tuple[str, ...]  # its ticket keys, each once
    words: set[str]  # those of the rest of it


def asked(text: str) -> Query:
    return Query(text, tuple(dict.fromkeys(_TICKET.findall(text))), _words(_TICKET.sub(" ", text)))


def _held(text: str, keys: Iterable[str]) -> tuple[str, ...]:
    """Those of the keys that are a ticket key of the text."""
    there = set(_TICKET.findall(text))
    return tuple(key for key in keys if key in there)


def _page_keys(page: Page, keys: Iterable[str]) -> tuple[str, ...]:
    """Those of the keys the page's title (its file name's too) or text holds."""
    return _held("\n".join((page.title, *page.lines)), keys)


def _holding(page: Page, words: set[str], keys: Sequence[str] = ()) -> tuple[tuple[int, str], ...]:
    """(1-based line, text) of each body line holding one of the words or keys."""
    body = enumerate(page.lines[page.body_start - 1:], page.body_start)
    return tuple((n, ln) for n, ln in body if words & _words(ln) or _held(ln, keys))


def score(page: Page, query: Query, held: Sequence[str]) -> int:
    """Additive: title or alias 100, 60 for each key held (_page_keys); for the words
    outside the keys: all in the title 50, each in the title or an alias 20,
    in `paths` 15, 2 per body line holding one (at most 10)."""
    words = query.words
    title = _words(page.title)
    named = title | {word for alias in page.aliases for word in _words(alias)}
    in_paths = {word for item in values(page, PATHS) for word in _words(item)}
    exact = any(name.strip().casefold() == query.text.strip().casefold() for name in (page.title, *page.aliases))
    return (100 * exact + 60 * len(held) + 50 * bool(words and words <= title) + 20 * len(words & named)
            + 15 * len(words & in_paths) + min(10, 2 * len(_holding(page, words))))


def _hit(wiki: Wiki, page: Page, query: Query) -> wc_render.Hit:
    summary = "" if page.frontmatter_problem else page.summary
    lines = _holding(page, query.words, query.keys)
    if len(lines) > wc_render.SEARCH_LINES:
        lines = tuple(sorted(lines, key=lambda line: not _held(line[1], query.keys)))
    return wc_render.Hit(page.path, page.title, page.type, standing(wiki, page) if kind(page) == DECISION else None,
                         summary, lines)


def search_wiki(ctx: Ctx, query: str, at: str | None = None) -> ToolResult | ToolError:
    wiki = _open(ctx, at)
    if isinstance(wiki, ToolError):
        return wiki
    if not query.strip():
        return ToolError(E_NO_QUERY)
    if len(query) > QUERY_CHARS:
        return ToolError(E_QUERY_LONG.format(n=len(query)))
    q = asked(query.strip())
    holders = [(page, _page_keys(page, q.keys)) for page in wiki.ordered()]
    missing = [key for key in q.keys if not any(key in held for _, held in holders)]
    scored = [(len(held), score(page, q, held), page) for page, held in holders]
    ranked = sorted((found for found in scored if found[1]), key=lambda found: (-found[0], -found[1]))
    best = [_hit(wiki, page, q) for _, _, page in ranked[:wc_render.hits_most(ctx.share)]]
    return wc_render.search(ctx.config, wiki.snapshot.commit, q.text, (best, len(ranked), missing), wiki.not_used())


# --- read_page, verify, drift ---------------------------------------------------------------

def _folded(text: str) -> str:
    return unicodedata.normalize("NFC", text).strip().casefold()


def _section(page: Page, wanted: str) -> Section | None:
    """A section by its slug as given, then by the slug case folded, then
    by its heading's text."""
    tries = ((s for s in page.sections if s.slug == wanted),
             (s for s in page.sections if s.slug == _folded(wanted)),
             (s for s in page.sections if _folded(s.heading) == _folded(wanted)))
    return next((s for found in tries for s in found), None)


def _cited(snapshot: Snapshot, path: str, section: str | None) -> tuple[Page, Section | None] | ToolError:
    """The page, and the section when one is asked for, or what is missing."""
    page = snapshot.pages.get(path)
    if page is None:
        return ToolError(E_NOT_SERVED.format(path=one_line(path), sha12=snapshot.commit.sha[:12]))
    found = _section(page, section) if section is not None else None
    if section is not None and found is None:
        slugs = wc_render.listed([wc_render.field(s.slug) for s in page.sections])
        has = f"its sections: {slugs}" if slugs else "it has no sections"
        return ToolError(E_SECTION.format(s=one_line(section), path=one_line(path), has=has))
    return page, found


def _gone(config: Config, error: ToolError) -> Drift | None:
    """drift's answer for an `at` this clone can't read: the citation's
    commit is not in the clone, or not in the served ref's history."""
    note = GONE_NOTES.get(error.kind)
    return Drift(wc_render.DELETED, (note.format(ref=config.ref),)) if note else None


def _span(page: Page, section: Section) -> tuple[str, ...]:
    return page.lines[section.start - 1:section.end]


def _drift_word(then: Page, section: Section | None, now: Page) -> str:
    if section is None:
        return wc_render.UNCHANGED if now.lines == then.lines else wc_render.CHANGED_OVERLAP
    there = next((s for s in now.sections if s.slug == section.slug), None)
    if there is None:
        return wc_render.DELETED
    if _span(now, there) != _span(then, section):
        return wc_render.CHANGED_OVERLAP
    return wc_render.UNCHANGED if now.lines == then.lines else wc_render.CHANGED_ELSEWHERE


def _same_status(old: Wiki, then: Page, new: Wiki, now: Page) -> bool:
    """Whether the page's own status, read at each commit with that commit's
    model, is the same but for its key, or a value replaced since."""
    old_names, names = old.names or Names(), new.names or Names()
    said = [old_names.live_status(then.type, item) for item in values(then, STATUS)]
    (was, was_word), (status, word) = (names.status(now.type, held) for held in (said, values(now, STATUS)))
    return (was, wc_names.folded(was_word)) == (status, wc_names.folded(word))


def _status_notes(old: Wiki, then: Page, new: Wiki, now: Page) -> tuple[str, ...]:
    """What a citing wiki most needs to hear: a cited decision that has
    since been superseded or rejected, or whose status is now another word
    or gone. With a data model now, a page that was a decision then counts
    as one: its type may have been merged into another's."""
    after = standing(new, now)
    cited_decision = kind(now) == DECISION or (new.names is not None and kind(then) == DECISION)
    if not cited_decision or after.status == wc_render.CURRENT:
        return ()
    if after.status in (wc_render.OWN, wc_render.UNKNOWN):
        if _same_status(old, then, new, now):
            return ()
        return (f"status: {wc_render.field(after.word)}" if after.word else "status-unknown",)
    if after.status == standing(old, then).status:
        return ()
    if after.status == wc_render.REJECTED:
        return ("rejected",)
    return (f"superseded-by {after.live_path}" if after.live_path else "superseded",)


def _drift(ctx: Ctx, ref: Commit, old: Wiki, cited: tuple[Page, Section | None]) -> Drift | ToolError:
    """How the cited page or section differs at the served ref."""
    then, section = cited
    new = old if old.snapshot.commit.sha == ref.sha else _wiki(ctx, ref)
    if isinstance(new, ToolError):
        return new
    now = new.pages.get(then.path)
    word = wc_render.DELETED if now is None else _drift_word(then, section, now)
    not_used = (*old.not_used(name_commit=True), *(new.not_used(name_commit=True) if new is not old else ()))
    notes = _status_notes(old, then, new, now) if now is not None and word != wc_render.DELETED else ()
    return Drift(word, notes, not_used)


def _relations(wiki: Wiki, page: Page) -> wc_render.Relations:
    def resolved(key: str) -> tuple[tuple[str, str | None], ...]:
        return tuple((item, wiki.resolve(link_target(item))) for item in values(page, key))

    return wc_render.Relations(resolved(EXPLAINS), resolved(SUPERSEDES), values(page, PATHS))


def _page_view(ctx: Ctx, wiki: Wiki, cited: tuple[Page, Section | None], drift: Drift | None) -> wc_render.PageView:
    page, section = cited
    text = _span(page, section) if section else page.lines[page.body_start - 1:]
    marked = wiki.names is not None and kind(page) == DECISION
    every = marked or (wiki.names is not None and not wiki.names.not_used)
    statuses, held = values(page, STATUS), standing(wiki, page)
    word = held.word if held.status == wc_render.OWN else held.status  # the mark's
    if marked and {*map(wc_names.folded, statuses)} == {wc_names.folded(word)}:
        statuses = ()  # they only repeat it
    return wc_render.PageView(
        path=page.path, title=page.title, type=page.type, statuses=statuses if every else statuses[:1],
        as_of=value(page, STATUS_AS_OF), standing=held, marked=marked, relations=_relations(wiki, page),
        changed=ctx.source.last_changed(wiki.snapshot.commit.sha, page.path), sources=page.sources,
        sections=page.sections, slug=section.slug if section else None, drift=drift, text=_trimmed(text),
        not_used=drift.not_used if drift else wiki.not_used())


@dataclass(frozen=True)
class _Read:
    ref: Commit
    commit: Commit  # the commit read: the ref's or the call's `at`
    path: str
    section: str | None
    drift: bool


def _read(ctx: Ctx, call: _Read) -> ToolResult | ToolError:
    wiki = _wiki(ctx, call.commit)
    if isinstance(wiki, ToolError):
        return wiki
    cited = _cited(wiki.snapshot, call.path, call.section)
    if isinstance(cited, ToolError):
        return cited
    drift = _drift(ctx, call.ref, wiki, cited) if call.drift else None
    if isinstance(drift, ToolError):
        return drift
    return wc_render.page(ctx.config, call.commit, _page_view(ctx, wiki, cited, drift))


def _cited_at(ctx: Ctx, path: str, at: str | None, drift: bool) -> tuple[Commit, Commit | Drift, str] | ToolError:
    """A citation's arguments, checked in the one order every call keeps:
    the configured ref, then `at`, then the path. Gives the ref's commit,
    the commit to read (or, for drift, why this clone can't read `at`) and
    the path."""
    ref = ctx.source.resolve(ctx.config.ref)
    if isinstance(ref, ToolError):
        return ref
    if drift and at is None:
        return ToolError(E_DRIFT_AT)
    commit = _at(ctx, ref, at)
    read: Commit | Drift | ToolError = commit
    if drift and isinstance(commit, ToolError):
        read = _gone(ctx.config, commit) or commit
    if isinstance(read, ToolError):
        return read
    wanted = normal_path(path)
    return wanted if isinstance(wanted, ToolError) else (ref, read, wanted)


def read_page(ctx: Ctx, path: str, section: str | None = None, at: str | None = None,
              drift: bool = False) -> ToolResult | ToolError:
    checked = _cited_at(ctx, path, at, drift)
    if isinstance(checked, ToolError):
        return checked
    ref, commit, wanted = checked
    if isinstance(commit, Drift):
        return wc_render.gone(ctx.config, ref, wanted if section is None else f"{wanted}#{section}", commit)
    return _read(ctx, _Read(ref, commit, wanted, section, drift))


def verify(ctx: Ctx, path: str, section: str | None, at: str) -> Literal["ok", "missing"] | ToolError:
    """Whether the cited page (and section) exists at the commit."""
    wiki = _open(ctx, at)
    if isinstance(wiki, ToolError):
        return wiki
    wanted = normal_path(path)
    if isinstance(wanted, ToolError):
        return wanted
    return "missing" if isinstance(_cited(wiki.snapshot, wanted, section), ToolError) else "ok"


def drift(ctx: Ctx, path: str, section: str | None, at: str) -> Drift | ToolError:
    """How a citation made at commit `at` stands at the served ref."""
    checked = _cited_at(ctx, path, at, drift=True)
    if isinstance(checked, ToolError):
        return checked
    ref, commit, wanted = checked
    old = commit if isinstance(commit, Drift) else _wiki(ctx, commit)
    if isinstance(old, ToolError | Drift):
        return old
    cited = _cited(old.snapshot, wanted, section)
    return cited if isinstance(cited, ToolError) else _drift(ctx, ref, old, cited)


# --- wiki_info ---------------------------------------------------------------------------------

def wiki_info(ctx: Ctx, rev: str | None = None) -> ToolResult | ToolError:
    """The wiki, its ref and commit; with rev, that revision's commit (the
    wrapper's resolve)."""
    ref = ctx.source.resolve(ctx.config.ref)
    if isinstance(ref, ToolError):
        return ref
    commit = ref if rev is None else ctx.source.resolve(rev)
    if isinstance(commit, ToolError):
        return replace(commit, message=one_line(commit.message))
    snapshot = ctx.source.snapshot(commit)
    if isinstance(snapshot, ToolError):
        return snapshot
    names = wc_names.of(snapshot)
    not_used = wc_render.not_used(names.not_used if names else "")
    view = wc_render.InfoView(rev, ctx.source.pushed(commit.sha), counts(snapshot), not_used)
    return wc_render.info(ctx.config, commit, view, keyed=ctx.keyed)
