"""The cloud skew (docs/adr.md, 19; coordinator ruling 1): a cloud
session's snapshot may still hold hooks.json's lines from before phase
1b while the plugin's files are already new. Those lines
(conftest.OLD_HOOK_LINES, kept literally) must keep working against the
new files until phase 5: the old guard line through py-launch.sh (kept
unchanged) still denies and passes; schema.sh, a shim now, prints the
same bytes as the new hook (the JSON); sync-status.sh's plain text is the
new status hook's context; cloud-update.sh exits 0.

The old lines run in bash (Git Bash on Windows) as Claude Code ran them,
finding Python through py-launch.sh's and py-run.sh's cache (pydata); the
new ones with the test's Python through hook_python. On Windows the shims
fill in the plugin path as py-run.sh hands it on (c:/...), the new hooks
as Python spells it (C:/...): compared with the drive letter's case
ignored (T2's note). No env value starts with `/` (Git Bash would convert
it when starting Python)."""

import json

import pytest

from conftest import (OLD_HOOK_LINES, PLUGIN_BASH, PLUGIN_P, TESTS, copytree, git, guard_verdict, hooks_entries,
                      posix, write)
from test_hooks_e2e import _command_shells, _plugin_free

PUSH = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": "/tmp"}).encode()
LS = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/tmp"}).encode()


def _new_line(args):
    (h,) = [h for _, _, h in hooks_entries() if h["command"].endswith(" " + args)]
    return h["command"]


@pytest.fixture
def old(run, pydata, tmp_path):
    """old(name, cwd=None, env=None, input=b"") -> Result: an old line in bash."""
    gw = copytree(TESTS / "guard-wiki", tmp_path / "gw")

    def _old(name, cwd=None, env=None, input=b"", shell="bash"):
        e = dict(CLAUDE_PLUGIN_ROOT=PLUGIN_BASH, CLAUDE_PLUGIN_DATA=pydata, CLAUDE_PROJECT_DIR=posix(gw))
        e.update(env or {})
        return run([shell, "-c", OLD_HOOK_LINES[name]], cwd=cwd, env=e, input=input)
    return _old


@pytest.fixture
def new(run, hook_python):
    """new(args, cwd=None, env=None) -> Result: today's command line in bash."""
    def _new(args, cwd=None, env=None):
        e = dict(CLAUDE_PLUGIN_ROOT=PLUGIN_P, **hook_python.env())
        e.update(env or {})
        return run(["bash", "-c", _new_line(args)], cwd=cwd, env=e)
    return _new


@pytest.mark.parametrize("shell", [pytest.param(e, id="hooks-skew/old-guard-" + n) for n, e in _command_shells()])
def test_old_guard_line(shell, old):
    """The old guard line, under each shell a hook may run it in (sh, bash,
    dash: its `exec bash` branch where `.` takes no arguments): py-launch.sh
    starts guard.py, which still denies and passes."""
    decision, reason = guard_verdict(old("guard", input=PUSH, shell=shell))
    assert decision == "deny" and reason.startswith("wiki guard: git push is not allowed"), reason
    r = old("guard", input=LS, shell=shell)
    assert guard_verdict(r) == ("allow", None), r


@pytest.mark.parametrize("part", [pytest.param(p, id="hooks-skew/old-schema-" + p)
                                  for p in ("wiki-conventions", "wiki-layout")])
def test_old_schema_line(part, old, new):
    """bash schema.sh <part>: the same bytes as the new hook."""
    o, n = old(part), new("hook session-start " + part)
    assert (o.rc, o.err, n.rc, n.err) == (0, b"", 0, b""), (o, n)
    assert n.out and _plugin_free(o.out) == _plugin_free(n.out)


@pytest.mark.checks("hooks-skew/old-sync-status")
def test_old_sync_status_line(old, new, tmp_path):
    """bash sync-status.sh: its plain text is the new status hook's
    additionalContext (the hook prints JSON now), in a wiki, from a copy
    of the plugin (this checkout's own state, a dirty working tree, would
    add a note)."""
    env = {"CLAUDE_PLUGIN_ROOT": posix(copytree(TESTS.parent / "plugins" / "wiki", tmp_path / "plug"))}
    w = tmp_path / "w"
    w.mkdir()
    git(w, "init", "-q")
    write(w / "raw/sync-log.md", "# Sync Log\n\nlast_checked_gmail: never\nlast_checked_notes: 2026-01-01\n")
    env["CLAUDE_PROJECT_DIR"] = posix(w)
    o, n = old("status", cwd=w, env=env), new("hook session-start status", cwd=w, env=env)
    assert (o.rc, n.rc) == (0, 0), (o, n)
    text = json.loads(n.out)["additionalContext"]
    assert "- notes: last checked 2026-01-01" in text
    assert (o.out.decode(), o.err) == (text, n.err)


@pytest.mark.checks("hooks-skew/old-cloud-update-local", "hooks-skew/old-cloud-update-remote")
def test_old_cloud_update_line(old, new, tmp_path):
    """bash cloud-update.sh: exit 0 and the new hook's output, outside a
    cloud session and in one whose plugin isn't a git clone (a copy:
    never this checkout)."""
    plug = posix(copytree(TESTS.parent / "plugins" / "wiki", tmp_path / "plug"))
    for remote in ("", "true"):
        env = {"CLAUDE_CODE_REMOTE": remote, "CLAUDE_PLUGIN_ROOT": plug}
        o, n = old("cloud-update", env=env), new("hook cloud-update", env=env)
        assert (o.rc, n.rc) == (0, 0), (o, n)
        assert (o.out, o.err) == (n.out, n.err), (o, n)
