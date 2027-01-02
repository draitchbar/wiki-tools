"""ontology/check_view.py: what `ontology check` and lint show of the data
model's findings (check_model.py): the report's form; pure.
"""

from __future__ import annotations

from wikiplugin.ontology.check_model import KINDS

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from wikiplugin.ontology.check_model import Finding


def code(names: Iterable[str]) -> str:
    return ", ".join(f"`{n}`" for n in names)


def sections(findings: Sequence[Finding]) -> list[str]:
    """The findings in lint's form, a section per kind."""
    by_kind = [(kind, [f.text for f in findings if f.kind == kind]) for kind in KINDS]
    return [line for kind, texts in by_kind if texts
            for line in ("", f"### {kind.severity}: {kind.title} ({len(texts)})", "", *texts)]


def count(findings: Sequence[Finding], severity: str) -> int:
    return sum(f.kind.severity == severity for f in findings)


def report(findings: Sequence[Finding]) -> tuple[str, int]:
    """(the findings as text, how many are errors)."""
    errors = count(findings, "ERROR")
    lines = [*sections(findings), "", f"Errors: {errors}. Warnings: {count(findings, 'WARN')}."]
    return "\n".join(lines[1:]), errors
