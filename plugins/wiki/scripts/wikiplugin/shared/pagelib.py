"""pagelib.py: a wiki's pages and their names, shared by lint, ontology,
query and sync-status (which only counts them). What a page's frontmatter
says: frontmatter.py.

The page list and slugs are lint's identities of a page (lint.py's docstring
has their rules); a link's is wikitext.py's.
"""

from __future__ import annotations

import os
import re
import unicodedata

from wikiplugin.guard import contract
from wikiplugin.guard.hookjson import lower

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable

# A run of + or # that doesn't end a word (fold): at its start, or inside it.
_NOT_AT_END = re.compile(r"(?<!\S)[+#]+|[+#]+(?=[^\s+#])")


def _key(s: str) -> bytes:
    return contract.bytes_key(s)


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
    return lower(p.rsplit("/", 1)[-1].removesuffix(".md"))


def page_names(slug: str, titles: Iterable[str], aliases: Iterable[str]) -> tuple[str, ...]:
    """The names a page answers to, as written; two are compared by fold."""
    return (slug, *titles, *aliases)


def fold(name: str) -> str:
    """A name as two names are compared: NFKC, casefolded, every run of
    characters that are not letters, digits or marks one space. A run of `+`
    or `#` that ends a word stays, so C, C++ and C# are three names; in
    `Offer #2` and `a+b` it is a space."""
    kept = (c if unicodedata.category(c)[0] in "LMN" or c in "+#" else " "
            for c in unicodedata.normalize("NFKC", name).casefold())
    return " ".join(_NOT_AT_END.sub(" ", "".join(kept)).split())
