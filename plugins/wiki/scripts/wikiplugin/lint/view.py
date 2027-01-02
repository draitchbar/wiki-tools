"""lint/view.py: lint's report as text: the wording and order of its sections."""

from __future__ import annotations

from types import MappingProxyType

from wikiplugin.lint import model as lint_model
from wikiplugin.lint.model import (
    INDEX_LINES,
    PAGE_LINES,
    QUESTION_DAYS,
    STALE_DAYS,
    Finding,
    Problem,
    Rule,
)

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Mapping

    from wikiplugin.lint.model import Report, Value

# {0} is a finding's subject, {1} on its values; a value of several parts
# takes the text between them as its format: {1:, }.
LINES: Mapping[Rule | Problem, str] = MappingProxyType({
    "no-frontmatter": "- `{0}`: no YAML frontmatter",
    "unclosed-frontmatter": "- `{0}`: its frontmatter has no closing `---` line",
    "missing-fields": "- `{0}`: missing {1: }",
    "broken-link": "- `[[{0}]]` (no such page) linked from `{1:`, `}`",
    "log-uncommitted": "- uncommitted changes remove or rewrite {1} line(s) of existing entries",
    "log-commit": "- commit {0} ({1}) removes or rewrites {2} line(s) (ages out on {3})",
    "orphan": "- `{0}`: no inbound links from other pages",
    "not-in-index": "- `{0}`: not listed in index.md",
    "index-date": "- `{0}`: index.md says Updated {1}, the page says `updated: {2}`",
    "no-sources": "- `{0}`: `sources:` is empty; every claim is uncited",
    "not-a-date": "- `{0}`: `{1}: {2}` is not a YYYY-MM-DD date",
    "future-date": "- `{0}`: `{1}: {2}` is in the future",
    "updated-before-created": "- `{0}`: updated ({1}) is before created ({2})",
    "stale-words": "- `{0}`: updated {1} days ago and still says: {2:,}",
    "stale-status": "- `{0}` ({1}): status_as_of {2} is {3} days old",
    "long-page": "- `{0}`: too long ({1} lines)",
    "long-index": "- `{0}`: too long ({1} lines)",
    "old-question": "- `{0}` raised {1} ({2} days ago)",
    "marker-not-an-id": "- `{0}`: marker `{1}` is not a question ID (q-YYYY-MM-DD-<slug>)",
    "marker-without-question": "- `{0}`: marker {1} has no question in open-questions.md",
    "question-without-marker": "- `{0}`: no page carries its marker",
    "conflict-lines": "- merge conflict lines (<<<<<<<, =======, >>>>>>>)",
    "bad-question": "- `{0}`: {1:; }",
    "not-an-id": "not a question ID (q-YYYY-MM-DD-<slug>)",
    "duplicate-id": "duplicate ID",
    "no-kind": "no kind",
    "unknown-kind": "kind `{0}` is not one of {1:, }",
    "no-raised": "no raised",
    "raised-not-a-date": "raised `{0}` has no YYYY-MM-DD date",
    "raised-in-future": "raised {0} is in the future",
    "links-to-no-page": "pages links to [[{0}]], no such page",
    "no-status": "- `{0}` ({1}): no `status_as_of`",
    "unknown-source": "- `{0}`: source `{1}` matches no source of this wiki",
})
# In the report's order; the rules of one section have one severity.
SECTIONS: tuple[tuple[str, tuple[Rule, ...]], ...] = (
    ("missing frontmatter", ("no-frontmatter", "unclosed-frontmatter")),
    ("missing required fields", ("missing-fields",)),
    ("broken links", ("broken-link",)),
    ("wiki/log.md changed (append-only)", ("log-uncommitted", "log-commit")),
    ("orphan pages", ("orphan",)),
    ("not in index.md", ("not-in-index",)),
    ("index.md Updated date differs from the page", ("index-date",)),
    ("no sources", ("no-sources",)),
    ("bad dates", ("not-a-date", "future-date", "updated-before-created")),
    (f"possibly stale (not updated in {STALE_DAYS}+ days)", ("stale-words", "stale-status")),
    (f"pages over {PAGE_LINES} lines (split, with links between the parts)", ("long-page",)),
    (f"index.md over {INDEX_LINES} lines (shorten summaries or merge pages)", ("long-index",)),
    (f"open questions older than {QUESTION_DAYS} days", ("old-question",)),
    ("open question markers that don't match",
     ("marker-not-an-id", "marker-without-question", "question-without-marker")),
    ("open-questions.md malformed", ("conflict-lines", "bad-question")),
    ("missing status_as_of", ("no-status",)),
    ("citations with no matching source", ("unknown-source",)),
)


class _Parts(tuple[str, ...]):
    """A value of several parts: its format is what goes between them."""
    __slots__ = ()

    def __format__(self, between: str) -> str:
        return between.join(self)


def _shown(value: Value) -> str | int | _Parts:
    if isinstance(value, (str, int)):
        return value
    return _Parts(line(part) if isinstance(part, Finding) else part for part in value)


def line(finding: Finding) -> str:
    return LINES[finding.rule].format(finding.subject, *map(_shown, finding.values))


def _section(title: str, rules: tuple[Rule, ...], report: Report) -> list[str]:
    lines = [line(f) for f in report.findings if f.rule in rules]
    return ["", f"### {lint_model.severity(rules[0])}: {title} ({len(lines)})", "", *lines] if lines else []


def _clusters(report: Report) -> list[str]:
    groups = lint_model.clusters(report.pages).items()
    return sorted((f"- **{name}**: {', '.join(f'`{p}`' for p in paths)}" for name, paths in groups),
                  key=lint_model.byte_order)


def text(report: Report) -> str:
    counts = report.counts
    return "\n".join([
        f"## Mechanical checks: {report.name} ({report.today})", "",
        f"Pages: {len(report.pages)}. Errors: {counts.errors}. Warnings: {counts.warnings}. Info: {counts.infos}.",
        *(ln for title, rules in SECTIONS for ln in _section(title, rules, report)),
        *report.ontology.lines,
        "", "## Clusters for contradiction checks", "", *_clusters(report)])
