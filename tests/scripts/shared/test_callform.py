"""callform.py on plain values. That the guard refuses the same characters:
test_guard_header.py."""

import pytest
from wikiplugin.shared import callform


@pytest.mark.parametrize("root", [
    pytest.param("/opt/it's/wiki", id="callform/apostrophe"),
    *(pytest.param(f"/opt/a{c}b", id=f"callform/quote-{ord(c):04x}") for c in sorted(callform.TYPO_QUOTES)),
    pytest.param("/opt/a\nb", id="callform/newline"),
    pytest.param("/opt/a\x7f", id="callform/delete"),
    pytest.param("/opt/a\x85b", id="callform/c1-control"),
])
def test_unquotable(root):
    assert callform.unquotable(root)


@pytest.mark.parametrize("root", [
    pytest.param("", id="callform/empty"),
    pytest.param("C:/Program Files (x86)/wiki", id="callform/space-and-parentheses"),
    pytest.param("/opt/plügin 日本", id="callform/letters"),
    pytest.param('/opt/a"b`c$d', id="callform/other-shell-characters"),
    pytest.param("/opt/a\u00a0b\u3000c\u200bd", id="callform/unicode-spaces"),
    pytest.param("/opt/a\u2032b\u2039c", id="callform/quote-lookalikes"),
])
def test_quotable(root):
    assert not callform.unquotable(root)


@pytest.mark.checks("callform/quote-marks")
def test_quote_marks():
    assert {*map(ord, callform.TYPO_QUOTES)} == {*range(0x2018, 0x2020), 0xAB, 0xBB}
