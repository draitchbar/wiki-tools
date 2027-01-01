"""ontology/graph_model.py and its view: where the drawing of a data model has
its boxes, arrows and labels, and the SVG and texts made of it, on models
alone. The command and its files: test_ontology_graph.py."""

import dataclasses
import re
import xml.etree.ElementTree as ET
from itertools import combinations, pairwise

import pytest
from wikiplugin.ontology import graph_model as graph
from wikiplugin.ontology import graph_view as view
from wikiplugin.ontology import ontology

from conftest import PLUGIN, TESTS

SVG = "{http://www.w3.org/2000/svg}"
EXAMPLE = ontology.parse((PLUGIN / "skills/init/data-model.md").read_text(encoding="utf-8"))
WIKI = ontology.parse((TESTS / "ontology-wiki/ontology.md").read_text(encoding="utf-8"))
RELATIONS = ("decided_by", "about", "works_for", "part_of", "responsible_organisation", "depends_on", "paid_by",
             "located_in", "reported_to")
FIELDS = ("role", "status_text", "held_on", "amount_including_vat", "note", "place", "start", "finish")


def model(types, relations=None, **parts):
    """types: name -> (required, optional); relations: name -> its targets."""
    to = {"supersedes": "same", **(relations or {})}
    listed = [n for names in types.values() for group in names for n in group]
    return ontology.validate({
        "format": 1, "version": 1, "cqs": [], "deprecated": {},
        "fields": {n: {"kind": "text"} for n in dict.fromkeys(listed) if n not in to},
        "relations": {n: {"def": "d", "to": t, "inverse": "superseded_by" if n == "supersedes" else f"{n}_inverse"}
                      for n, t in to.items()},
        "types": {n: {"def": "d", "folder": f"{n}s", "required": list(required), "optional": list(optional)}
                  for n, (required, optional) in types.items()}, **parts})


def dense(count):
    """A model of that many types: several relations on each, several targets
    and loops, names and boxes of every size."""
    names = ["kind-" + "abcdefghijklmno"[i] + "-long-name" * (i % 3) for i in range(count)]
    relations = {r: list(dict.fromkeys(names[(i * a + b) % count] for a, b in ((4, 0), (7, 3), (5, 1))[:2 + (i % 3 == 0)]))
                 for i, r in enumerate(RELATIONS)}

    def lists(i):
        listed = [RELATIONS[(i + 4 * j) % len(RELATIONS)] for j in range(1 + i % 4)]
        return ((*FIELDS[i % 3:i % 3 + i % 5], *listed[:1]),
                (*FIELDS[7:7 + i % 2], *listed[1:], *(["supersedes"] if i % 2 else [])))

    return model({n: lists(i) for i, n in enumerate(names)}, relations)


def everything(count):
    """Every type lists every relation, each to every type."""
    names = ["t" + "abcdefghijklmno"[i] for i in range(count)]
    return model(dict.fromkeys(names, (RELATIONS[:4], (*RELATIONS[4:6], "supersedes"))), dict.fromkeys(RELATIONS, names))


MODELS = [pytest.param(WIKI, id="wiki"), pytest.param(EXAMPLE, id="example"),
          *(pytest.param(dense(n), id=f"dense-{n}") for n in range(1, 16)),
          pytest.param(everything(1), id="everything-1"), pytest.param(everything(15), id="everything-15")]


@pytest.fixture(scope="module", params=MODELS)
def drawn(request):
    return request.param, graph.draw(request.param)


# --- rectangles: (left, top, right, bottom) ---------------------------------------

def box_area(b):
    return b.x, b.y, b.x + b.width, b.y + b.height


def label_area(arrow):
    x, y = arrow.label
    return x, y - graph.FONT, x + graph.text_width(arrow.relation), y + 4


def stretches(arrow):
    """The parts of the arrow's lines, each once."""
    found = dict.fromkeys(tuple(sorted(s)) for line in arrow.lines for s in pairwise(line))
    return [(*start, *end) for start, end in found]


