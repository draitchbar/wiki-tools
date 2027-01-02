"""ontology/graph_view.py: the data model's drawing as an SVG file, and what
`ontology graph` prints about it, as pure functions.

The file needs nothing else: no script, font, style sheet or address. Every
text has the width the layout gave it, so another font can't make it longer.
"""

from __future__ import annotations

from wikiplugin.ontology.graph_model import (
    FOLDER_FONT,
    FONT,
    HEAD,
    MARGIN,
    NAME_FONT,
    OPTIONAL,
    PAD,
    REQUIRED,
    ROW,
    text_width,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from wikiplugin.ontology.graph_model import Arrow, Box, Drawing
    from wikiplugin.ontology.ontology import Ontology

INK, QUIET = "#1c1e21", "#50545c"
COLOURS = ("#1f5fa8", "#b3261e", "#1b7a3d", "#8a4b08", "#6b3fa0", "#0b7285", "#a61e6b", "#50545c")
LEGEND = f"{REQUIRED}required field  {OPTIONAL}optional field  ── required relation  ╌╌ optional relation"
TITLE_FONT, LEGEND_FONT = 18, 12
STYLE = ("text{font-family:ui-monospace,Menlo,Consolas,'DejaVu Sans Mono',monospace;white-space:pre}"
         ".line{fill:none;stroke-width:1.5}.arrow:hover .line{stroke-width:3.5}")
# XML has no way to write U+FFFE and U+FFFF, which a folder's name may hold.
_ESCAPES = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "\ufffe": "\ufffd", "\uffff": "\ufffd"})


def _escaped(text: str) -> str:
    return text.translate(_ESCAPES)


def _text_element(at: tuple[int, int], text: str, size: int = FONT, fill: str = INK, weight: str = "normal") -> str:
    return (f'<text x="{at[0]}" y="{at[1]}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'textLength="{text_width(text, size)}" lengthAdjust="spacingAndGlyphs">{_escaped(text)}</text>')


def _box(box: Box) -> str:
    x = box.x + PAD
    return "\n".join([
        f'<rect x="{box.x}" y="{box.y}" width="{box.width}" height="{box.height}" rx="4" fill="#f6f7f9" stroke="#3b3f46"/>',
        _text_element((x, box.y + 19), box.name, NAME_FONT, weight="bold"),
        _text_element((x, box.y + 36), box.folder, FOLDER_FONT, QUIET),
        f'<path d="M{box.x} {box.y + HEAD}h{box.width}" stroke="#b9bdc5"/>',
        *(_text_element((x, box.y + HEAD + ROW * i + 16), field) for i, field in enumerate(box.fields))])


def _arrow(arrow: Arrow, colour: str) -> str:
    dashes = "" if arrow.is_required else ' stroke-dasharray="6 3"'
    lines = "".join("M" + "L".join(f"{x} {y}" for x, y in line) for line in arrow.lines)
    tips = "".join(f"M{x} {y}l-4.5 -9h9z" for x, y in (line[-1] for line in arrow.lines))
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="3" fill="{colour}"/>' for x, y in arrow.forks)
    title = _escaped(f"{arrow.source} {arrow.relation}: {', '.join(arrow.targets)}")
    return (f'<g class="arrow"><title>{title}</title><path class="line" d="{lines}" stroke="{colour}"{dashes}/>'
            f'<path d="{tips}" fill="{colour}"/>{dots}{_text_element(arrow.label, arrow.relation, fill=colour)}</g>')


def svg(drawing: Drawing, title: str) -> str:
    relations = tuple(dict.fromkeys(a.relation for a in drawing.arrows))
    colours = {r: COLOURS[i % len(COLOURS)] for i, r in enumerate(relations)}
    width = 2 * MARGIN + max(drawing.width - 2 * MARGIN, text_width(LEGEND, LEGEND_FONT), text_width(title, TITLE_FONT))
    size = f'width="{width}" height="{drawing.height}"'
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} viewBox="0 0 {width} {drawing.height}">',
        f"<style>{STYLE}</style>",
        f'<rect {size} fill="#fff"/>',
        _text_element((MARGIN, 34), title, TITLE_FONT),
        _text_element((MARGIN, 56), LEGEND, LEGEND_FONT, QUIET),
        *(_arrow(a, colours[a.relation]) for a in drawing.arrows),
        *map(_box, drawing.boxes),
        "</svg>", ""])


def _counted(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def summary(model: Ontology, source: str) -> str:
    """What was drawn from the file source, in one line."""
    drawn = sum(bool(model.domain(r)) for r in model.relations)
    return (f"Ontology v{model.version} drawn from {source}: {_counted(len(model.types), 'type')}, "
            f"{_counted(drawn, 'relation')}.")


def not_drawn(model: Ontology) -> str:
    """The relations without an arrow, "" when there are none."""
    unlisted = [r for r in model.relations if not model.domain(r)]
    return f"Not drawn, no type lists it: {', '.join(unlisted)}." if unlisted else ""
