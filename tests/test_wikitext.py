"""wikitext.py: a page's link targets. What counts as the same page is lint's
rule, tested through its report too (test_lint)."""

import lint_model
import merge_rules
import ontology_check
import pytest
import query
import wikitext


@pytest.mark.parametrize("text, want", [
    pytest.param("[[B]] and [[a]]\n[[b]]", ["b", "a", "b"], id="wikitext/links-in-order"),
    pytest.param("[[people/Ann|her]] [[ann#Role]]", ["ann", "ann"], id="wikitext/links-cut"),
    pytest.param("[[ Ann ]] [[Æble]]", ["ann", "Æble"], id="wikitext/links-ascii-lower"),
    pytest.param("[[]] [[#x]] [[a\nb]] [c]", [], id="wikitext/links-none"),
])
def test_links_of(text, want):
    assert wikitext.links_of(text) == want


@pytest.mark.checks("wikitext/one-rule")
def test_one_rule():
    for module in (lint_model, merge_rules, ontology_check, query):
        assert module.links_of is wikitext.links_of, module.__name__
