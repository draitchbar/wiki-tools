"""synclog.py: the `last_checked_<key>: <value>` lines of raw/sync-log.md."""

from __future__ import annotations

import re

_LINE = re.compile(r"last_checked_([^:]*):(.*)")
_KEY = re.compile(r"[A-Za-z0-9_-]+", re.ASCII)
_SPACE = re.compile(r"[ \t\n\v\f\r]")


def last_checked(text: str) -> list[tuple[str, str]]:
    """(key, value without spaces) of each line, in order, a repeated key and
    a last line without a newline included."""
    return [(key, value) for key, value in _lines(text) if _KEY.fullmatch(key)]


def invalid_keys(text: str) -> list[str]:
    """What stands for the key in the lines last_checked leaves out."""
    return [key for key, _ in _lines(text) if not _KEY.fullmatch(key)]


def _lines(text: str) -> list[tuple[str, str]]:
    found = filter(None, map(_LINE.match, text.split("\n")))
    return [(m.group(1), _SPACE.sub("", m.group(2))) for m in found]
