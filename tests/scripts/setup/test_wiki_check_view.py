"""wiki_check_view.py: the report's form. Whole reports through the command:
the recorded cases of test_lint.py."""

import pytest
from wikiplugin.setup import wiki_check_view
from wikiplugin.setup.wiki_check_model import Finding


@pytest.mark.checks("wiki-check-view/report")
def test_text():
    """Only a FAIL shows a fix; the count is the caller's."""
    findings = [Finding("PASS", "a {0} %s"), Finding("FAIL", "b", "do `{wiki} c`"), Finding("INFO", "d", "unused"),
                Finding("WARN", "e")]
    assert wiki_check_view.text("my wiki", findings, 7) == """\
## Wiki check: my wiki

Failures: 7.

- PASS a {0} %s
- FAIL b. Fix: do `{wiki} c`
- INFO d
- WARN e"""
