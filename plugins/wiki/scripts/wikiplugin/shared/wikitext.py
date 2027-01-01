"""wikitext.py: the links in a page's text, for lint, query, the ontology and
save's merge rules (lint.py's docstring says when two links are the same)."""

from __future__ import annotations

import re

from wikiplugin.guard.hookjson import lower

_SP = " \t\n\v\f\r"  # [[:space:]] as awk and sed take it here
_LINK = re.compile(r"\[\[[^\]\n]+\]\]")
_LINK_CUT = re.compile(r"[|#].*", re.DOTALL)
_DIR_CUT = re.compile(r".*/", re.DOTALL)


def links_of(text: str) -> list[str]:
    """The link targets of a page, in order (duplicates kept)."""
    res: list[str] = []
    for ln in text.split("\n"):
        for m in _LINK.finditer(ln):
            t = _LINK_CUT.sub("", m.group(0)[2:-2], count=1)
            t = _DIR_CUT.sub("", t, count=1).strip(_SP)
            t = lower(t)
            if t:
                res.append(t)
    return res
