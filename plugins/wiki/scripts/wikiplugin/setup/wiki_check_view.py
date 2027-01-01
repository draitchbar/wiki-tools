"""wiki_check_view.py: wiki-check's report as text. The findings' own wording is in wiki_check_model.py."""

from __future__ import annotations

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable

    from wikiplugin.setup.wiki_check_model import Finding


def line(finding: Finding) -> str:
    fix = f". Fix: {finding.fix}" if finding.level == "FAIL" else ""
    return f"- {finding.level} {finding.text}{fix}"


def text(name: str, findings: Iterable[Finding], failures: int) -> str:
    """The report on the wiki called name; failures may count findings printed elsewhere."""
    return "\n".join([f"## Wiki check: {name}", "", f"Failures: {failures}.", "", *map(line, findings)])
