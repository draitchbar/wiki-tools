"""wc_check.py: what `check` reports about a team wiki at its ref.

Pure but for the Source it is given: the page counts and the shape
problems that keep a page out of the tools' answers (wc_queries' page
shape), or the data model's that do so for many. A problem is a warning; the
wiki still reads.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import wc_names
import wc_queries
from wc_pages import (
    ONTOLOGY,
    Config,
    Page,
    Source,
    ToolError,
    byte_order,
    link_target,
    one_line,
    path_item,
    refusal_reason,
    stem,
    values,
)
from wc_render import CheckReport, not_used

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from wc_names import Names
    from wc_pages import Snapshot


def _component_problems(page: Page) -> list[str]:
    if wc_queries.kind(page) != wc_queries.COMPONENT:
        return []
    items = values(page, wc_queries.PATHS)
    return [*([] if items else ["component without paths"]),
            *(f'paths item "{one_line(item)}" refused: {why}' for item in items
              if (why := refusal_reason(path_item(item).path))),
            *(f"component without ## {name}" for name in wc_queries.COMPONENT_SECTIONS
              if not wc_queries.named_section(page, name))]


def _decision_problems(page: Page, keys: Sequence[str]) -> list[str]:
    """keys: those a decision is reported without."""
    if wc_queries.kind(page) != wc_queries.DECISION:
        return []
    return [f"decision without {key}" for key in keys if not values(page, key)]


def _lost_type(names: Names, kind: str) -> str:
    live = names.live_type(kind)
    became = f"became `{live}`, the type of other pages too" if live else "was dropped"
    return f"{ONTOLOGY}: type `{kind}` {became}: only pages still of type `{kind}` are read as a {kind}"


def _page_problems(page: Page, resolve: Callable[[str], str | None], keys: Sequence[str]) -> list[str]:
    """One page's problems, each `<path>[:<line>]: <what>`."""
    dangling = [f"{key} [[{target}]] resolves to no page" for key in (wc_queries.EXPLAINS, wc_queries.SUPERSEDES)
                for item in values(page, key) if not resolve(target := link_target(item))]
    unread = [f"frontmatter not read: {page.frontmatter_problem}"] if page.frontmatter_problem else []
    return [*(f"{page.path}: {what}" for what in (*_component_problems(page), *_decision_problems(page, keys))),
            *(f"{page.path}:{link.line}: link [[{link.target}]] resolves to no page"
              for link in page.links if not resolve(link.target)),
            *(f"{page.path}: {what}" for what in (*dangling, *unread))]


def _duplicates(paths: tuple[str, ...]) -> list[str]:
    """Pages a link by name can't tell apart: one file stem, case folded
    (ontology.md is no page, so it shares a stem with none)."""
    by_stem: dict[str, list[str]] = {}
    for path in (p for p in paths if p != ONTOLOGY):
        by_stem.setdefault(stem(path).casefold(), []).append(path)
    return [f"duplicate page slug {name}: {', '.join(by_stem[name])}" for name in sorted(by_stem)
            if len(by_stem[name]) > 1]


def problems(snapshot: Snapshot) -> tuple[str, ...]:
    """Every shape problem: the data model's, pages by path, the duplicate
    stems last; ontology.md is no page, so it has none of a page's. A model
    in which no field is a decision's status is one problem, not one for
    each decision without it, and also one when they all have it: the wiki's
    own field for it is then not read."""
    wiki = wc_queries.wiki_of(snapshot)
    names = wiki.names if wiki.names and not wiki.names.not_used else None
    pages = [page for page in wiki.ordered() if page.path != ONTOLOGY]
    no_field = names is not None and not names.lists(wc_queries.STATUS, wc_queries.DECISION)
    keys = (wc_queries.EXPLAINS,) if no_field else (wc_queries.EXPLAINS, wc_queries.STATUS)
    decision = (names and names.live_type(wc_queries.DECISION)) or wc_queries.DECISION
    return (*(_lost_type(names, kind) for kind in wc_names.KINDS if names and names.is_lost(kind)),
            *([f"{ONTOLOGY}: no field of `{decision}` stands for `{wc_queries.STATUS}`"]
              if no_field and any(wc_queries.kind(page) == wc_queries.DECISION for page in pages) else []),
            *(line for page in pages for line in _page_problems(page, wiki.resolve, keys)),
            *_duplicates(byte_order(snapshot.pages)))


def check(source: Source, config: Config) -> CheckReport | ToolError:
    commit = source.resolve(config.ref)
    if isinstance(commit, ToolError):
        return commit
    snapshot = source.snapshot(commit)
    if isinstance(snapshot, ToolError):
        return snapshot
    names = wc_names.of(snapshot)
    return CheckReport(config.folder, config.ref, commit, wc_queries.counts(snapshot), problems(snapshot),
                       not_used(names.not_used if names else ""))
