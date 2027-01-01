"""ontology/graph_model.py: where each box, arrow and label of the data model's
drawing goes, as pure functions.

The boxes stand in a grid, in the model's order. An arrow leaves the right side
of its box at a row of its own, under its label, runs along a track of its own
in the lane right of that column, then along a track of its own in the gap
above the target's row, and enters the target from above at a place of its own.
A relation of a box to its own type takes the same way round. Lanes and gaps
hold no box, and the strip of a lane that holds labels no track, so nothing
drawn can cover a box or a label, whatever the model.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass
from itertools import accumulate, pairwise
from types import MappingProxyType

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from wikiplugin.ontology.ontology import Ontology

    Point = tuple[int, int]
    Line = tuple[Point, ...]

FONT = 13
NAME_FONT = FONT + 2
FOLDER_FONT = FONT - 1
ROW = 20  # a line of text in a box, and between two arrows leaving it
HEAD = 46  # a box's name and folder
PAD = 10
TRACK = 10  # between two lines side by side
ENTRY = 14  # between two arrows into one box
TIP = 20  # from the lowest track of a gap to the boxes below it
MARGIN = 24
TOP = 74  # the title and the legend
MIN_TEXT = 100
MAX_COLUMNS = 4
REQUIRED, OPTIONAL = "● ", "○ "


@dataclass(frozen=True)
class Box:
    name: str
    folder: str
    fields: tuple[str, ...]  # with their mark
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Arrow:
    """One relation of one type, to all its targets."""
    source: str
    relation: str
    targets: tuple[str, ...]
    is_required: bool
    label: Point  # the left end of its baseline
    lines: tuple[Line, ...]  # one per target, from the source's side to the target's top
    forks: tuple[Point, ...]  # where its lines part


@dataclass(frozen=True)
class Drawing:
    width: int
    height: int
    boxes: tuple[Box, ...]
    arrows: tuple[Arrow, ...]


@dataclass(frozen=True)
class _Link:
    source: str
    relation: str
    targets: tuple[str, ...]
    is_required: bool
    port: int  # its row on the source


@dataclass(frozen=True)
class _Grid:
    """The cell of each type."""
    cells: Mapping[str, Point]  # (row, column)
    columns: int

    def row(self, name: str) -> int:
        return self.cells[name][0]

    def column(self, name: str) -> int:
        return self.cells[name][1]


@dataclass(frozen=True)
class _Ways:
    """What each link has to itself in every lane, gap and box top it passes."""
    tracks: Mapping[_Link, int]  # in the lane right of its source, 0 the nearest
    levels: Mapping[tuple[_Link, int], int]  # in the gap above a row, 0 the lowest
    entries: Mapping[tuple[_Link, str], int]  # on a target's top, from the left

    def arriving(self, name: str) -> int:
        return sum(target == name for _, target in self.entries)


def text_width(text: str, size: int = FONT) -> int:
    """No less than the text takes in a monospaced font."""
    ems = sum(1.1 if unicodedata.east_asian_width(c) in "WF" else 0.62 for c in text)
    return int(ems * size) + 1


# --- which way each arrow goes ---------------------------------------------------

def _grid(names: Sequence[str]) -> _Grid:
    columns = next((c for c in range(1, MAX_COLUMNS) if c * c >= len(names)), MAX_COLUMNS)
    return _Grid(MappingProxyType({n: divmod(i, columns) for i, n in enumerate(names)}), columns)


def _links(model: Ontology) -> tuple[_Link, ...]:
    return tuple(_Link(t.name, r, model.targets(r, t.name), r in t.required, port)
                 for t in model.types.values()
                 for port, r in enumerate(n for n in t.names if n in model.relations))


def _lane_order(grid: _Grid, link: _Link) -> tuple[int, int, int]:
    """Short ways inside; of two that turn the same way, the one that would
    otherwise cross the other."""
    here = grid.row(link.source)
    rows = [grid.row(t) for t in link.targets]
    is_up = max(rows) <= here
    return max(here + 1, *rows) - min(here, *rows), not is_up, link.port if is_up else -link.port


def _tracks(grid: _Grid, links: Sequence[_Link]) -> dict[_Link, int]:
    lanes = ([k for k in links if grid.column(k.source) == c] for c in range(grid.columns))
    return {k: i for lane in lanes for i, k in enumerate(sorted(lane, key=lambda k: _lane_order(grid, k)))}


def _reach(grid: _Grid, link: _Link, row: int) -> int:
    """How many columns the link passes in the gap above the row."""
    here = grid.column(link.source)
    return max(abs(grid.column(t) - here) for t in link.targets if grid.row(t) == row)


def _levels(grid: _Grid, links: Sequence[_Link]) -> dict[tuple[_Link, int], int]:
    rows = dict.fromkeys(row for row, _ in grid.cells.values())
    gaps = ((r, [k for k in links if any(grid.row(t) == r for t in k.targets)]) for r in rows)
    return {(k, r): i for r, gap in gaps for i, k in enumerate(sorted(gap, key=lambda k: _reach(grid, k, r)))}


def _entries(grid: _Grid, links: Sequence[_Link], tracks: Mapping[_Link, int]) -> dict[tuple[_Link, str], int]:
    """In the order the arrows come from."""
    into = {t: [k for k in links if t in k.targets] for t in grid.cells}
    return {(k, t): i for t, arriving in into.items()
            for i, k in enumerate(sorted(arriving, key=lambda k: (grid.column(k.source), tracks[k])))}


def _ways(grid: _Grid, links: Sequence[_Link]) -> _Ways:
    tracks = _tracks(grid, links)
    return _Ways(MappingProxyType(tracks), MappingProxyType(_levels(grid, links)),
                 MappingProxyType(_entries(grid, links, tracks)))


# --- where that is ---------------------------------------------------------------

def _label_strips(grid: _Grid, links: Sequence[_Link]) -> list[int]:
    """The width of each lane's strip of labels, before its tracks."""
    return [max((text_width(k.relation) + PAD for k in links if grid.column(k.source) == c), default=0)
            for c in range(grid.columns)]


