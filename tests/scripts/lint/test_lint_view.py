"""lint/view.py: the report from findings. Its text on real wikis:
test_lint.py, with the recorded cases."""

from typing import get_args

import pytest
from wikiplugin.lint import view as lint_view
from wikiplugin.lint.model import Finding, Problem, Report, Rule, severity
from wikiplugin.ontology.check import LintPart


@pytest.mark.checks("lint-view/every-rule-worded")
def test_every_rule():
    """Each rule has its wording and one section, whose rules have one severity."""
    assert set(lint_view.LINES) == {*get_args(Rule), *get_args(Problem)}
    assert sorted(r for _, rules in lint_view.SECTIONS for r in rules) == sorted(get_args(Rule))
    assert {len({severity(r) for r in rules}) for _, rules in lint_view.SECTIONS} == {1}


@pytest.mark.parametrize("finding, want", [
    pytest.param(Finding("broken-link", "x", (("a.md", "b.md"),)), "- `[[x]]` (no such page) linked from `a.md`, `b.md`",
                 id="lint-view/line-pages"),
    pytest.param(Finding("missing-fields", "a.md", (("title", "sources"),)), "- `a.md`: missing title sources",
                 id="lint-view/line-fields"),
    pytest.param(Finding("bad-question", "Q", ((Finding("not-an-id"), Finding("unknown-kind", "x", (("a", "b"),))),)),
                 "- `Q`: not a question ID (q-YYYY-MM-DD-<slug>); kind `x` is not one of a, b", id="lint-view/line-problems"),
    pytest.param(Finding("bad-question", "Q", ((Finding("no-kind"), Finding("raised-in-future", "D")),)),
                 "- `Q`: no kind; raised D is in the future", id="lint-view/line-raised-in-future"),
    pytest.param(Finding("bad-question", "Q", ((Finding("no-raised"),),)), "- `Q`: no raised", id="lint-view/line-no-raised"),
    pytest.param(Finding("unknown-source", "{0}.md", ("{1} %s",)), "- `{0}.md`: source `{1} %s` matches no source of this wiki",
                 id="lint-view/line-braces"),
    pytest.param(Finding("long-page", "a.md", (401,)), "- `a.md`: too long (401 lines)", id="lint-view/line-long-page"),
    pytest.param(Finding("long-index", "index.md", (301,)), "- `index.md`: too long (301 lines)",
                 id="lint-view/line-long-index"),
])
def test_line(finding, want):
    assert lint_view.line(finding) == want


@pytest.mark.checks("lint-view/report")
def test_report():
    """Sections in the report's order, a section's findings in theirs; the
    ontology's sections and counts after lint's own."""
    findings = [Finding("no-status", "n/b.md", ("decision",)), Finding("future-date", "a.md", ("updated", "D")),
                Finding("not-a-date", "n/b.md", ("created", "E")), Finding("no-frontmatter", "a.md")]
    report = Report("w", "2026-10-16", ("a.md", "n/b.md", "n/c.md"), findings, LintPart(["", "ONTOLOGY"], 1, 2, 3, None))
    assert report.counts == (2, 4, 4)
    assert lint_view.text(report) == """\
## Mechanical checks: w (2026-10-16)

Pages: 3. Errors: 2. Warnings: 4. Info: 4.

### ERROR: missing frontmatter (1)

- `a.md`: no YAML frontmatter

### WARN: bad dates (2)

- `a.md`: `updated: D` is in the future
- `n/b.md`: `created: E` is not a YYYY-MM-DD date

### INFO: missing status_as_of (1)

- `n/b.md` (decision): no `status_as_of`

ONTOLOGY

## Clusters for contradiction checks

- **(top level)**: `a.md`
- **n**: `n/b.md`, `n/c.md`"""
