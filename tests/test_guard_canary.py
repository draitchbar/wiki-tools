"""The guard canary, in-process: every guard-canary call, with or without
a nonce, in the call form or not, from a stale plugin root, gets the same
refusal and its fixed message (guard.CANARY), and the guard writes
nothing (no record in the plugin data folder: the canary check has no
side effect)."""

import json

import contract
import guard
import pytest

from conftest import PLUGIN_P, TESTS, call_main, git, guard_verdict, posix
from test_guard import gw, subst  # noqa: F401

FIXTURES = TESTS / "fixtures" / "guard"
CALL = "python3 -I -S -X utf8 '%s/scripts/wiki.py' " % PLUGIN_P


def _run(gw, data, env):  # noqa: F811
    if not (gw / ".git").exists():
        git(gw, "init", "-q")
    e = {"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": posix(gw)}
    e.update(env)
    return guard_verdict(call_main(guard.main, None, env=e, input=data.encode("utf-8")))


def _fixture(gw, name, env):  # noqa: F811
    return _run(gw, subst((FIXTURES / (name + ".json")).read_text(encoding="utf-8"), posix(gw)), env)


def _bash(gw, command, env):  # noqa: F811
    return _run(gw, json.dumps({"session_id": "t", "cwd": posix(gw), "hook_event_name": "PreToolUse",
                                "tool_name": "Bash", "tool_input": {"command": command}}), env)


def _data_env(tmp_path):
    return {"CLAUDE_PLUGIN_DATA": posix(tmp_path / "data"), "COPILOT_PLUGIN_DATA": posix(tmp_path / "cdata")}


def _nothing_written(tmp_path):
    return not (tmp_path / "data").exists() and not (tmp_path / "cdata").exists()


@pytest.mark.parametrize("fixture", [
    pytest.param("block-wiki-canary-nonce", id="guard-canary/nonce"),
    pytest.param("block-wiki-canary", id="guard-canary/no-nonce"),
    pytest.param("block-wiki-canary-bad-form", id="guard-canary/not-the-call-form"),
])
def test_fixture_refused(fixture, gw, tmp_path):  # noqa: F811
    """With a nonce, without, or not a parsed call: refused the same, and
    nothing written in either plugin data folder."""
    assert _fixture(gw, fixture, _data_env(tmp_path)) == ("deny", "wiki guard: " + guard.CANARY)
    assert _nothing_written(tmp_path)


@pytest.mark.parametrize("args", [
    pytest.param("-- abc-123", id="guard-canary/end-of-options"),  # not in the grammar
    pytest.param("'abc'", id="guard-canary/quoted"),
    pytest.param("a b", id="guard-canary/two-words"),
    pytest.param("x" * 65, id="guard-canary/too-long"),
    pytest.param("a.b", id="guard-canary/not-a-nonce"),
])
def test_nonce_forms(args, gw, tmp_path):  # noqa: F811
    """Any argument: the canary's refusal, nothing written."""
    v = _bash(gw, CALL + "guard-canary " + args, _data_env(tmp_path))
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    assert _nothing_written(tmp_path)


@pytest.mark.checks("guard-canary/stale-root")
def test_stale_root(gw, tmp_path, monkeypatch):  # noqa: F811
    """A root that isn't this plugin's: the canary refusal comes first."""
    monkeypatch.setattr(contract, "PLUGIN", posix(tmp_path / "elsewhere"))
    v = _bash(gw, CALL + "guard-canary abc", _data_env(tmp_path))
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    assert _nothing_written(tmp_path)
