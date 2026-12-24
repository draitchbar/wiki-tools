"""The cloud skew (docs/adr.md, 19): a cloud session's snapshot may still
hold hooks.json's guard line from before phase 1b while the plugin's
files are new. That line (conftest.OLD_HOOK_LINES, kept literally) sources
or runs py-launch.sh, now a tombstone: every call is refused, exit 2 (a
block), with the message to rebuild the environment; never a pass. The
old SessionStart lines (schema.sh, cloud-update.sh, sync-status.sh) are
gone with their scripts and may fail open (plugins/wiki/cloud/SETUP.md).

The old line has two branches, by $BASH_VERSION: it runs under bash (Git
Bash's sh is bash too) and under dash, where it is `exec bash`."""

import json

import pytest

from conftest import OLD_HOOK_LINES, PLUGIN_BASH, TESTS, copytree, posix
from test_hooks_e2e import _command_shells

LS = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": "/tmp"}).encode()
TOMBSTONE = (b"wiki guard: this cloud environment's snapshot is too old; rebuild it (the plugin's "
             b"cloud/SETUP.md). Refusing (fail closed).\n")


@pytest.mark.parametrize("shell", [pytest.param(e, id="hooks-skew/old-guard-" + n) for n, e in _command_shells()
                                   if n.endswith(("bash", "dash"))])
def test_old_guard_line(shell, run, tmp_path):
    """The old guard line against the tombstone: exit 2 with its message,
    nothing on stdout, for an ordinary command (it reads no input)."""
    gw = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    env = dict(CLAUDE_PLUGIN_ROOT=PLUGIN_BASH, CLAUDE_PROJECT_DIR=posix(gw))
    r = run([shell, "-c", OLD_HOOK_LINES["guard"]], env=env, input=LS)
    assert (r.rc, r.out, r.err) == (2, b"", TOMBSTONE), r
