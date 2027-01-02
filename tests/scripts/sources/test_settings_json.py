"""settings_json.py: a settings file's permission rules, and the errors and
lines that test_validation_main.py's recorded cases don't show."""

import pytest
from wikiplugin.sources import settings_json


@pytest.mark.checks("settings-rules/result-shape")
def test_settings_rules_result_shape():
    # (rules, None) for valid JSON; ([], error) for invalid JSON, so the
    # rules are always a list (they were None before the type checking).
    assert settings_json.settings_rules('{"permissions": {"allow": ["Read(x)"], "deny": ["Bash"]}}') == (
        ["allow\tRead(x)", "deny\tBash"], None)
    assert settings_json.settings_rules('{"permissions": {"allow": ["Read(x)",]}}') == (
        [], "comma before ] (line 1)")


@pytest.mark.parametrize(("text", "error"), [
    pytest.param('{"allow": ["x"', "unexpected end of file (line 2)", id="settings-rules/open-list"),
    pytest.param('["x",\n\n', "unexpected end of file (line 3)", id="settings-rules/list-ends-at-comma"),
    pytest.param('{"a":', "unexpected end of file (line 2)", id="settings-rules/no-value"),
    pytest.param('{"a": 1,', "expected a quoted key (line 2)", id="settings-rules/object-ends-at-comma"),
    pytest.param('{"a\\"b"', 'expected : after "a"b" (line 2)', id="settings-rules/key-only"),
    pytest.param("[,]", 'unexpected "," (line 1)', id="settings-rules/comma-first"),
    pytest.param("[1}", "expected , or ] (a missing comma?) (line 1)", id="settings-rules/wrong-bracket"),
    pytest.param('{\n"a": [\n1,\n{"b": 2,\n}]}', "comma before } (line 5)", id="settings-rules/nested-line"),
    pytest.param("{}\n\n[]", "text after the end (line 3)", id="settings-rules/second-value"),
])
def test_settings_rules_error(text, error):
    assert settings_json.settings_rules(text) == ([], error)


@pytest.mark.parametrize(("text", "rules"), [
    pytest.param('{"ask": ["c"], "allow": ["b", 1, ["n"], "a"], "allow": ["b"]}',
                 ["ask\tc", "allow\tb", "allow\ta", "allow\tb"], id="settings-rules/file-order"),
    pytest.param('{"deny": ["a\\\nb", "\\u00e6\\q", "tab\there"]}',
                 ["deny\ta\\\nb", "deny\t\\u00e6\\q", "deny\ttab\there"], id="settings-rules/lenient-strings"),
])
def test_settings_rules_kept(text, rules):
    assert settings_json.settings_rules(text) == (rules, None)