def overlap(a, b):
    """Whether two areas share more than an edge; a line is an area without width."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def share_a_stretch(a, b):
    """Whether two lines run on top of each other, or meet end to end."""
    upright = a[0] == a[2] == b[0] == b[2] and a[1] <= b[3] and b[1] <= a[3]
    level = a[1] == a[3] == b[1] == b[3] and a[0] <= b[2] and b[0] <= a[2]
    return upright or level


# --- the layout -------------------------------------------------------------------

@pytest.mark.checks("ontology-graph/no-overlap")
def test_no_overlap(drawn):
    _, d = drawn
    covered = [*map(box_area, d.boxes), *map(label_area, d.arrows)]
    assert [(a, b) for a, b in combinations(covered, 2) if overlap(a, b)] == []
    assert [(s, c) for a in d.arrows for s in stretches(a) for c in covered if overlap(s, c)] == []


@pytest.mark.checks("ontology-graph/own-ways")
def test_no_shared_stretch(drawn):
    _, d = drawn
    ways = [stretches(a) for a in d.arrows]
    assert [(s, t) for a, b in combinations(ways, 2) for s in a for t in b if share_a_stretch(s, t)] == []
    assert all(x1 == x2 or y1 == y2 for way in ways for x1, y1, x2, y2 in way)


@pytest.mark.checks("ontology-graph/ends-on-boxes")
def test_ends(drawn):
    """Each arrow starts on its source's right side and ends inside the top of
    each target, coming from above."""
    _, d = drawn
    boxes = {b.name: box_area(b) for b in d.boxes}
    for a in d.arrows:
        _, top, right, bottom = boxes[a.source]
        assert {line[0] for line in a.lines} == {a.lines[0][0]}
        assert a.lines[0][0][0] == right and top < a.lines[0][0][1] < bottom
        for target, line in zip(a.targets, a.lines, strict=True):
            (x, y), (left, top, right, _) = line[-1], boxes[target]
            assert left < x < right and y == top and line[-2][0] == x and line[-2][1] < y


@pytest.mark.checks("ontology-graph/inside")
def test_inside(drawn):
    _, d = drawn
    areas = [*map(box_area, d.boxes), *map(label_area, d.arrows), *(s for a in d.arrows for s in stretches(a))]
    assert all(0 < left and graph.TOP <= top and right < d.width and bottom < d.height
               for left, top, right, bottom in areas)


@pytest.mark.checks("ontology-graph/text-fits")
def test_text_fits(drawn):
    _, d = drawn
    for b in d.boxes:
        room = b.width - 2 * graph.PAD
        assert graph.text_width(b.name, graph.NAME_FONT) <= room
        assert graph.text_width(b.folder, graph.FOLDER_FONT) <= room
        assert all(graph.text_width(f) <= room for f in b.fields)
        assert graph.HEAD + graph.ROW * len(b.fields) < b.height


@pytest.mark.checks("ontology-graph/complete")
def test_complete(drawn):
    """A box per type with its fields, an arrow per relation a type lists, to
    each of its targets."""
    m, d = drawn
    assert [(b.name, b.folder) for b in d.boxes] == [(t.name, f"wiki/{t.folder}/") for t in m.types.values()]
    assert [b.fields for b in d.boxes] == [
        tuple(("● " if n in t.required else "○ ") + n for n in t.names if n in m.fields) for t in m.types.values()]
    assert [(a.source, a.relation, a.targets, a.is_required) for a in d.arrows] == [
        (t.name, n, m.targets(n, t.name), n in t.required) for t in m.types.values() for n in t.names if n in m.relations]


@pytest.mark.checks("ontology-graph/no-relations")
def test_no_relations():
    d = graph.draw(model({"person": (["role"], []), "topic": ([], [])}))
    assert (len(d.boxes), d.arrows) == (2, ())


@pytest.mark.checks("ontology-graph/loop")
def test_loop():
    """`supersedes` goes round to the box that lists it, on each that does."""
    d = graph.draw(model({"offer": ([], ["supersedes"]), "plan": (["supersedes"], []), "topic": ([], [])}))
    assert [(a.source, a.targets) for a in d.arrows] == [("offer", ("offer",)), ("plan", ("plan",))]


# Nine types: three rows of three, `e` in the middle.
@pytest.mark.parametrize("source,targets,forks", [
    pytest.param("e", ["e"], 0, id="ontology-graph/fork-loop"),
    pytest.param("e", ["h"], 0, id="ontology-graph/fork-one-target"),
    pytest.param("e", ["b", "h"], 1, id="ontology-graph/fork-above-and-below"),
    pytest.param("e", ["d", "f"], 1, id="ontology-graph/fork-left-and-right"),
    pytest.param("e", ["a", "c"], 1, id="ontology-graph/fork-end-splits-above"),
    pytest.param("e", ["g", "i"], 1, id="ontology-graph/fork-end-splits-below"),
    pytest.param("e", ["a", "b"], 1, id="ontology-graph/fork-both-left"),
    pytest.param("d", ["h", "i"], 1, id="ontology-graph/fork-both-right"),
    pytest.param("e", ["a", "c", "g", "i"], 3, id="ontology-graph/fork-corners"),
    pytest.param("e", list("abcdefghi"), 7, id="ontology-graph/fork-everywhere"),
])
def test_forks(source, targets, forks):
    """A line to n targets parts n - 1 times, twice at a corner it leaves four
    ways; each place has one dot, where it leaves in three directions or more."""
    d = graph.draw(model({n: ([], ["about"] if n == source else []) for n in "abcdefghi"}, {"about": targets}))
    [arrow] = d.arrows
    assert len(arrow.forks) == len(set(arrow.forks)) == forks
    assert set(arrow.forks) == {p for p in points(arrow) if ways_from(p, arrow) > 2}
    assert dots(parsed(d)) == list(arrow.forks)


def points(arrow):
    return {p for line in arrow.lines for p in line}


def ways_from(point, arrow):
    """In how many of the four directions the arrow goes on from the point."""
    x, y = point
    return sum(any(left <= x + dx / 2 <= right and top <= y + dy / 2 <= bottom
                   for left, top, right, bottom in stretches(arrow)) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))


@pytest.mark.checks("ontology-graph/text-width")
def test_text_width():
    """At least the advance of a monospaced font, 0.6 em, and an em for a wide character."""
    assert graph.text_width("a" * 100, 10) >= 600 and graph.text_width("会" * 100, 10) >= 1000


# --- the SVG ----------------------------------------------------------------------

def parsed(drawing, title="Ontology v1"):
    return ET.fromstring(view.svg(drawing, title))


def dots(svg):
    return [(int(c.get("cx")), int(c.get("cy"))) for c in svg.iter(SVG + "circle")]


def texts(svg):
    return [t.text for t in svg.iter(SVG + "text")]


@pytest.mark.checks("ontology-graph/svg")
def test_svg(drawn):
    m, d = drawn
    text = view.svg(d, "Ontology v7, draft")
    svg = ET.fromstring(text)
    assert (svg.tag, svg.get("height")) == (SVG + "svg", str(d.height)) and int(svg.get("width")) >= d.width
    assert texts(svg) == ["Ontology v7, draft", view.LEGEND, *(a.relation for a in d.arrows),
                          *(t for b in d.boxes for t in (b.name, b.folder, *b.fields))]
    assert [t.text for t in svg.iter(SVG + "title")] == [
        f"{a.source} {a.relation}: {', '.join(a.targets)}" for a in d.arrows]
    assert dots(svg) == [p for a in d.arrows for p in a.forks]
    assert text == view.svg(graph.draw(m), "Ontology v7, draft") and text.endswith("</svg>\n") and "\r" not in text


@pytest.mark.checks("ontology-graph/self-contained")
def test_self_contained(drawn):
    text = view.svg(drawn[1], "Ontology v1")
    assert not re.search(r"<script|href|url\(|@import|<!|<\?|\bon[a-z]+=", text)
    assert re.findall(r"https?://[^\"]*", text) == ["http://www.w3.org/2000/svg"]


@pytest.mark.checks("ontology-graph/text-inside-canvas")
@pytest.mark.parametrize("title", ["Ontology v1", "Ontology v" + "9" * 90], ids=["legend-widest", "title-widest"])
def test_texts_inside(drawn, title):
    """The title and legend too, also over a drawing narrower than they are."""
    svg = parsed(drawn[1], title)
    assert all(int(t.get("x")) + int(t.get("textLength")) < int(svg.get("width")) for t in svg.iter(SVG + "text"))


@pytest.mark.checks("ontology-graph/required-optional")
def test_required_and_optional():
    svg = parsed(graph.draw(model({"offer": (["status", "about"], ["note", "supersedes"])}, {"about": ["offer"]})))
    dashes = {g.find(SVG + "title").text: g.find(SVG + "path").get("stroke-dasharray") for g in svg.iter(SVG + "g")}
    assert dashes == {"offer about: offer": None, "offer supersedes: offer": "6 3"}
    assert {"● status", "○ note"} < set(texts(svg))
    assert all(mark in view.LEGEND for mark in ("● required field", "○ optional field", "required relation", "optional relation"))


@pytest.mark.checks("ontology-graph/colours")
def test_colours():
    """One per relation, whichever type lists it; used again when they run out."""
    names = [f"r{'abcdefghi'[i]}" for i in range(len(view.COLOURS) + 1)]
    svg = parsed(graph.draw(model({"a": (names, []), "b": (names, [])}, dict.fromkeys(names, ["a"]))))
    strokes = [g.find(SVG + "path").get("stroke") for g in svg.iter(SVG + "g")]
    assert strokes == [*view.COLOURS, view.COLOURS[0]] * 2


@pytest.mark.checks("ontology-graph/escaping")
def test_escaping():
    """What a folder may hold, and `<`, `>` and `"`, which it may not today."""
    d = graph.draw(model({"offer": ([], [])}))
    box = dataclasses.replace(d.boxes[0], folder='wiki/a & b\ufffe\uffff <i> "ø" 会/')
    assert texts(parsed(dataclasses.replace(d, boxes=(box,))))[3] == 'wiki/a & b\ufffd\ufffd <i> "ø" 会/'


@pytest.mark.checks("ontology-graph/left-out")
def test_left_out():
    text = view.svg(graph.draw(WIKI), "Ontology v3")
    assert "meeting_note" in WIKI.deprecated and "meeting_note" not in text
    assert all(q.id not in text and q.text not in text for q in WIKI.cqs)


# --- what the command prints --------------------------------------------------------

@pytest.mark.checks("ontology-graph/summary")
def test_summary():
    m = model({"offer": ([], ["about"])}, {"about": ["offer"], "works_for": ["offer"]})
    assert view.summary(m, "/x/draft.md") == "Ontology v1 drawn from /x/draft.md: 1 type, 1 relation."
    assert view.not_drawn(m) == "Not drawn, no type lists it: supersedes, works_for."
    assert view.summary(WIKI, "ontology.md") == "Ontology v3 drawn from ontology.md: 6 types, 5 relations."
    assert view.not_drawn(WIKI) == ""
