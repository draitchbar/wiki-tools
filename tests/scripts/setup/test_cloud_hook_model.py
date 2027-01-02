"""cloud_hook_model.py on plain values. Through the command:
test_wiki_check.py; the hook's line in a shell: tests/test_cloud_hook.py."""

import json

import pytest
from wikiplugin.setup.cloud_hook_model import cloud_hook

HOOK = {"matcher": "*", "hooks": [{"type": "command", "command": "new"}]}
OTHER = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}


def settings(*entries):
    return json.dumps({"hooks": {"PreToolUse": list(entries)}})


@pytest.mark.parametrize("have, levels", [
    pytest.param(settings(HOOK), ["PASS"], id="cloud-hook-model/there"),
    pytest.param(settings(OTHER, HOOK), ["PASS"], id="cloud-hook-model/beside-another"),
    pytest.param(settings(OTHER), ["FAIL"], id="cloud-hook-model/only-another"),
    pytest.param(settings(HOOK | {"matcher": "Bash"}), ["FAIL"], id="cloud-hook-model/older-copy"),
    pytest.param("{}", ["FAIL"], id="cloud-hook-model/no-hooks"),
    pytest.param('{"hooks": []}', ["FAIL"], id="cloud-hook-model/hooks-not-object"),
    pytest.param("[]", ["FAIL"], id="cloud-hook-model/not-object"),
    pytest.param("{", [], id="cloud-hook-model/not-json"),
])
def test_cloud_hook(have, levels):
    assert [f.level for f in cloud_hook(have, settings(HOOK), "x/cloud-hook.json")] == levels


@pytest.mark.checks("cloud-hook-model/fix-names-file")
def test_fix_names_the_file():
    (found,) = cloud_hook("{}", settings(HOOK), "x/cloud-hook.json")
    assert "`x/cloud-hook.json`" in found.fix


@pytest.mark.checks("cloud-hook-model/no-template")
def test_no_template_is_no_pass():
    assert [f.level for f in cloud_hook(settings(HOOK), "", "x")] == ["FAIL"]
