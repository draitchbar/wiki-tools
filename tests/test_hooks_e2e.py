"""hooks.json's lines run by the real shells (docs/adr.md, 6: the process
boundary only, a few chosen cases; every decision is in-process in
test_guard and test_session_start).

The `command` line (Claude everywhere, Copilot on Linux) under sh, bash and
dash (Linux) and Git Bash's sh and bash (Windows); the `powershell` line
(Copilot on Windows) under pwsh (Windows; Linux when on PATH) and
powershell.exe (Windows). Each run gets the test's Python as `py -3` /
`python3` through conftest's hook_python shim (passed in env=, M6), except
one case per platform with the real one. Cases: the guard denies a push
(the JSON deny), passes `ls`, answers the JSON allow for a wiki.py call in
the call form, refuses on an old Python (the JSON deny naming the floor),
and exits 2 with its message when Python is missing (pwsh with
$LASTEXITCODE preset to 0, M2) or fails; a SessionStart schema part prints
the same bytes as in-process.

The plain run takes each case under one shell per line, the one its host
runs it in: Git Bash's bash (Claude Code on Windows) or sh (Linux), and
pwsh (Copilot's agent shell, L11). Every other shell present (sh and dash
in Git Bash, bash and dash on Linux, powershell.exe) is e2e_only: the
full matrix is CI's e2e job's (docs/adr.md, 6).
"""

import base64
import json
import os
import re
import shutil
from pathlib import Path

import pytest
import session_start

from conftest import (BASH, IS_WIN, PLUGIN_P, TESTS, call_main, cloud_on, copytree, git, guard_verdict, hooks_entries,
                      hooks_guard_command, hooks_powershell_command, posix, write)

# The tails' message (M3), as hooks.json prints it on a failure.
NO_PYTHON = (b"wiki guard: no Python 3.11 or later found as py -3 (Windows) or python3, "
             b"or the guard failed; refusing (fail closed).")
INTERP = "py -3" if IS_WIN else "python3"


def _command_shells():
    """(id, exe) of each shell present that runs the `command` line."""
    if IS_WIN:
        git = Path(BASH).parent.parent
        found = [("sh", git / "bin" / "sh.exe"), ("bash", git / "bin" / "bash.exe"),
                 ("dash", git / "usr" / "bin" / "dash.exe")]
        return [("gitbash-" + n, str(p)) for n, p in found if p.is_file()]
    return [(n, shutil.which(n)) for n in ("sh", "bash", "dash") if shutil.which(n)]


def _powershells():
    """(id, exe) of each PowerShell that runs the `powershell` line: pwsh
    and powershell.exe required on Windows (exe None when missing, the
    test fails), pwsh on Linux when on PATH."""
    if IS_WIN:
        return [("pwsh", shutil.which("pwsh")), ("powershell", shutil.which("powershell"))]
    return [("pwsh", shutil.which("pwsh"))] if shutil.which("pwsh") else []


# The shell each line's host runs it in: the plain run's one per line.
PRIMARY = {"gitbash-bash", "sh", "pwsh"}
OTHER_SHELL = pytest.mark.e2e_only("the same hook line under another shell")


def shells(case):
    """The parameters (kind, name, exe) of every shell, as check
    hooks-e2e/<case>-<shell>; all but PRIMARY e2e_only."""
    return [pytest.param(kind, n, e, id="hooks-e2e/%s-%s" % (case, n), marks=() if n in PRIMARY else OTHER_SHELL)
            for kind, found in (("command", _command_shells()), ("powershell", _powershells()))
            for n, e in found]


