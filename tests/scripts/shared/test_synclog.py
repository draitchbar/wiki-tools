"""synclog.py on plain values: what a last_checked line is. What each command
makes of them: test_sync_status.py, test_sources_due.py, test_wiki_check_model.py."""

import pytest
from wikiplugin.shared import synclog


@pytest.mark.parametrize("text, pairs, invalid", [
    pytest.param("", [], [], id="synclog/empty"),
    pytest.param("last_checked_a: 2026-10-01 \r\nlast_checked_b:\tnever\n", [("a", "2026-10-01"), ("b", "never")], [],
                 id="synclog/space-around-value"),
    pytest.param("last_checked_a: never\nlast_checked_b: soon", [("a", "never"), ("b", "soon")], [],
                 id="synclog/no-final-newline"),
    pytest.param("last_checked_A-1_b: never\nlast_checked_a.b: never\nlast_checked_: x\nlast_checked_c : never\n",
                 [("A-1_b", "never")], ["a.b", "", "c "], id="synclog/key-characters"),
    pytest.param("last_checked_a: never\nlast_checked_a:\n", [("a", "never"), ("a", "")], [], id="synclog/repeated-key"),
    pytest.param(" last_checked_a: never\nlast_checked_a\ncursor_a: x\n", [], [], id="synclog/other-lines"),
])
def test_last_checked(text, pairs, invalid):
    assert synclog.last_checked(text) == pairs
    assert synclog.invalid_keys(text) == invalid
