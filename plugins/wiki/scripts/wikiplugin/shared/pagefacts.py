"""pagefacts.py: what a page's text says about itself, as lint reads it: its
lines, its frontmatter fields, and which of the required ones it lacks."""

from __future__ import annotations

import re

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping

REQUIRED = ("title", "type", "sources", "created", "updated")

_FENCE = re.compile(r"---[ \t\n\v\f\r]*")
_KEY = re.compile(r"[A-Za-z_]+:", re.ASCII)
_VAL_HEAD = re.compile(r"[^:]*:[ \t\n\v\f\r]*")
_VAL_QUOTES = re.compile(r"^[\"']|[\"'][ \t\n\v\f\r]*$")
_SRC_ITEM = re.compile(r"[ \t\n\v\f\r]+-[ \t\n\v\f\r]*[^ \t\n\v\f\r]")


def text_lines(text: str) -> list[str]:
    """awk's records: split on newline, no empty record after a final one."""
    ls = text.split("\n")
    if ls[-1] == "":
        ls.pop()
    return ls


def _val(s: str) -> str:
    m = _VAL_HEAD.match(s)
    assert m is not None  # the caller's _KEY match guarantees the ':'
    s = s[m.end():]
    return _VAL_QUOTES.sub("", s)


def facts(text: str) -> tuple[bool, dict[str, str], int]:
    """has_fm, the frontmatter values and the number of sources (-1: no
    sources key). Lint's own reading, not contract.py's: one CR is stripped
    per line, any `key:` line of [A-Za-z_] sets the current key, one quote is
    stripped at each end of a value, and an inline `sources: a, b` counts its
    commas."""
    f = {"title": "", "type": "", "created": "", "updated": "", "status_as_of": "", "as_of": ""}
    ls = [ln.removesuffix("\r") for ln in text_lines(text)]
    if not ls or not _FENCE.fullmatch(ls[0]):
        return False, f, -1
    nsrc, seen, cur = 0, False, ""  # cur: the current key ("": none yet)
    for ln in ls[1:]:
        if _FENCE.fullmatch(ln):
            break
        if _KEY.match(ln):
            key = ln.split(":", 1)[0]
            cur = key
            if key in f:
                f[key] = _val(ln)
            elif key == "sources":
                v, seen = _val(ln), True
                if v not in ("", "[]"):
                    nsrc += v.count(",") + 1
        elif cur == "sources" and _SRC_ITEM.match(ln):
            nsrc += 1
    return True, f, (nsrc if seen else -1)


def missing_fields(f: Mapping[str, str], nsrc: int) -> list[str]:
    """The REQUIRED fields that facts() found no value for; of sources, no key."""
    return [k for k in REQUIRED if (nsrc == -1 if k == "sources" else not f[k])]