def _starts(first: int, sizes: Iterable[tuple[int, int]]) -> list[int]:
    """Where each column or row starts, given (the room before it, its size)."""
    edges = list(accumulate((n for size in sizes for n in size), initial=first))
    return edges[1::2]


def _boxes(model: Ontology, grid: _Grid, ways: _Ways, strips: Sequence[int]) -> tuple[int, dict[str, Box]]:
    """(the drawing's width, the box of each type)."""
    folders = {t.name: f"wiki/{t.folder}/" for t in model.types.values()}
    fields = {t.name: tuple((REQUIRED if n in t.required else OPTIONAL) + n for n in t.names if n in model.fields)
              for t in model.types.values()}
    leaving = Counter(k.source for k in ways.tracks)

    def width(name: str) -> int:
        texts = (text_width(name, NAME_FONT), text_width(folders[name], FOLDER_FONT), *map(text_width, fields[name]))
        return max(MIN_TEXT, ways.arriving(name) * ENTRY, *texts) + 2 * PAD

    def height(name: str) -> int:
        return HEAD + ROW * max(len(fields[name]), leaving[name]) + PAD

    in_lane = Counter(grid.column(k.source) for k in ways.tracks)
    in_gap = Counter(row for _, row in ways.levels)
    lanes = [strip + in_lane[c] * TRACK + 2 * PAD for c, strip in enumerate(strips)]
    widths = [max(width(n) for n in grid.cells if grid.column(n) == c) for c in range(grid.columns)]
    rows = dict.fromkeys(map(grid.row, grid.cells))
    heights = [max(height(n) for n in grid.cells if grid.row(n) == r) for r in rows]
    xs = _starts(MARGIN, zip([0, *lanes[:-1]], widths, strict=True))
    ys = _starts(TOP, zip((in_gap[r] * TRACK + TIP + PAD for r in rows), heights, strict=True))
    return xs[-1] + widths[-1] + lanes[-1] + MARGIN, {
        n: Box(n, folders[n], fields[n], xs[column], ys[row], widths[column], height(n))
        for n, (row, column) in grid.cells.items()}


def _is_on(point: Point, start: Point, end: Point) -> bool:
    """Whether the point is on the level or upright stretch from start to end."""
    is_in_line = point[0] == start[0] == end[0] or point[1] == start[1] == end[1]
    return is_in_line and min(start, end) <= point <= max(start, end)


def _direction(start: Point, end: Point) -> Point:
    """One step from start towards end, on each axis."""
    return (end[0] > start[0]) - (end[0] < start[0]), (end[1] > start[1]) - (end[1] < start[1])


def _forks(lines: Sequence[Line]) -> tuple[Point, ...]:
    """The corners that the lines leave in three directions or more."""
    stretches = tuple(dict.fromkeys(stretch for line in lines for stretch in pairwise(line)))
    corners = dict.fromkeys(corner for line in lines for corner in line)
    return tuple(c for c in corners if len({_direction(c, end) for stretch in stretches if _is_on(c, *stretch)
                                            for end in stretch if end != c}) > 2)


def _arrow(link: _Link, boxes: Mapping[str, Box], grid: _Grid, ways: _Ways, strips: Sequence[int]) -> Arrow:
    source = boxes[link.source]
    right = source.x + source.width
    y = source.y + HEAD + ROW * link.port + ROW // 2 + 4
    track = right + strips[grid.column(link.source)] + PAD + ways.tracks[link] * TRACK

    def line(target: str) -> Line:
        box = boxes[target]
        level = box.y - TIP - ways.levels[link, grid.row(target)] * TRACK
        x = box.x + (box.width - (ways.arriving(target) - 1) * ENTRY) // 2 + ways.entries[link, target] * ENTRY
        return (right, y), (track, y), (track, level), (x, level), (x, box.y)

    lines = tuple(map(line, link.targets))
    return Arrow(link.source, link.relation, link.targets, link.is_required, (right + PAD, y - 5), lines, _forks(lines))


def draw(model: Ontology) -> Drawing:
    links, grid = _links(model), _grid(tuple(model.types))
    ways, strips = _ways(grid, links), _label_strips(grid, links)
    width, boxes = _boxes(model, grid, ways, strips)
    return Drawing(width, max(b.y + b.height for b in boxes.values()) + MARGIN, tuple(boxes.values()),
                   tuple(_arrow(k, boxes, grid, ways, strips) for k in links))
