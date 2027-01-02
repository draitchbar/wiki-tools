"""settings_json.py: a settings file's permission rules. Its errors and their
lines: test_validation_main.py."""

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