def _ps_argv(exe, line):
    """A PowerShell running line, as -EncodedCommand (no command-line quoting)."""
    enc = base64.b64encode(line.encode("utf-16-le")).decode("ascii")
    return [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", enc]


def _hook(run, kind, exe, line, env, data=b"", prefix=""):
    """Run one hook line (with prefix, a statement before it) in its shell."""
    if exe is None:
        pytest.fail("no %s on PATH: the hooks run in it" % kind)
    if kind == "powershell":
        return run(_ps_argv(exe, prefix + line), env=env, input=data)
    return run([exe, "-c", prefix + line], env=env, input=data)


def _guard_line(kind):
    return hooks_powershell_command() if kind == "powershell" else hooks_guard_command()


def _no_path(kind, empty):
    """A statement that leaves PATH with no Python on it; for PowerShell
    with $LASTEXITCODE set to 0 first, as an earlier command may leave it
    (M2: the tail must not read that stale 0 as success)."""
    if kind == "powershell":
        return "$global:LASTEXITCODE = 0; $env:PATH = '%s'; " % str(empty).replace("'", "''")
    return "PATH='%s'; " % posix(empty)


@pytest.fixture
def wiki(tmp_path):
    w = copytree(TESTS / "guard-wiki", tmp_path / "gw")
    git(w, "init", "-q")
    return w


def _input(cmd, cwd):
    return json.dumps({"session_id": "t", "cwd": posix(cwd), "hook_event_name": "PreToolUse",
                       "tool_name": "Bash", "tool_input": {"command": cmd}, "tool_use_id": "x"}).encode()


def _env(hook_python, wiki, mode="ok"):
    env = dict(CLAUDE_PLUGIN_ROOT=PLUGIN_P, CLAUDE_PROJECT_DIR=posix(wiki))
    if mode:
        env.update(hook_python.env(mode))
    return env


@pytest.mark.parametrize("kind,name,exe", shells("guard"))
def test_guard_hook(kind, name, exe, run, wiki, hook_python):
    """The guard's line: a push denied, `ls` passed, a wiki.py call in the
    call form allowed (JSON), each exit 0 with nothing on stderr."""
    line, env = _guard_line(kind), _env(hook_python, wiki)
    decision, reason = guard_verdict(_hook(run, kind, exe, line, env, _input("git push", wiki)))
    assert decision == "deny" and reason.startswith("wiki guard: git push is not allowed"), reason
    r = _hook(run, kind, exe, line, env, _input("ls", wiki))
    assert guard_verdict(r) == ("allow", None), r
    call = "%s -I -S -X utf8 '%s/scripts/wiki.py' sources list" % (INTERP, PLUGIN_P)
    r = _hook(run, kind, exe, line, env, _input(call, wiki))
    assert guard_verdict(r)[0] == "allow" and r.out, r
    # Non-ASCII through stdin and back in the reply (UTF-8 both ways): the
    # ask names the path; a symbol and an emoji (outside the BMP) the call
    # form can't carry come back in the refusal.
    path = "templates/Æble-中文.md"
    save = "%s -I -S -X utf8 '%s/scripts/wiki.py' save --allow '%%s'" % (INTERP, PLUGIN_P)
    r = _hook(run, kind, exe, line, env, _input(save % path, wiki))
    decision, reason = guard_verdict(r)
    assert decision == "ask" and "push changes to: %s." % path in reason, r
    path = "templates/Æble-€-中文-😀.md"
    r = _hook(run, kind, exe, line, env, _input(save % path, wiki))
    decision, reason = guard_verdict(r)
    assert decision == "deny" and "'%s'" % path in reason, r


@pytest.mark.parametrize("kind,name,exe", shells("old-python"))
def test_guard_hook_old_python(kind, name, exe, run, wiki, hook_python):
    """An old Python: wiki.py's version gate answers the JSON deny naming
    the floor (exit 0), whatever the call."""
    r = _hook(run, kind, exe, _guard_line(kind), _env(hook_python, wiki, "old"), _input("ls", wiki))
    decision, reason = guard_verdict(r)
    assert decision == "deny", r
    assert reason.startswith("wiki guard: Python 3.11 or later is needed, ") and " is 3.9." in reason, reason
    assert ("needs the launcher installed too" in reason) == IS_WIN, reason


@pytest.mark.parametrize("kind,name,exe", shells("no-python"))
def test_guard_hook_no_python(kind, name, exe, run, wiki, tmp_path):
    """No Python on PATH: exit 2 (a block), the tail's message on stderr."""
    empty = tmp_path / "empty"
    empty.mkdir()
    r = _hook(run, kind, exe, _guard_line(kind), _env(None, wiki, None), _input("ls", wiki),
              prefix=_no_path(kind, empty))
    assert r.rc == 2, r
    assert r.out == b"", r
    assert NO_PYTHON in r.err, r


ALLOW_JSON = '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow"}}'


def _failing_python(d, allow):
    """PATH (env) with a `py`/`python3` that exits 1, first printing the
    JSON allow when allow (a reply beside a failure must still block)."""
    for n in ("python3", "py"):
        write(d / n, "#!/bin/sh\n%sexit 1\n" % ("printf %%s '%s'\n" % ALLOW_JSON if allow else "")).chmod(0o755)
    write(d / "py.cmd", "%s@exit /b 1\r\n" % ("@echo %s\r\n" % ALLOW_JSON if allow else ""))
    return {"PATH": str(d) + os.pathsep + os.environ.get("PATH", "")}


@pytest.mark.parametrize("allow", [False, True], ids=["silent", "allow-json"])
@pytest.mark.parametrize("kind,name,exe", shells("python-fails"))
def test_guard_hook_python_fails(kind, name, exe, allow, run, wiki, tmp_path):
    """A Python that fails (exit 1, as a broken install might), silent or
    after printing the JSON allow: exit 2, a block, with the tail's message."""
    env = dict(_env(None, wiki, None), **_failing_python(tmp_path / "failpy", allow))
    r = _hook(run, kind, exe, _guard_line(kind), env, _input("ls", wiki))
    assert r.rc == 2, r
    assert NO_PYTHON in r.err, r


# A host or profile that makes errors terminating: the tail never runs, the
# trap at the line's head exits 2 (pwsh 7 and Windows PowerShell 5.1; the
# native-command preference is pwsh's, a plain variable in 5.1).
STOP = "$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true; "


@pytest.mark.parametrize("case", ["no-python", "allow-json-exit-1", "ls"])
@pytest.mark.parametrize("name,exe", [pytest.param(n, e, id="hooks-e2e/stop-" + n,
                                                   marks=() if n in PRIMARY else OTHER_SHELL)
                                      for n, e in _powershells()])
def test_guard_hook_stop(name, exe, case, run, wiki, tmp_path, hook_python):
    """With errors made terminating: a missing or failing Python still
    exits 2 with the message; a pass still passes."""
    line = hooks_powershell_command()
    if case == "no-python":
        empty = tmp_path / "empty"
        empty.mkdir()
        r = _hook(run, "powershell", exe, line, _env(None, wiki, None), _input("ls", wiki),
                  prefix=STOP + _no_path("powershell", empty))
    elif case == "allow-json-exit-1":
        env = dict(_env(None, wiki, None), **_failing_python(tmp_path / "failpy", True))
        r = _hook(run, "powershell", exe, line, env, _input("ls", wiki), prefix=STOP)
    else:
        r = _hook(run, "powershell", exe, line, _env(hook_python, wiki), _input("ls", wiki), prefix=STOP)
        assert guard_verdict(r) == ("allow", None), r
        return
    assert r.rc == 2, r
    assert NO_PYTHON in r.err, r


@pytest.mark.checks("hooks-e2e/crash-blocks-message")
def test_guard_hook_crash(run, wiki, tmp_path, hook_python, e2e):
    """A guard that crashes (os._exit(2)): its own message, then the tail's;
    under PRIMARY's shells, every shell with --e2e."""
    plug = copytree(Path(PLUGIN_P), tmp_path / "plug")
    hj = plug / "scripts" / "hookjson.py"
    write(hj, hj.read_text() + "\n\ndef parse(data):\n    raise RuntimeError('boom')\n")
    env = dict(_env(hook_python, wiki), CLAUDE_PLUGIN_ROOT=posix(plug))
    for kind, name, exe in [p.values for p in shells("crash") if e2e or p.values[1] in PRIMARY]:
        r = _hook(run, kind, exe, _guard_line(kind), env, _input("ls", wiki))
        assert r.rc == 2, (name, r)
        assert b"guard.py failed (RuntimeError); refusing (fail closed)." in r.err, (name, r)
        assert NO_PYTHON in r.err, (name, r)


def _plugin_free(data):
    """data with the plugin path, in any drive-letter case, as @PLUGIN@."""
    p = re.escape(PLUGIN_P.encode())
    if IS_WIN:
        p = b"(?i:" + p[:1] + b")" + p[1:]
    return re.sub(p, b"@PLUGIN@", data)


def _session_lines(part):
    hooks = [h for e, _, h in hooks_entries() if e == "SessionStart" and h["command"].endswith(" " + part)]
    assert len(hooks) == 1
    return hooks[0]


@pytest.mark.parametrize("kind,name,exe", shells("session-start"))
def test_session_start_hook(kind, name, exe, run, wiki, hook_python):
    """Each schema part through its SessionStart line: the same JSON bytes
    as in-process (ASCII, non-ASCII text escaped; no CR), exit 0, nothing
    on stderr. The status line with the client's input: nothing for a
    resumed session, the JSON for a new one (stdin reaches the hook)."""
    for part in session_start.SCHEMA_PARTS:
        want = call_main(session_start.main, [part])
        assert want.rc == 0 and b"\\u" in want.out and b"\r" not in want.out
        r = _hook(run, kind, exe, _session_lines(part)[kind], _env(hook_python, wiki))
        assert (r.rc, r.err) == (0, b""), r
        assert _plugin_free(r.out) == _plugin_free(want.out)
    line = _session_lines("status")[kind]
    write(wiki / "raw" / "sync-log.md", "# Sync log\n\nlast_checked_notes: never\n")
    resume = (TESTS / "fixtures" / "clients" / "copilot-session-start-resume.json").read_bytes()
    r = _hook(run, kind, exe, line, _env(hook_python, wiki), resume)
    assert (r.rc, r.out, r.err) == (0, b"", b""), r
    r = _hook(run, kind, exe, line, _env(hook_python, wiki), resume.replace(b'"resume"', b'"new"'))
    assert r.rc == 0, r
    ctx = json.loads(r.out)
    assert ctx["additionalContext"] == ctx["hookSpecificOutput"]["additionalContext"]
    assert "- notes: never checked" in ctx["additionalContext"]
    # In a cloud session (the variable crosses the process boundary): an
    # off wiki gets the stop line in place of the sync status, an on one
    # the sync status.
    cloud = dict(_env(hook_python, wiki), CLAUDE_CODE_REMOTE="true")
    r = _hook(run, kind, exe, line, cloud, resume.replace(b'"resume"', b'"new"'))
    assert r.rc == 0 and r.err == b"", r
    assert json.loads(r.out)["additionalContext"].startswith("Cloud sessions are off for this wiki (no committed")
    cloud_on(wiki)
    r = _hook(run, kind, exe, line, cloud, resume.replace(b'"resume"', b'"new"'))
    assert r.rc == 0 and "- notes: never checked" in json.loads(r.out)["additionalContext"], r


@pytest.mark.checks("hooks-e2e/real-python")
def test_real_python(run, wiki):
    """The guard's line with the real `py -3` (Windows) or `python3`, no
    shim: bash (Git Bash on Windows) and, on Windows, pwsh."""
    if shutil.which("py" if IS_WIN else "python3") is None:
        pytest.fail("%s not on PATH: the hooks need it" % INTERP)
    env = _env(None, wiki, None)
    r = _hook(run, "command", BASH, hooks_guard_command(), env, _input("git push", wiki))
    assert guard_verdict(r)[0] == "deny", r
    if IS_WIN:
        r = _hook(run, "powershell", shutil.which("pwsh"), hooks_powershell_command(), env, _input("git push", wiki))
        assert guard_verdict(r)[0] == "deny", r
