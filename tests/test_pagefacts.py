"""pagefacts.py on plain values. What lint and `ontology check` make of
them: test_lint_model.py, test_ontology_check.py."""

import pytest
from wikiplugin.shared import pagefacts

NONE = {"title": "", "type": "", "created": "", "updated": "", "status_as_of": "", "as_of": ""}


@pytest.mark.parametrize("text, lines", [
    pytest.param("", [], id="pagefacts/lines-empty"),
    pytest.param("a\n\nb\n", ["a", "", "b"], id="pagefacts/lines-final-newline"),
    pytest.param("a\nb", ["a", "b"], id="pagefacts/lines-no-final-newline"),
    pytest.param("a\n\n", ["a", ""], id="pagefacts/lines-final-empty-line"),
    pytest.param("a\r\nb\x0bc\u2028d\n", ["a\r", "b\x0bc\u2028d"], id="pagefacts/lines-newline-only"),
])
def test_text_lines(text, lines):
    assert pagefacts.text_lines(text) == lines


@pytest.mark.parametrize("text, fields, sources", [
    pytest.param("---\ntitle: T\ntype: note\n---\ntype: body\n", {"title": "T", "type": "note"}, -1, id="pagefacts/fields"),
    pytest.param("---\r\ntitle: T\r\n---\r\ntype: body\r\n", {"title": "T"}, -1, id="pagefacts/crlf"),
    pytest.param("--- \ntitle: T\n---\t\ntype: body\n", {"title": "T"}, -1, id="pagefacts/fence-trailing-space"),
    pytest.param("---\ntitle: T\n", {"title": "T"}, -1, id="pagefacts/unclosed"),
    pytest.param("---\ntitle: \"a 'b'\" \n---\n", {"title": "a 'b'"}, -1, id="pagefacts/one-quote-each-end"),
    pytest.param("---\ntitle: ''a''\n---\n", {"title": "'a'"}, -1, id="pagefacts/doubled-quotes"),
    pytest.param("---\ntitle: a: b\n---\n", {"title": "a: b"}, -1, id="pagefacts/colon-in-value"),
    pytest.param("---\ntitle: a\ntitle: b\n---\n", {"title": "b"}, -1, id="pagefacts/repeated-key"),
    pytest.param("---\nother: x\nmy-key: y\n title: z\n---\n", {}, -1, id="pagefacts/other-keys"),
    pytest.param("---\nsources:\n---\n", {}, 0, id="pagefacts/sources-empty"),
    pytest.param("---\nsources: []\n---\n", {}, 0, id="pagefacts/sources-empty-list"),
    pytest.param("---\nsources: a, b\n---\n", {}, 2, id="pagefacts/sources-inline"),
    pytest.param("---\nsources:\n  - a, b\n  - c\n  -\n- d\n---\n", {}, 2, id="pagefacts/sources-items"),
    pytest.param("---\nsources:\n  - a\ntags:\n  - b\n---\n", {}, 1, id="pagefacts/sources-items-of-another-key"),
])
def test_facts(text, fields, sources):
    assert pagefacts.facts(text) == (True, {**NONE, **fields}, sources)


@pytest.mark.parametrize("text", [
    pytest.param("", id="pagefacts/no-text"),
    pytest.param("title: T\n", id="pagefacts/no-fence"),
    pytest.param("\n---\ntitle: T\n---\n", id="pagefacts/fence-not-first"),
    pytest.param("----\ntitle: T\n---\n", id="pagefacts/four-dashes"),
])
def test_no_frontmatter(text):
    assert pagefacts.facts(text) == (False, NONE, -1)


@pytest.mark.parametrize("fields, sources, missing", [
    pytest.param({}, 1, [], id="pagefacts/missing-none"),
    pytest.param({}, 0, [], id="pagefacts/missing-not-empty-sources"),
    pytest.param({}, -1, ["sources"], id="pagefacts/missing-sources"),
    pytest.param({"updated": "", "title": ""}, -1, ["title", "sources", "updated"], id="pagefacts/missing-in-order"),
    pytest.param({"as_of": "", "status_as_of": ""}, 1, [], id="pagefacts/missing-not-optional"),
])
def test_missing_fields(fields, sources, missing):
    assert pagefacts.missing_fields({**dict.fromkeys(NONE, "x"), **fields}, sources) == missing
