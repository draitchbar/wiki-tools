"""filelib.py: reading a file and doing something with what it holds, in
one call, for the plugin's scripts. Imports nothing of the plugin, so the
session-start hook can use it without the heavier shared modules."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

T = TypeVar("T")


def with_file(path: str, use: Callable[[bytes], T]) -> T:
    """use(the file's bytes), called once the file is closed. What a file
    that can't be read means is the caller's: OSError passes through, and
    so does what use raises."""
    with open(path, "rb") as fh:
        data = fh.read()
    return use(data)
