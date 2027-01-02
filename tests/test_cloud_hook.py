"""The hook a wiki with cloud sessions on carries in its own settings
(templates/cloud-hook.json; docs/adr.md, 20): its line run by a real shell,
since the line is all there is. Whether a wiki has it: test_wiki_check.py."""

import json
import os

import pytest

from conftest import BASH, PLUGIN, write

(ENTRY,) = json.loads((PLUGIN / "templates/cloud-hook.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
(HOOK,) = ENTRY["hooks"]


@pytest.mark.checks("cloud-hook/fails-closed", "cloud-hook/every-tool")
def test_shape():
    """Every tool; a hook that fails or hangs blocks; Copilot on Windows runs `powershell`, never the bash line."""
    assert ENTRY["matcher"] == "*"
    assert (HOOK["type"], HOOK["shell"], HOOK["onFailure"], HOOK["timeout"]) == ("command", "bash", "block", 30)
    assert HOOK["powershell"] == "exit 0"


@pytest.mark.parametrize("env, refused", [
    pytest.param({}, False, id="cloud-hook/local"),
    pytest.param({"CLAUDE_CODE_REMOTE": "True"}, True, id="cloud-hook/other-environment"),
    pytest.param({"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_PLUGIN_DIRS": "./failed clone"}, True,
                 id="cloud-hook/failed-setup"),
    pytest.param({"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_PLUGIN_DIRS": "./reader"}, True,
                 id="cloud-hook/only-a-reader"),
    pytest.param({"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_PLUGIN_DIRS": "./reader:./the wiki"}, False,
                 id="cloud-hook/plugin-second"),
])
def test_line(env, refused, run, tmp_path):
    write(tmp_path / "the wiki/scripts/wiki.py", "")
    write(tmp_path / "reader/.mcp.json", "{}")
    # Relative folders: a Windows path's own colon would split the list.
    clean = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_")}
    r = run([BASH, "-c", HOOK["command"]], cwd=tmp_path, input=b"{}",
            env=clean | env)
    assert (r.rc, r.out) == (2 if refused else 0, b""), r
    assert r.err.startswith(b"wiki guard: the wiki plugin isn't in this cloud session") if refused else r.err == b"", r
