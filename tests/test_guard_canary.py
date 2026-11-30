"""The guard's canary record (guard.record_canary), in-process: a refused
guard-canary call in the call form with a nonce appends the nonce to
canary.log in the plugin data folder, for the start command's probe
(preflight.py). The decision and its message never change: the record is
the one side effect of a check, and a record that can't be written is
ignored. Each test has its own CLAUDE_PLUGIN_DATA."""

import json
import os

import contract
import guard
import pytest
import wiki

from conftest import PLUGIN_P, TESTS, call_main, git, guard_verdict, posix, write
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


@pytest.mark.checks("guard-canary/records-nonce")
def test_records_nonce(gw, tmp_path):  # noqa: F811
    """The canary fixture with a nonce: the same deny and message, and the
    nonce appended to canary.log in a CLAUDE_PLUGIN_DATA not made yet."""
    data = tmp_path / "data" / "new"
    v = _fixture(gw, "block-wiki-canary-nonce", {"CLAUDE_PLUGIN_DATA": posix(data)})
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    v = _fixture(gw, "block-wiki-canary-nonce", {"CLAUDE_PLUGIN_DATA": posix(data)})
    assert (data / "canary.log").read_bytes() == b"n-1234\nn-1234\n"


@pytest.mark.parametrize("fixture", [
    pytest.param("block-wiki-canary", id="guard-canary/no-nonce"),
    pytest.param("block-wiki-canary-bad-form", id="guard-canary/not-the-call-form"),
])
def test_no_record(fixture, gw, tmp_path):  # noqa: F811
    """No nonce, or not a parsed call: refused the same, nothing recorded."""
    v = _fixture(gw, fixture, {"CLAUDE_PLUGIN_DATA": posix(tmp_path / "data")})
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("args,want", [
    pytest.param("-- abc-123", None, id="guard-canary/end-of-options"),  # not in the grammar
    pytest.param("'abc'", "abc", id="guard-canary/quoted"),
    pytest.param("a b", None, id="guard-canary/two-words"),
    pytest.param("x" * 65, None, id="guard-canary/too-long"),
    pytest.param("a.b", None, id="guard-canary/not-a-nonce"),
])
def test_nonce_forms(args, want, gw, tmp_path):  # noqa: F811
    v = _bash(gw, CALL + "guard-canary " + args, {"CLAUDE_PLUGIN_DATA": posix(tmp_path)})
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    log = tmp_path / "canary.log"
    assert (log.read_text(encoding="utf-8") if log.exists() else None) == (want and want + "\n")


@pytest.mark.checks("guard-canary/copilot-plugin-data")
def test_copilot_plugin_data(gw, tmp_path):  # noqa: F811
    """Without CLAUDE_PLUGIN_DATA, COPILOT_PLUGIN_DATA; with neither, no record."""
    _bash(gw, CALL + "guard-canary abc", {"COPILOT_PLUGIN_DATA": posix(tmp_path / "c")})
    assert (tmp_path / "c" / "canary.log").read_text(encoding="utf-8") == "abc\n"
    assert _bash(gw, CALL + "guard-canary abc", {}) == ("deny", "wiki guard: " + guard.CANARY)


@pytest.mark.checks("guard-canary/record-fails")
def test_record_fails(gw, tmp_path):  # noqa: F811
    """CLAUDE_PLUGIN_DATA is a file: no record, the decision unchanged."""
    f = write(tmp_path / "file", "x")
    assert _bash(gw, CALL + "guard-canary abc", {"CLAUDE_PLUGIN_DATA": posix(f)}) == (
        "deny", "wiki guard: " + guard.CANARY)
    assert f.read_text() == "x"


@pytest.mark.checks("guard-canary/stale-root-records")
def test_stale_root(gw, tmp_path, monkeypatch):  # noqa: F811
    """A root that isn't this plugin's: the canary refusal comes first, so
    the nonce is still recorded."""
    monkeypatch.setattr(contract, "PLUGIN", posix(tmp_path / "elsewhere"))
    v = _bash(gw, CALL + "guard-canary abc", {"CLAUDE_PLUGIN_DATA": posix(tmp_path / "d")})
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    assert (tmp_path / "d" / "canary.log").read_text(encoding="utf-8") == "abc\n"


def test_nonce_pattern():
    """The guard records exactly the nonces wiki.py takes."""
    assert guard._CANARY_NONCE.pattern == wiki._NONCE.pattern
    assert guard._CANARY_NONCE.flags == wiki._NONCE.flags


@pytest.mark.checks("guard-canary/hard-link-skipped")
def test_record_hard_link(gw, tmp_path):  # noqa: F811
    """canary.log hard-linked to another file: no record (the other file
    unchanged), the decision unchanged."""
    other = write(tmp_path / "other.txt", "keep\n")
    (tmp_path / "d").mkdir()
    os.link(other, tmp_path / "d" / "canary.log")
    v = _bash(gw, CALL + "guard-canary abc", {"CLAUDE_PLUGIN_DATA": posix(tmp_path / "d")})
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    assert other.read_bytes() == b"keep\n"


@pytest.mark.checks("guard-canary/symlink-skipped")
def test_record_symlink(gw, tmp_path):  # noqa: F811
    """canary.log a symlink: no record through it."""
    other = write(tmp_path / "other.txt", "keep\n")
    (tmp_path / "d").mkdir()
    try:
        os.symlink(other, tmp_path / "d" / "canary.log")
    except OSError:
        pytest.skip("no symlinks here (Windows without the privilege)")
    v = _bash(gw, CALL + "guard-canary abc", {"CLAUDE_PLUGIN_DATA": posix(tmp_path / "d")})
    assert v == ("deny", "wiki guard: " + guard.CANARY)
    assert other.read_bytes() == b"keep\n"
