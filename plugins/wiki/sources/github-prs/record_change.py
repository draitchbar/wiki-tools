"""record_change.py: what changed near a comment between two texts of a file.
Pure functions; a sibling module of record.py.

difflib without its shortcut for common lines (`autojunk`) finds the closest
differences, but takes minutes on a long file whose lines repeat, such as a
lock file. So its steps are counted: past STEPS_MAX the shortcut is tried,
whose differences are true too but may span lines that didn't change (such a
comparison is `rough`); past SHORTCUT_STEPS_MAX, or past ALL_STEPS_MAX for a
pull request's files together, the files aren't compared.
"""

from __future__ import annotations

import difflib
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import accumulate
from typing import NamedTuple

NEAR = 10  # lines from the commented ones
CHANGED_MAX = 40  # changed lines printed per thread
# Pairs of equal lines difflib looks at. 25 to 75 ns each, measured on one
# Windows laptop: at most about 4.5 s, 2 s and 45 s.
STEPS_MAX = 60_000_000
SHORTCUT_STEPS_MAX = 30_000_000
ALL_STEPS_MAX = 600_000_000

UNCHANGED = "none (file unchanged)"
CHANGED_ELSEWHERE = "none near (the file changed elsewhere)"


@dataclass(frozen=True)
class Block:
    """Changed lines: `removed` from line old_at on, `added` from new_at on;
    with none of them, the line before, as in a unified diff."""
    old_at: int
    removed: tuple[str, ...]
    new_at: int
    added: tuple[str, ...]
    size: int  # changed lines of the whole block, these included


@dataclass(frozen=True)
class Change:
    note: str  # why there are no blocks, else ""
    blocks: tuple[Block, ...] = ()
    hidden: int = 0  # changed lines near the comment, over the cap
    rough: bool = False  # the blocks may hold lines that didn't change


class Edit(NamedTuple):
    """old[old.start:old.stop] became new[new.start:new.stop], counted from 0."""
    old: range
    new: range


class Comparison(NamedTuple):
    old: list[str]
    new: list[str]
    edits: list[Edit]
    rough: bool


def _steps_before(old: list[str], new: list[str], autojunk: bool) -> list[int]:
    """[i]: what a search costs for old[:i], a step for a line and for each
    place of it in `new`; the shortcut skips a line with over 1% of them."""
    places = Counter(new)
    common = len(new) // 100 + 1 if autojunk and len(new) >= 200 else len(new)
    return list(accumulate((1 + places[line] * (places[line] <= common) for line in old), initial=0))


class BoundedMatcher(difflib.SequenceMatcher[str]):
    """Stops looking for matches, and says so in `gave_up`, before a search
    that would take it past `steps_max`."""

    def __init__(self, old: list[str], new: list[str], autojunk: bool, steps_max: int) -> None:
        super().__init__(None, old, new, autojunk=autojunk)
        self.steps_left = steps_max
        self.gave_up = False
        self._steps_before = _steps_before(old, new, autojunk)

    def find_longest_match(self, alo: int = 0, ahi: int | None = None, blo: int = 0, bhi: int | None = None) -> difflib.Match:
        end = len(self._steps_before) - 1 if ahi is None else ahi
        steps = self._steps_before[end] - self._steps_before[alo]
        self.gave_up = self.gave_up or steps > self.steps_left
        if self.gave_up:
            return difflib.Match(alo, blo, 0)
        self.steps_left -= steps
        return super().find_longest_match(alo, ahi, blo, bhi)


def file_lines(text: str) -> list[str]:
    """As GitHub numbers them: only a newline ends a line. CRLF is LF, and a
    missing last newline is no difference."""
    return text.replace("\r\n", "\n").removesuffix("\n").split("\n") if text else []


def _edits(matcher: BoundedMatcher) -> list[Edit] | None:
    codes = matcher.get_opcodes()
    return None if matcher.gave_up else [
        Edit(range(i1, i2), range(j1, j2)) for tag, i1, i2, j1, j2 in codes if tag != "equal"]


def _compare(old: list[str], new: list[str], steps_max: int) -> tuple[Comparison | None, int]:
    """The comparison, None when it would take too long, and the steps taken."""
    if old == new:
        return Comparison(old, new, [], rough=False), 0
    taken = 0
    for shortcut, its_max in ((False, STEPS_MAX), (True, SHORTCUT_STEPS_MAX)):
        if taken >= steps_max:
            break
        room = min(its_max, steps_max - taken)
        matcher = BoundedMatcher(old, new, shortcut, room)
        edits = _edits(matcher)
        taken += room - matcher.steps_left
        if edits is not None:
            return Comparison(old, new, edits, rough=shortcut), taken
    return None, taken


def compare_all(pairs: Iterable[tuple[str, str]]) -> dict[tuple[str, str], Comparison | None]:
    """Each pair of texts compared once, in the order given, which decides
    what gets the steps; None for one that would take too long."""
    found: dict[tuple[str, str], Comparison | None] = {}
    left = ALL_STEPS_MAX
    for pair in dict.fromkeys(pairs):
        found[pair], taken = _compare(file_lines(pair[0]), file_lines(pair[1]), left)
        left -= taken
    return found


def _distance(edit: Edit, lines: tuple[int, int]) -> int:
    """Lines between the edit and the commented ones, 0 when on them; an
    insertion lies between two lines."""
    return max(0, edit.old.start + 1 - lines[1], lines[0] - edit.old.stop)


def _window(lines: range, at: int, size: int) -> range:
    """`size` of the lines, around `at` where they are more."""
    start = max(lines.start, min(at - size // 2, lines.stop - size))
    return range(start, start + size)


def _excerpt(edit: Edit, lines: tuple[int, int], room: int) -> Edit:
    """The edit cut to `room` lines, both sides around the commented place."""
    removed = min(len(edit.old), max(room // 2, room - len(edit.new)))
    added = min(len(edit.new), room - removed)
    at = min(max(sum(lines) // 2 - 1, edit.old.start), edit.old.stop)
    at_new = edit.new.start + (at - edit.old.start) * len(edit.new) // max(len(edit.old), 1)
    return Edit(_window(edit.old, at, removed), _window(edit.new, at_new, added))


def _size(edits: Iterable[Edit]) -> int:
    return sum(len(e.old) + len(e.new) for e in edits)


def change_near(found: Comparison, lines: tuple[int, int], mask: Callable[[str], str]) -> Change:
    if not found.edits:
        return Change(UNCHANGED)
    near = sorted((e for e in found.edits if _distance(e, lines) <= NEAR), key=lambda e: _distance(e, lines))
    if not near:
        return Change(CHANGED_ELSEWHERE)
    shown: list[Edit] = []
    for edit in near:
        room = CHANGED_MAX - _size(shown)
        if room <= 0:
            break
        shown.append(_excerpt(edit, lines, room))

    def block(edit: Edit, whole: Edit) -> Block:
        return Block(edit.old.start + bool(edit.old), tuple(mask(found.old[i]) for i in edit.old),
                     edit.new.start + bool(edit.new), tuple(mask(found.new[i]) for i in edit.new), _size([whole]))

    return Change("", tuple(map(block, shown, near)), _size(near) - _size(shown), found.rough)
