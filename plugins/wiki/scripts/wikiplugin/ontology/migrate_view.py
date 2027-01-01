"""ontology/migrate_view.py: what `ontology migrate` prints of a plan, as pure
functions."""

from __future__ import annotations

from wikiplugin.ontology.query_view import one_line

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from wikiplugin.ontology.migrate_lines import Edit
    from wikiplugin.ontology.migrate_model import Change, Plan


def _edit(edit: Edit) -> str:
    return {"type": f"type `{edit.old}` -> `{edit.new}`",
            "key": f"`{edit.old}` -> `{edit.new}`",
            "value": f"`{edit.name}`: `{edit.old}` -> `{edit.new}`",
            "list": f"`{edit.name}` as a list",
            "repeat": f"`{edit.name}`: a second `{edit.old}` removed"}[edit.what]


def _page(change: Change) -> str:
    moved = f" -> `{change.target}`" if change.target != change.path else ""
    edits = "; ".join(map(_edit, change.edits))
    return f"- `{change.path}`{moved}" + (f": {edits}" if edits else "")


def _section(title: str, lines: Iterable[str], rest: str = "") -> list[str]:
    lines = [one_line(ln) for ln in lines]
    return ["", f"## {title} ({len(lines)}){rest}", "", *lines] if lines else []


def _head(plan: Plan, is_written: bool, *, applied: bool) -> str:
    if not (plan.pages or plan.templates or plan.refused):
        rest = "nothing migrate can do by itself." if plan.by_hand or plan.outside else "nothing to migrate."
        return f"ontology v{plan.version}: {rest}"
    if not applied:
        return f"Ontology v{plan.version}: what migrate would do (write it with --apply)"
    return f"Ontology v{plan.version}: {'migrated.' if is_written else 'nothing migrated.'}"


def report(plan: Plan, *, applied: bool = False, failed: Mapping[str, str] | None = None,
           already: Mapping[str, str] | None = None) -> str:
    """The plan, or with applied what became of it; failed: path -> why it
    wasn't written, or not whole; already: a path given to --moves -> the
    page of that file name found in its folder."""
    failed = failed or {}
    refused = {r.path for r in plan.refused}
    pages = [_page(c) for c in plan.pages if c.path not in failed]
    templates = [f"- `{t.path}` -> `{t.target}`" for t in plan.templates if t.path not in failed]
    return "\n".join([
        *(one_line(f"already moved: `{given}` is `{path}`") for given, path in (already or {}).items() if path not in refused),
        _head(plan, bool(pages or templates), applied=applied),
        *_section("Pages", pages),
        *_section("Templates", templates),
        *_section("Failed", (f"- `{path}`: {why}" for path, why in failed.items())),
        *_section("Refused", (f"- `{r.path}`: {r.reason}" for r in plan.refused)),
        *_section("By hand", (f"- {note}" for note in plan.by_hand)),
        *_section("Outside their type's folder", (f"- `{o.path}`: type `{o.page_type}`, folder `{o.folder}`"
                                                  for o in plan.outside),
                  ", moved only with --moves ['<page>'...]")])
