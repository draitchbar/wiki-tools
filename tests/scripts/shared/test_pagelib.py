"""pagelib.py: the page list and slugs are lint's, tested through its report
(test_lint); the names folded: test_query."""

import pytest
from wikiplugin.lint import lint
from wikiplugin.lint import model as lint_model
from wikiplugin.shared import pagelib


@pytest.mark.checks("pagelib/lint-shares-the-helpers")
def test_lint_shares():
    assert (lint.pages_of, lint.slug_of) == (pagelib.pages_of, pagelib.slug_of)
    names = ["b", "B", "Æ", "\ue000", "\udcff", "a/b", "a b"]  # \udcff: a byte that isn't UTF-8, after \ue000
    assert sorted(names, key=lint_model.byte_order) == sorted(names, key=pagelib._key) != sorted(names)


@pytest.mark.checks("pagelib/page-names")
def test_page_names():
    assert pagelib.page_names("ada", ["Ada Byron"], ["A. Byron", "Ada"]) == ("ada", "Ada Byron", "A. Byron", "Ada")
    assert pagelib.page_names("ada", [], []) == ("ada",)
