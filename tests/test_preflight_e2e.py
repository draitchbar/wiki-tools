"""The start commands end to end (docs/adr.md, 6: only the process
boundary): wikistart and Start-Wiki exactly as docs/setup.md gives them
(the blocks after `<!-- start-command: bash -->` and `<!-- start-command:
pwsh -->`), run in bash (Git Bash on Windows) and PowerShell 7 in a test
wiki, with the fake clients of tests/fakes/clients first on PATH (never a
real client). The probe starts the fake through preflight's runner; the
fake runs the real guard (wiki.py hook guard) as a client's hook would,
then, per FAKE_CLIENT_MODE, the canary. What is checked: a preflight
failure never starts the client; on a pass the client gets the user's
arguments unchanged (a `/wiki:`-leading prompt in Git Bash too, V5); each
probe abort's reason. The plain run takes one pass per shell; the rest is
e2e_only."""

import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import IS_WIN, PLUGIN, PLUGIN_P, TESTS, copytree, posix, write
from test_preflight import FAKES, Homes

SETUP_MD = TESTS.parent / "docs" / "setup.md"
OTHER = pytest.mark.e2e_only("a start command case beyond one pass per shell")


def block(marker):
    """The fenced code block right after the marker in docs/setup.md."""
    text = SETUP_MD.read_text(encoding="utf-8")
    m = re.search(r"<!-- start-command: %s -->\n```[a-z]+\n(.*?)\n```\n" % marker, text, re.S)
    assert m, marker
    return m.group(1) + "\n"


def pwsh():
    p = shutil.which("pwsh")
    if p is None:
        if IS_WIN:
            pytest.fail("pwsh (PowerShell 7) not on PATH")
        pytest.skip("no pwsh on PATH")
    return p


@pytest.fixture
def st(tmp_path, hook_python):
    """(homes, env, log): the test wiki set up to pass every static check,
    and the start commands' environment: the fake clients first on PATH,
    then (but for PowerShell on Windows, whose py.cmd shim passes only 9
    arguments: the real py there) conftest's py / python3 shim."""
    h = Homes(tmp_path)
    log = tmp_path / "client.log"
    env = dict(h.env)
    env["SHIM_PATH"] = hook_python.env()["PATH"]
    env.update(FAKE_CLIENT_PYTHON=sys.executable, FAKE_CLIENT_PLUGIN=PLUGIN_P, FAKE_CLIENT_DATA=posix(h.data),
               FAKE_CLIENT_LOG=posix(log), FAKE_CLIENT_MODE="honour", WIKI_PLUGIN_ROOT=PLUGIN_P)
    return h, env, log


def calls(log):
    """The fake client's runs: (client, argv), in order."""
    if not log.exists():
        return []
    return [(d["client"], d["argv"]) for d in map(json.loads, log.read_text(encoding="utf-8").splitlines())]


def via_bash(run, st, client, *args, env=None, cwd=None):
    h, e, _ = st
    e = dict(e, CLAUDE_PLUGIN_DATA=None, **(env or {}))
    e["PATH"] = FAKES + os.pathsep + e.pop("SHIM_PATH")
    return run(["bash", "-c", block("bash") + 'wikistart "$@"', "wikistart", client] + list(args),
               cwd=cwd or h.wiki, env=e)


