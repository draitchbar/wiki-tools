"""ontology_graph.py: draws a wiki's data model as an SVG file, for a browser.

  {wiki} ontology graph [--draft]

It draws the wiki's `ontology.md` as `graph.svg` or, with `--draft`, the
proposed one in `draft.md` as `draft.svg`, all in the wiki's cache folder
`_ontology`: nothing in the wiki is written, so a user can see a model before
agreeing to it. ontology_graph_model.py places the boxes and arrows,
ontology_graph_view.py writes them.

Exit 0, also without an ontology.md; 1 without a draft, for a malformed file
or a picture that can't be written; 2 for bad usage.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# -I leaves this folder off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ontology
import ontology_graph_model
import ontology_graph_view
import sourcelib
from sourcelib import Die

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Sequence

    from ontology import Ontology

FOLDER = "_ontology"  # no source instance's key starts with "_"
DRAFT = "--draft"


def _draft(path: str) -> Ontology:
    try:
        model = ontology.read(sourcelib.native(path))
    except ontology.OntologyError as e:
        raise Die(e.listed(path)) from None
    if model is None:
        raise Die(f"no draft to draw; write the whole proposed {ontology.FILE} to {path} first.")
    return model


def _write(path: str, svg: str) -> None:
    file = sourcelib.native(path)
    try:
        os.makedirs(os.path.dirname(file), exist_ok=True)
        sourcelib.replace_file(file, svg.encode("utf-8"), ".ontology-graph-")
    except OSError as e:
        raise Die(f"can't write {path}: {e.strerror}") from None


def op_graph(root: str, args: Sequence[str]) -> int:
    if args not in ([], [DRAFT]):
        sourcelib.err(ontology.USAGE)
        return 2
    folder = sourcelib.cache_dir(root, FOLDER)
    source, picture, suffix = ((f"{folder}/draft.md", f"{folder}/draft.svg", ", draft") if args
                               else (ontology.FILE, f"{folder}/graph.svg", ""))
    model = _draft(source) if args else ontology.load(root)
    if model is None:
        sourcelib.out(f"ontology: no {ontology.FILE}; nothing to draw.")
        return 0
    _write(picture, ontology_graph_view.svg(ontology_graph_model.draw(model), f"Ontology v{model.version}{suffix}"))
    sourcelib.out(f"{ontology_graph_view.summary(model, source)}\n{picture}")
    # Not through out(), which would put Git Bash's spelling of the path into the URL.
    sys.stdout.buffer.write(Path(sourcelib.native(picture)).as_uri().encode("ascii") + b"\n")
    if unlisted := ontology_graph_view.not_drawn(model):
        sourcelib.out(unlisted)
    return 0
