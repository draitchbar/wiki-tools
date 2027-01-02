"""pagefacts.py on plain values. What lint and `ontology check` make of
them: test_lint_model.py, test_ontology_check.py."""

import pytest
from wikiplugin.shared import pagefacts


@pytest.mark.parametrize("text, lines", [
    pytest.param("", [], id="pagefacts/lines-empty"),
    pytest.param("a\n\nb\n", ["a", "", "b"], id="pagefacts/lines-final-newline"),
    pytest.param("a\nb", ["a", "b"], id="pagefacts/lines-no-final-newline"),
    pytest.param("a\n\n", ["a", ""], id="pagefacts/lines-final-empty-line"),
    pytest.param("a\r\nb\x0bc\u2028d\n", ["a\r", "b\x0bc\u2028d"], id="pagefacts/lines-newline-only"),
])
def test_text_lines(text, lines):
    assert pagefacts.text_lines(text) == lines


@pytest.mark.parametrize("fields, missing", [
    pytest.param({}, [], id="pagefacts/missing-none"),
    pytest.param({"sources": ""}, [], id="pagefacts/missing-not-empty-sources"),
    pytest.param({"sources": None}, ["sources"], id="pagefacts/missing-sources"),
    pytest.param({"updated": "", "title": None, "sources": None}, ["title", "sources", "updated"],
                 id="pagefacts/missing-in-order"),
    pytest.param({"as_of": "", "status_as_of": ""}, [], id="pagefacts/missing-not-optional"),
])
def test_missing_fields(fields, missing):
    """None: no such key."""
    given = {**dict.fromkeys(pagefacts.REQUIRED, "x"), **fields}
    assert pagefacts.missing_fields({k: v for k, v in given.items() if v is not None}) == missing
