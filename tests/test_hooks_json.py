"""hooks.json's shape (docs/plans/copilot-wiki-support.md, section 2,
"hooks.json"): every hook has two one-line fields, `command` (bash or sh:
Claude everywhere, Copilot on Linux) and `powershell` (Copilot on Windows),
both starting wiki.py with the same arguments, each with the tail of its
kind. The guard's tails turn any failure into exit 2 (a block) with a fixed
message (M2, M3); the SessionStart hooks have none (cloud-update fails open,
docs/adr.md, 19; a context hook must not stop the session). The lines run
in real shells in test_hooks_e2e.py."""

import re

import pytest
import session_start

from conftest import hooks_entries

# The start of each field, up to the arguments after wiki.py.
COMMAND_START = ('case "$OS" in Windows_NT) set -- py -3;; *) set -- python3;; esac; '
                 '"$@" -I -S -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/wiki.py" ')
POWERSHELL_START = 'py -3 -I -S -X utf8 "$env:CLAUDE_PLUGIN_ROOT/scripts/wiki.py" '
# The guard's message when it can't run (M3), in both tails.
NO_PYTHON = ("wiki guard: no Python 3.11 or later found as py -3 (Windows) or python3, "
             "or the guard failed; refusing (fail closed).")
GUARD_TAILS = {
    "command": ' || { echo "%s" >&2; exit 2; }' % NO_PYTHON,
    # -not $?: a missing py leaves $LASTEXITCODE as an earlier command set
    # it, possibly 0 (M2).
    "powershell": "; if (-not $? -or $LASTEXITCODE -ne 0) { [Console]::Error.WriteLine('%s'); exit 2 }"
                  % NO_PYTHON,
}
# The powershell guard line's head: a trap, so a terminating error (a
# missing py under $ErrorActionPreference = 'Stop', or a failing py under
# $PSNativeCommandUseErrorActionPreference) also exits 2 with the message,
# instead of skipping the tail and exiting 1.
GUARD_HEADS = {"command": "",
               "powershell": "trap { [Console]::Error.WriteLine('%s'); exit 2 } " % NO_PYTHON}
# What each hook runs: (event, matcher, wiki.py's arguments), in order.
HOOKS = [
    ("PreToolUse", "*", "hook guard"),
    ("SessionStart", "startup|resume", "hook cloud-update"),
    ("SessionStart", None, "hook session-start wiki-conventions"),
    ("SessionStart", None, "hook session-start wiki-layout"),
    ("SessionStart", "startup|clear", "hook session-start status"),
]
_ARGS = re.compile(r"[a-z-]+( [a-z-]+)*")


def split(field, line, head=""):
    """(wiki.py's arguments, tail) of one field's line, after head."""
    start = head + (COMMAND_START if field == "command" else POWERSHELL_START)
    assert line.startswith(start), line
    rest = line[len(start):]
    m = _ARGS.match(rest)
    assert m, line
    return m.group(0), rest[m.end():]


def _head(event, field):
    return GUARD_HEADS[field] if event == "PreToolUse" else ""


@pytest.mark.checks("hooks-json/both-fields", "hooks-json/same-args", "hooks-json/hooks")
def test_every_hook_both_fields():
    """Every hook: a command hook in bash, `command` and `powershell`, both
    starting wiki.py with the same arguments; the hooks as listed."""
    got = []
    for event, matcher, h in hooks_entries():
        assert h["type"] == "command" and h["shell"] == "bash", h
        assert sorted(k for k in h if k in ("command", "powershell")) == ["command", "powershell"], h
        assert "\n" not in h["command"] + h["powershell"], h
        args = {f: split(f, h[f], _head(event, f))[0] for f in ("command", "powershell")}
        assert args["command"] == args["powershell"], h
        got.append((event, matcher, args["command"]))
    assert got == HOOKS


@pytest.mark.checks("hooks-json/guard-tails", "hooks-json/guard-timeout")
def test_guard_tails():
    """The guard: each field's tail exits 2 with the message on any failure
    (`$?` too, for PowerShell, and its trap for a terminating error);
    onFailure block, an explicit timeout."""
    (h,) = [h for e, _, h in hooks_entries() if e == "PreToolUse"]
    for field, tail in GUARD_TAILS.items():
        assert split(field, h[field], GUARD_HEADS[field])[1] == tail
    assert h["onFailure"] == "block"
    assert h["timeout"] == 30


@pytest.mark.checks("hooks-json/session-start-no-tail")
def test_session_start_no_tail():
    """SessionStart hooks: no tail, no exit 2, never onFailure block."""
    hooks = [h for e, _, h in hooks_entries() if e == "SessionStart"]
    assert len(hooks) == 4
    for h in hooks:
        for field in ("command", "powershell"):
            assert split(field, h[field])[1] == "", h
            assert "exit 2" not in h[field] and "trap" not in h[field]
        assert "onFailure" not in h


@pytest.mark.checks("hooks-json/session-start-parts")
def test_session_start_parts():
    """The context hooks name session_start's parts, each schema part once."""
    parts = [a.split()[-1] for e, _, a in HOOKS if a.startswith("hook session-start ")]
    assert sorted(parts) == sorted(session_start.SCHEMA_PARTS + ("status",))
