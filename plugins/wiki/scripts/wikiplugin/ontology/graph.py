"""ontology/graph.py: draws a wiki's data model as an SVG file, for a browser.

  {wiki} ontology graph [--draft]

It draws the wiki's `ontology.md` or, with `--draft`, the proposed one in
`_ontology/draft.md` in the wiki's cache folder, so a user can see a model
before agreeing to it. The picture, `graph.svg` or `draft.svg`, goes to
`wiki-ontology` in the wiki's git folder: git never lists or commits it, and
a browser installed as a snap can open it, unlike one in `~/.cache`.
ontology/graph_model.py places the boxes and arrows, ontology/graph_view.py
writes them. With `--draft` it also notes the questions whose filter may miss
pages (ontology/filters.py), which stops nothing.

Exit 0, also without an ontology.md; 1 without a draft, for a malformed file,
a picture that can't be written or a git that fails; 2 for bad usage.
"""

from __future__ import annotations

import os
from pathlib import Path

from wikiplugin.ontology import filters as ontology_filters
from wikiplugin.ontology import graph_model as ontology_graph_model
from wikiplugin.ontology import graph_view as ontology_graph_view
from wikiplugin.ontology import ontology
from wikiplugin.shared import sourcelib
from wikiplugin.shared.sourcelib import Die

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Sequence

    from wikiplugin.ontology.ontology import Ontology

DRAFTS = "_ontology"  # in the cache; no source instance's key starts with "_"
PICTURES = "wiki-ontology"  # in the git folder
DRAFT = "--draft"


def _draft(path: str) -> Ontology:
    try:
        model = ontology.read(sourcelib.native(path))
    except ontology.OntologyError as e:
        raise Die(e.listed(path)) from None
    if model is None:
        raise Die(f"no draft to draw; write the whole proposed {ontology.FILE} to {path} first.")
    return model


def _pictures(root: str) -> str:
    folder = sourcelib.git_out(root, "rev-parse", "--absolute-git-dir")
    if not folder:
        raise Die("can't draw: `git rev-parse --absolute-git-dir` failed, so there is no folder for the picture.")
    return f"{folder}/{PICTURES}"


def _write(path: str, svg: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        sourcelib.replace_file(path, svg.encode("utf-8"), ".ontology-graph-")
    except OSError as e:
        raise Die(f"can't write {path}: {e.strerror}") from None


def op_graph(root: str, args: Sequence[str]) -> int:
    if args not in ([], [DRAFT]):
        sourcelib.err(ontology.USAGE)
        return 2
    source, name, suffix = ((f"{sourcelib.cache_dir(root, DRAFTS)}/draft.md", "draft.svg", ", draft") if args
                            else (ontology.FILE, "graph.svg", ""))
    model = _draft(source) if args else ontology.load(root)
    if model is None:
        sourcelib.out(f"ontology: no {ontology.FILE}; nothing to draw.")
        return 0
    picture = f"{_pictures(root)}/{name}"
    _write(picture, ontology_graph_view.svg(ontology_graph_model.draw(model), f"Ontology v{model.version}{suffix}"))
    sourcelib.out(f"{ontology_graph_view.summary(model, source)}\n{picture}\n{Path(picture).as_uri()}")
    if unlisted := ontology_graph_view.not_drawn(model):
        sourcelib.out(unlisted)
    if args and (notes := ontology_filters.notes(model)):
        sourcelib.out("\n".join(f"Note: question {n}." for n in notes))
    return 0
