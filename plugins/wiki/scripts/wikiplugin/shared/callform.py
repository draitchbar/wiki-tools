"""callform.py: which plugin roots the call form (docs/dev/guard-internals.md)
can carry, for the session header and the commands that print a call."""

from __future__ import annotations

import unicodedata

# Quote marks PowerShell reads as quotes besides ' (the call form's own
# list: U+2018-U+201F, U+00AB, U+00BB); a root holding one can't be quoted.
TYPO_QUOTES = frozenset("‘’‚‛“”„‟«»")  # noqa: RUF001  # the marks themselves


def unquotable(root: str) -> bool:
    """True when no call can name root in '...': it holds a ', a typographic
    quote mark or a control character (Unicode Cc)."""
    return any(c == "'" or c in TYPO_QUOTES or unicodedata.category(c) == "Cc" for c in root)
