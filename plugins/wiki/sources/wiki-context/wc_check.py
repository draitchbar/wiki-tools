"""wc_check.py: what `check` reports about a team wiki at its ref.

Pure but for the Source it is given: the page counts and the shape
problems that keep a page out of the tools' answers (wc_queries' page
shape). A problem is a warning; the wiki still reads.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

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
    refusal_reason,
    values,
)
from wc_render import CheckReport

if TYPE_CHECKING:
    from collections.abc import Callable

    from wc_pages import Snapshot


def _component_problems(page: Page) -> list[str]:
    if wc_queries.kind(page) != wc_queries.COMPONENT:
        return []
    items = values(page, wc_queries.PATHS)
    return [*([] if items else ["component without paths"]),
            *(f'paths item "{one_line(item)}" refused: {why}' for item in items if (why := refusal_reason(item))),
            *(f"component without ## {name}" for name in wc_queries.COMPONENT_SECTIONS
              if not wc_queries.named_section(page, name))]


def _decision_problems(page: Page) -> list[str]:
    if wc_queries.kind(page) != wc_queries.DECISION:
        return []
    return [f"decision without {key}" for key in (wc_queries.EXPLAINS, wc_queries.STATUS) if not values(page, key)]


def _page_problems(page: Page, resolve: Callable[[str], str | None]) -> list[str]:
    """One page's problems, each `<path>[:<line>]: <what>`."""
    dangling = [f"{key} [[{target}]] resolves to no page" for key in (wc_queries.EXPLAINS, wc_queries.SUPERSEDES)
                for item in values(page, key) if not resolve(target := link_target(item))]
    unread = [f"frontmatter not read: {page.frontmatter_problem}"] if page.frontmatter_problem else []
    return [*(f"{page.path}: {what}" for what in (*_component_problems(page), *_decision_problems(page))),
            *(f"{page.path}:{link.line}: link [[{link.target}]] resolves to no page"
              for link in page.links if not resolve(link.target)),
            *(f"{page.path}: {what}" for what in (*dangling, *unread))]


def _stem(path: str) -> str:
    return path.rsplit("/", 1)[-1].removesuffix(".md").casefold()


def _duplicates(paths: tuple[str, ...]) -> list[str]:
    """Pages a link by name can't tell apart: one file stem, case folded
    (ontology.md is no page, so it shares a stem with none)."""
    by_stem: dict[str, list[str]] = {}
    for path in (p for p in paths if p != ONTOLOGY):
        by_stem.setdefault(_stem(path), []).append(path)
    return [f"duplicate page slug {stem}: {', '.join(by_stem[stem])}" for stem in sorted(by_stem)
            if len(by_stem[stem]) > 1]


def problems(snapshot: Snapshot) -> tuple[str, ...]:
    """Every shape problem, pages by path, the duplicate stems last;
    ontology.md is the data model, no page, so it has none."""
    wiki = wc_queries.wiki_of(snapshot)
    pages = (page for page in wiki.ordered() if page.path != ONTOLOGY)
    return (*(line for page in pages for line in _page_problems(page, wiki.resolve)),
            *_duplicates(byte_order(snapshot.pages)))


def check(source: Source, config: Config) -> CheckReport | ToolError:
    commit = source.resolve(config.ref)
    if isinstance(commit, ToolError):
        return commit
    snapshot = source.snapshot(commit)
    if isinstance(snapshot, ToolError):
        return snapshot
    return CheckReport(config.folder, config.ref, commit, wc_queries.counts(snapshot), problems(snapshot))