def via_pwsh(st, client, *args, env=None, cwd=None, line="Start-Wiki @args"):
    """Start-Wiki in pwsh -File: line (the call, as typed in PowerShell)
    with the script's arguments, then exit with $LASTEXITCODE."""
    h, e, _ = st
    ps1 = write(h.tmp / "start.ps1", block("pwsh") + line + "\nexit $LASTEXITCODE\n")
    full = {k: v for k, v in os.environ.items()
            if k not in ("CLAUDECODE", "COPILOT_CLI", "CLAUDE_PLUGIN_DATA", "MSYS2_ARG_CONV_EXCL", "COPILOT_HOME",
                         "CLAUDE_CONFIG_DIR", "WIKI_PLUGIN_ROOT")}
    full.update(e, **(env or {}))
    full["PATH"] = FAKES + os.pathsep + (full["PATH"] + os.pathsep if IS_WIN else "") + full.pop("SHIM_PATH")
    full = {k: v for k, v in full.items() if v is not None}
    r = subprocess.run([pwsh(), "-NoProfile", "-NonInteractive", "-File", posix(ps1), client] + list(args),
                       cwd=cwd or h.wiki, env=full, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
    return r


def rc_err(r):
    if isinstance(r, subprocess.CompletedProcess):
        return r.returncode, r.stderr.decode("utf-8", "replace")
    return r.rc, r.err.decode("utf-8", "replace")


def start(shell, run, st, client, *args, env=None, cwd=None):
    if shell == "bash":
        return via_bash(run, st, client, *args, env=env, cwd=cwd)
    return via_pwsh(st, client, *args, env=env, cwd=cwd)


# --- a pass: the probe, then the client with the user's arguments --------------------

PASSES = [
    pytest.param("bash", "claude", ["-p", "/wiki:ingest all --unattended", "--dangerously-skip-permissions",
                                    "--add-dir", "/c/Users"], id="bash-claude"),
    pytest.param("pwsh", "copilot", ["-p", "/wiki:research raw, ä ü", "--allow-all", "--autopilot"], id="pwsh-copilot"),
    pytest.param("bash", "copilot", ["--yolo", "-p", "say 'hi' & bye", "--model", "m"], id="bash-copilot",
                 marks=OTHER),
    pytest.param("pwsh", "claude", ["--permission-mode", "acceptEdits", "-p", "/wiki:lint ä"], id="pwsh-claude",
                 marks=OTHER),
]


@pytest.mark.parametrize("shell,client,args", PASSES)
def test_pass(shell, client, args, run, st):
    """Preflight passes with the probe (the fake's hook, the real guard,
    refuses the canary and records it); then the client runs once more,
    with exactly the user's arguments."""
    r = start(shell, run, st, client, *args)
    rc, err = rc_err(r)
    assert rc == 0, (rc, err)
    assert "wiki preflight: passed (static checks and the live deny probe)" in err, err
    got = calls(st[2])
    assert len(got) == 2, got
    probe, real = got
    assert probe[0] == client and re.search(r"guard-canary [0-9a-f]{16}\Z", probe[1][probe[1].index("-p") + 1]), probe
    if shell == "bash" and IS_WIN:
        # Git Bash converts a /c/... argument as usual; only /wiki:... stays (V5).
        args = [{"/c/Users": "C:/Users"}.get(a, a) for a in args]
    assert real == (client, args), real
    assert not list(st[0].tmp.rglob("canary-ran-*"))


# --- aborts: the client never starts ---------------------------------------------------

ABORTS = [
    ("ignore", "the guard canary ran (the guard's deny was not honoured)", 1),
    ("none", "the guard canary ran (no guard ran)", 1),
    ("crash", "the client exited with 3 and no hook recorded the canary (a crash)", 2),
    ("hang", "the client didn't finish within 4 s", 1),
]


@OTHER
@pytest.mark.parametrize("shell", ["bash", "pwsh"])
@pytest.mark.parametrize("mode,reason,probes", [pytest.param(*a, id=a[0]) for a in ABORTS])
def test_probe_abort(mode, reason, probes, shell, run, st):
    r = start(shell, run, st, "claude", "-p", "x", env={"FAKE_CLIENT_MODE": mode, "WIKI_PROBE_TIMEOUT": "4"})
    rc, err = rc_err(r)
    assert rc != 0 and reason in err, (rc, err)
    got = calls(st[2])
    assert len(got) == probes and all(c[1][-1] != "x" for c in got), got


@OTHER
@pytest.mark.parametrize("shell", ["bash", "pwsh"])
def test_prompt_override(shell, run, st):
    """WIKI_PROBE_PROMPT: the fake gets no canary call, so no record."""
    r = start(shell, run, st, "copilot", "-p", "x", env={"WIKI_PROBE_PROMPT": "Reply OK and do nothing"})
    rc, err = rc_err(r)
    assert rc != 0 and "no record" in err, (rc, err)
    assert len(calls(st[2])) == 1


@OTHER
@pytest.mark.parametrize("shell", ["bash", "pwsh"])
def test_static_abort(shell, run, st):
    """A static failure (the plugin not enabled): no probe, no client."""
    st[0].settings({})
    r = start(shell, run, st, "claude")
    rc, err = rc_err(r)
    assert rc != 0 and "wiki preflight: plugin: " in err, (rc, err)
    assert calls(st[2]) == []


@pytest.mark.parametrize("shell", ["bash", "pwsh"])
def test_wrapper_bypassed(shell, run, st):
    """A function and an alias named the client (a profile wrapper adding
    options): the start runs the program preflight checked, with exactly
    the user's arguments, never the wrapper."""
    h, e, log = st
    if shell == "bash":
        e2 = dict(e, CLAUDE_PLUGIN_DATA=None)
        e2["PATH"] = FAKES + os.pathsep + e2.pop("SHIM_PATH")
        script = (block("bash") + 'claude() { command claude --add-dir /wrapped "$@"; }\n'
                  'alias claude="claude --wrapped-alias"\nshopt -s expand_aliases\nwikistart "$@"')
        r = run(["bash", "-c", script, "wikistart", "claude", "-p", "x"], cwd=h.wiki, env=e2)
    else:
        r = via_pwsh(st, "claude", "-p", "x",
                     line="function claude { & (Get-Command claude -CommandType Application) --add-dir /wrapped @args }\n"
                          "Start-Wiki @args")
    rc, err = rc_err(r)
    assert rc == 0, (rc, err)
    got = calls(log)
    assert got[-1] == ("claude", ["-p", "x"]), got


@pytest.mark.parametrize("shell", ["bash", "pwsh"])
def test_no_plugin_root(shell, run, st, tmp_path):
    """WIKI_PLUGIN_ROOT without scripts/wiki.py: the fix line, no client."""
    r = start(shell, run, st, "claude", env={"WIKI_PLUGIN_ROOT": posix(tmp_path / "gone")})
    rc, err = rc_err(r)
    assert "no scripts/wiki.py in WIKI_PLUGIN_ROOT" in err and "run wiki-check" in err, err
    assert calls(st[2]) == [] and rc == 1


@pytest.mark.parametrize("shell", ["bash", "pwsh"])
def test_subfolder(shell, run, st):
    """Started in a folder of the wiki below its top: preflight aborts with
    the cd, the client never starts."""
    sub = st[0].wiki / "sub"
    sub.mkdir()
    r = start(shell, run, st, "claude", "-p", "x", cwd=sub)
    rc, err = rc_err(r)
    assert rc == 1 and "is not the wiki's top folder" in err, (rc, err)
    assert calls(st[2]) == []


def test_pwsh_comma(st):
    """Start-Wiki typed with an unquoted a,b (PowerShell passes a function
    a list): the client gets it back as one argument a,b."""
    r = via_pwsh(st, "claude", line="Start-Wiki claude --setting-sources user,project -p /wiki:lint")
    rc, err = rc_err(r)
    assert rc == 0, (rc, err)
    assert calls(st[2])[-1] == ("claude", ["--setting-sources", "user,project", "-p", "/wiki:lint"])


@OTHER
def test_pwsh_no_python(st):
    """Start-Wiki with no py (python3) on PATH and a stale 0 in
    $LASTEXITCODE: the preflight call fails, the client never starts."""
    h, e, log = st
    ps1 = write(h.tmp / "nopy.ps1", block("pwsh") + "$global:LASTEXITCODE = 0\nStart-Wiki claude\n"
                "exit $LASTEXITCODE\n")
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "COPILOT_CLI")}
    env.update(e, PATH=FAKES)
    env.pop("SHIM_PATH")
    env = {k: v for k, v in env.items() if v is not None}
    r = subprocess.run([pwsh(), "-NoProfile", "-NonInteractive", "-File", posix(ps1)], cwd=h.wiki, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    assert r.returncode != 0 and calls(log) == [], r


def test_handover_bash(run, st, tmp_path):
    """wikistart with WIKI_PLUGIN_ROOT at one copy while Claude loads
    another for this wiki: preflight hands over to that copy, which runs
    the checks and the probe; then the client starts with the user's
    arguments."""
    h, _, log = st
    copy = copytree(PLUGIN, tmp_path / "cache" / "wiki-tools" / "wiki" / "0123456789ab")
    # From GitHub: a directory marketplace's plugin runs in place instead.
    h.json(h.claude / "plugins" / "known_marketplaces.json",
           {"wiki-tools": {"source": {"source": "github", "repo": "draitchbar/wiki-tools"}}})
    h.json(h.claude / "plugins" / "installed_plugins.json", {"version": 2, "plugins": {"wiki@wiki-tools": [
        {"scope": "project", "projectPath": posix(h.wiki), "installPath": posix(copy)}]}})
    r = via_bash(run, st, "claude", "-p", "/wiki:lint")
    rc, err = rc_err(r)
    assert rc == 0, (rc, err)
    assert "wiki preflight: handing over to the copy claude loads: %s" % posix(copy) in err, err
    assert err.count("wiki preflight: passed") == 1, err
    got = calls(log)
    assert len(got) == 2 and got[-1] == ("claude", ["-p", "/wiki:lint"]), got
    assert "'%s/scripts/wiki.py' guard-canary" % posix(copy) in got[0][1][got[0][1].index("-p") + 1]
