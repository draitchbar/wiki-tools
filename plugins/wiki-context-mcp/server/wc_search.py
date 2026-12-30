"""wc_search.py: how well a page answers search_wiki's query.

Pure: the query's ticket keys and words, a page's score for them, and its
matching lines. wc_queries ranks the pages with it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wc_names import PATHS
from wc_pages import values

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from wc_pages import Page

_TICKET = re.compile(r"(?<![\w-])[A-Z][A-Z0-9]+-[0-9]+(?![\w-])")
_WORD = re.compile(r"\w+")


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold()))


@dataclass(frozen=True)
class Query:
    text: str
    keys: tuple[str, ...]  # its ticket keys, each once
    words: set[str]  # those of the rest of it


def asked(text: str) -> Query:
    return Query(text, tuple(dict.fromkeys(_TICKET.findall(text))), _words(_TICKET.sub(" ", text)))


def held(text: str, keys: Iterable[str]) -> tuple[str, ...]:
    """Those of the keys that are a ticket key of the text."""
    there = set(_TICKET.findall(text))
    return tuple(key for key in keys if key in there)


def page_keys(page: Page, keys: Iterable[str]) -> tuple[str, ...]:
    """Those of the keys the page's title (its file name's too) or text holds."""
    return held("\n".join((page.title, *page.lines)), keys)


def holding(page: Page, words: set[str], keys: Sequence[str] = ()) -> tuple[tuple[int, str], ...]:
    """(1-based line, text) of each body line holding one of the words or keys."""
    body = enumerate(page.lines[page.body_start - 1:], page.body_start)
    return tuple((n, ln) for n, ln in body if words & _words(ln) or held(ln, keys))


def score(page: Page, query: Query, held: Sequence[str]) -> int:
    """Additive: title or alias 100, 60 for each key held (page_keys); for the words
    outside the keys: all in the title 50, each in the title or an alias 20,
    in `paths` 15, 2 per body line holding one (at most 10)."""
    words = query.words
    title = _words(page.title)
    named = title | {word for alias in page.aliases for word in _words(alias)}
    in_paths = {word for item in values(page, PATHS) for word in _words(item)}
    exact = any(name.strip().casefold() == query.text.strip().casefold() for name in (page.title, *page.aliases))
    return (100 * exact + 60 * len(held) + 50 * bool(words and words <= title) + 20 * len(words & named)
            + 15 * len(words & in_paths) + min(10, 2 * len(holding(page, words))))
