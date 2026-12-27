"""wc_check.py: what `check` reports about a team wiki at its ref.

Pure but for the Source it is given: the page counts and the shape
problems that keep a page out of the tools' answers (wc_queries' page
shape). A problem is a warning; the wiki still reads.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import wc_queries
from wc_pages import Config, Page, Source, ToolError, byte_order, link_target, normal_path, values
from wc_render import CheckReport, one_line

if TYPE_CHECKING:
    from collections.abc import Callable

    from wc_pages import Snapshot


def _component_problems(page: Page) -> list[str]:
    if page.type != wc_queries.COMPONENT:
        return []
    items = values(page, wc_queries.PATHS)
    refused = [(item, path) for item in items if isinstance(path := normal_path(item), ToolError)]
    return [*([] if items else ["component without paths"]),
            *(f'paths item "{one_line(item)}" refused: {wc_queries.refusal(error)}' for item, error in refused),
            *(f"component without ## {name}" for name in wc_queries.COMPONENT_SECTIONS
              if not wc_queries.named_section(page, name))]


def _decision_problems(page: Page) -> list[str]:
    if page.type != wc_queries.DECISION:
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
    """Pages a link by name can't tell apart: one file stem, case folded."""
    stems = sorted({_stem(path) for path in paths})
    shared = [(stem, [path for path in paths if _stem(path) == stem]) for stem in stems]
    return [f"duplicate page slug {stem}: {', '.join(same)}" for stem, same in shared if len(same) > 1]


def problems(snapshot: Snapshot) -> tuple[str, ...]:
    """Every shape problem, pages by path, the duplicate stems last."""
    wiki = wc_queries.wiki_of(snapshot)
    return (*(line for page in wiki.ordered() for line in _page_problems(page, wiki.resolve)),
            *_duplicates(byte_order(snapshot.pages)))


def check(source: Source, config: Config) -> CheckReport | ToolError:
    commit = source.resolve(config.ref)
    if isinstance(commit, ToolError):
        return commit
    snapshot = source.snapshot(commit)
    if isinstance(snapshot, ToolError):
        return snapshot
    return CheckReport(config.folder, config.ref, commit, wc_queries.counts(snapshot), problems(snapshot))
