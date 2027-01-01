"""ontology/migrate_links.py: what `ontology migrate` lists to do by hand
about links: index.md's rows of the moved pages, links to them by path, and
their own relative links. Pure functions of paths and texts; paths are
relative to the wiki's root."""

from __future__ import annotations

import re

from wikiplugin.guard.hookjson import lower
from wikiplugin.shared.wikitext import _DIR_CUT, _LINK, _LINK_CUT, _SP, links_of

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

INDEX = "wiki/index.md"

_HEADING = re.compile(r"##[ \t]+(.*?)[ \t#]*")
_MD_LINK = re.compile(r"\]\([ \t]*(<[^>\n]*>|(?:[^()\s]|\([^()\s]*\))+)")
_NOT_RELATIVE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:|[/\\#]")
_PERCENT = re.compile(r"(?:%[0-9A-Fa-f]{2})+")


def file_name(path: str) -> str:
    return path.rpartition("/")[2]


def folder_of(path: str) -> str:
    return path.rpartition("/")[0]


def code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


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
                and lower(file_name(path).removesuffix(".md")) in slugs]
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


def _broken_by_move(old: str, new: str, text: str) -> list[str]:
    """The relative links of a page moved from old to new that mean another path there."""
    links = dict.fromkeys(m.group(1) for m in _MD_LINK.finditer(text))
    return [f"]({link})" for link in links
            if (path := _unescaped(link)) and not _NOT_RELATIVE.match(path)
            and _resolved(folder_of(old), path) != _resolved(folder_of(new), path)]


def link_notes(moved: Mapping[str, tuple[str, str]], texts: Mapping[str, str]) -> Iterator[str]:
    """A line per finding. moved: a page's path -> (its new one, its text);
    texts: every text whose links may name a moved page."""
    slugs = {lower(file_name(p).removesuffix(".md")) for p in moved}
    if not slugs:
        return
    yield from _index_rows(texts.get(INDEX, ""), slugs)
    for path, text in texts.items():
        if links := _path_links(text, slugs):
            yield f"`{moved[path][0] if path in moved else path}`: links by path to a moved page: {code(links)}"
    for old, (new, text) in moved.items():
        if links := _broken_by_move(old, new, text):
            yield f"`{new}`: relative links written for `{folder_of(old)}/`: {code(links)}"
