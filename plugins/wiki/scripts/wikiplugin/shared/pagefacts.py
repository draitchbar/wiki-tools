"""pagefacts.py: what lint and `ontology check` want of every page: its lines
and which of the required fields it lacks."""

from __future__ import annotations

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping

REQUIRED = ("title", "type", "sources", "created", "updated")


def text_lines(text: str) -> list[str]:
    """awk's records: split on newline, no empty record after a final one."""
    ls = text.split("\n")
    if ls[-1] == "":
        ls.pop()
    return ls


def missing_fields(fields: Mapping[str, str]) -> list[str]:
    """The REQUIRED fields without a value; of sources, without the key.
    fields: frontmatter.scalars of the page."""
    return [k for k in REQUIRED if (k not in fields if k == "sources" else not fields.get(k))]
