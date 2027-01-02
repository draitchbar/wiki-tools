"""settings_json.py: a settings file's permission rules, and the errors and
lines that test_validation_main.py's recorded cases don't show."""

import json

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
    pytest.param('{"allow": ["x"', "unexpected end of file (line 1)", id="settings-rules/open-list"),
    pytest.param('["x",\n\n', "unexpected end of file (line 2)", id="settings-rules/list-ends-at-comma"),
    pytest.param('{"a":', "unexpected end of file (line 1)", id="settings-rules/no-value"),
    pytest.param('{"a": 1,', "expected a quoted key (line 1)", id="settings-rules/object-ends-at-comma"),
    pytest.param('{"a\\"b"', 'expected : after "a"b" (line 1)', id="settings-rules/key-only"),
    pytest.param("[,]", 'unexpected "," (line 1)', id="settings-rules/comma-first"),
    pytest.param("[1}", "expected , or ] (a missing comma?) (line 1)", id="settings-rules/wrong-bracket"),
    pytest.param('{\n"a": [\n1,\n{"b": 2,\n}]}', "comma before } (line 5)", id="settings-rules/nested-line"),
    pytest.param("{}\n\n[]", "text after the end (line 3)", id="settings-rules/second-value"),
    pytest.param('{"a":\n', "unexpected end of file (line 1)", id="settings-rules/final-newline"),
    pytest.param("", "unexpected end of file (line 1)", id="settings-rules/empty"),
    pytest.param('{"a": "x', "unterminated string (line 1)", id="settings-rules/unterminated"),
    pytest.param('{"a": "x\n"}', "line break inside a string (line 1)", id="settings-rules/break-line-1"),
    pytest.param('{\r\n"a": "x\r\n"}', "line break inside a string (line 2)", id="settings-rules/crlf-break"),
    pytest.param('{\n"a": "x\ty"}', "control character inside a string (line 2)", id="settings-rules/tab"),
    pytest.param('{\n"a": "C:\\Users"}', "invalid escape in a string (line 2)", id="settings-rules/windows-path"),
    pytest.param('["\\u12"]', "invalid escape in a string (line 1)", id="settings-rules/short-u"),
    pytest.param('["\\\n"]', "invalid escape in a string (line 1)", id="settings-rules/backslash-break"),
    pytest.param('{\n"a": 01}', "expected , or } (a missing comma?) (line 2)", id="settings-rules/leading-zero"),
])
def test_settings_rules_error(text, error):
    assert settings_json.settings_rules(text) == ([], error)


@pytest.mark.parametrize(("text", "rules"), [
    pytest.param('{"ask": ["c"], "allow": ["b", 1, ["n"], "a"], "allow": ["b"]}',
                 ["ask\tc", "allow\tb", "allow\ta", "allow\tb"], id="settings-rules/file-order"),
    pytest.param('{"deny": ["\\u00e6 \\" \\\\ \\/", "\\ud83d\\ude00"], "all\\u006fw": ["x"]}',
                 ['deny\t\u00e6 " \\ /', "deny\t\U0001f600", "allow\tx"], id="settings-rules/escapes-decoded"),
    pytest.param('{"deny": ["a\\ud800b"]}', ["deny\ta\\ud800b"], id="settings-rules/lone-surrogate-as-written"),
    pytest.param('{"deny": ["a\udcffb"]}', ["deny\ta\udcffb"], id="settings-rules/non-utf8-byte-kept"),
])
def test_settings_rules_kept(text, rules):
    assert settings_json.settings_rules(text) == (rules, None)


@pytest.mark.parametrize("text", [
    "{}", "[]", '"x"', "0", "-0", "10", "-1.5e+3", "2E-2", "0.5", "true", "false", "null", ' \t\r\n{"a": [1, {}]}\n',
    '"\\" \\\\ \\/ \\b \\f \\n \\r \\t \\u00Af"', '"\\ud800"', '"\x7f \u2028"',
    "", "01", "-01", "00", "[1.]", ".5", "+1", "1e", "-", "0x1", "True", "nul", "[1,]", '{"a":1,}', "[1 2]",
    "{a: 1}", "'x'", "{} {}", "\ufeff{}", "\x0c{}", "[1] // x",
    '"x', '"\\x"', '"C:\\Users"', '"\\u"', '"\\u12"', '"\\u12g4"', '"\\U0041"', '"\\\'"', '"x\\',
    '"a\tb"', '"a\nb"', '"a\rb"', '"\x00"', '"\x1f"', '{"\\q": 1}', '{"a\tb": 1}',
])
def test_settings_rules_agrees_with_json(text):
    try:
        json.loads(text)
        valid = True
    except ValueError:
        valid = False
    assert (settings_json.settings_rules(text)[1] is None) == valid


@pytest.mark.parametrize("text", ["NaN", "Infinity", "-Infinity", '{"a": NaN}'])
def test_settings_rules_refuses_what_only_python_accepts(text):
    # json.loads takes these; JSON has no such values.
    json.loads(text)
    assert settings_json.settings_rules(text)[1] is not None
