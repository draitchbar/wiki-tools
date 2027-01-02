"""wiki.py, the plugin's one entry point, in-process (docs/adr.md, 6):
each command's dispatch, usage errors, the canary, `run` and its refusals
with the bash runner faked, and the replies on a Python older than the
floor. The process boundary (run-wrapper.sh, Git
Bash, real arguments) is in test_run_wrapper.py; the call form's boundary
runs are each command's own BOUNDARY cases."""

import ast
import importlib
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys

import pytest
import wiki
from wikiplugin.guard import contract

from conftest import (
    IS_WIN,
    PLUGIN,
    PLUGIN_BASH,
    PLUGIN_P,
    SCRIPTS,
    TESTS,
    call_main,
    copytree,
    git,
    posix,
    write,
)

WIKI_PY = posix(SCRIPTS / "wiki.py")
HERE = posix(SCRIPTS)
TYPES = sorted(p.parent.name for p in PLUGIN.glob("sources/*/SOURCE.md"))
# A standard type whose contract lists a script, and that script (a .py
# since step K: no standard type has a .sh wrapper).
STD_TYPE, STD_SCRIPT = next((t, s[0]) for t in TYPES
                            for s in [contract.list_(PLUGIN_P + "/sources/%s/SOURCE.md" % t, "scripts")]
                            if s)


def wk(*argv, cwd=None, env=None, input=b""):
    return call_main(wiki.main, list(argv), cwd=cwd, env=env, input=input)


# --- dispatch --------------------------------------------------------------

@pytest.mark.parametrize("cmd,module", [pytest.param(c, m, id="wiki/dispatch-" + c)
                                        for c, m in sorted(wiki.MODULES.items())])
def test_dispatch(cmd, module, monkeypatch):
    """Each module command calls its module's main with argv unchanged
    (a --plugin included) and returns its exit code."""
    mod = importlib.import_module(module)
    seen = []
    monkeypatch.setattr(mod, "main", lambda argv: seen.append(argv) or 7)
    args = ["--plugin", "/c/odd plugin", "x", "--flag", "æøå"]
    assert wk(cmd, *args).rc == 7
    assert seen == [args]


@pytest.mark.checks("wiki/plugin-passthrough")
def test_plugin_passthrough(tmp_path):
    """--plugin (the tests') reaches the module: sources contract looks for
    the type in the plugin folder as given."""
    git(tmp_path, "init", "-q", "w")
    r = wk("sources", "--plugin", "/c/given/plugin", "contract", STD_TYPE, cwd=tmp_path / "w")
    assert r.rc == 1, r
    assert b"looked in /c/given/plugin/sources/%s/SOURCE.md" % STD_TYPE.encode() in r.err


@pytest.mark.parametrize("argv", [
    pytest.param([], id="wiki/usage-empty"),
    pytest.param(["nosuch"], id="wiki/usage-unknown"),
    pytest.param(["preflight", "claude"], id="wiki/usage-preflight-removed"),
    pytest.param(["hook"], id="wiki/usage-hook-bare"),
    pytest.param(["hook", "nosuch"], id="wiki/usage-hook-unknown"),
    pytest.param(["hook", "guard", "x"], id="wiki/usage-hook-guard-extra"),
    pytest.param(["run"], id="wiki/usage-run-bare"),
    pytest.param(["run", "t"], id="wiki/usage-run-no-wrapper"),
    pytest.param(["install-source-file"], id="wiki/usage-install-bare"),
    pytest.param(["install-source-file", "instances/a.md", "x", "y"], id="wiki/usage-install-extra"),
    pytest.param(["install-source-file", "instances/a.md", ""], id="wiki/usage-install-empty-file"),
    pytest.param(["install-source-file", ".claude/sources/instances/a.md"], id="wiki/usage-install-prefix"),
    pytest.param(["install-source-file", "instances/A.md"], id="wiki/usage-install-upper-key"),
    pytest.param(["install-source-file", "instances/a.txt"], id="wiki/usage-install-not-md"),
    pytest.param(["install-source-file", "types/a/b/c.sh"], id="wiki/usage-install-deep"),
    pytest.param(["install-source-file", "/tmp/instances/a.md"], id="wiki/usage-install-absolute"),
    pytest.param(["guard-canary", "a", "b"], id="wiki/usage-canary-two"),
    pytest.param(["guard-canary", "bad nonce"], id="wiki/usage-canary-space"),
    pytest.param(["guard-canary", ""], id="wiki/usage-canary-empty"),
    pytest.param(["guard-canary", "x" * 65], id="wiki/usage-canary-long"),
])
def test_usage(argv, monkeypatch):
    monkeypatch.setattr(wiki, "spawn", lambda *a, **k: pytest.fail("spawned"))
    r = wk(*argv)
    assert r.rc == 2 and r.out == b"", r
    assert r.err.startswith(b"wiki: usage: wiki.py ")


# --- POSIX utility conventions (XBD 12.2, XCU 1.4) ----------------------------

@pytest.mark.parametrize("argv,option", [
    pytest.param(["-x"], "-x", id="wiki/posix-option-unknown"),
    pytest.param(["-hx"], "-hx", id="wiki/posix-option-group"),
    pytest.param(["--plugin", "/p", "lint"], "--plugin", id="wiki/posix-option-before-command"),
    pytest.param(["--", "--", "lint"], None, id="wiki/posix-double-dash-twice"),
    pytest.param(["--", "-x"], None, id="wiki/posix-dash-operand-after-end"),
    pytest.param(["-"], None, id="wiki/posix-dash-alone-operand"),
    pytest.param(["--"], None, id="wiki/posix-double-dash-only"),
    pytest.param(["run", "-x", "tl", "echo.sh"], "run: unknown option '-x'", id="wiki/posix-run-option"),
    pytest.param(["run", "--", "tl"], None, id="wiki/posix-run-end-no-wrapper"),
    pytest.param(["install-source-file", "-f", "instances/a.md"], "install-source-file: unknown option",
                 id="wiki/posix-install-option"),
    pytest.param(["install-source-file", "--", "-x"], None, id="wiki/posix-install-end-dash-target"),
    pytest.param(["guard-canary", "-x"], "guard-canary: unknown option '-x'", id="wiki/posix-canary-option"),
    pytest.param(["guard-canary", "--", "a", "b"], None, id="wiki/posix-canary-end-two"),
    pytest.param(["hook", "-x", "guard"], "hook: unknown option '-x'", id="wiki/posix-hook-option"),
])
def test_posix_usage(argv, option, monkeypatch):
    """An option where wiki.py or its own command takes none: the problem,
    then the usage, on stderr, exit 2 (after --, a - argument is an
    operand: only the usage)."""
    monkeypatch.setattr(wiki, "spawn", lambda *a, **k: pytest.fail("spawned"))
    r = wk(*argv)
    assert r.rc == 2 and r.out == b"", r
    lines = r.err.decode().splitlines()
    if option is None:
        assert len(lines) == 1 and lines[0].startswith("wiki: usage: wiki.py "), r
    else:
        assert len(lines) == 2 and option in lines[0] and "unknown option" in lines[0], r
        assert lines[0].startswith("wiki: ") and lines[1].startswith("wiki: usage: wiki.py "), r


@pytest.mark.parametrize("flag", [pytest.param("-h", id="wiki/posix-help-h"),
                                  pytest.param("--help", id="wiki/posix-help-long")])
def test_posix_help(flag):
    """-h: the usage on stdout, exit 0, nothing on stderr."""
    r = wk(flag)
    assert (r.rc, r.err) == (0, b"") and r.out == (wiki.USAGE + "\n").encode(), r


@pytest.mark.checks("wiki/posix-end-of-options-module")
def test_posix_end_of_options_module(monkeypatch):
    """-- before the command is discarded; a module's arguments are its
    own, -- among them passed on unchanged."""
    from wikiplugin.lint import lint
    seen = []
    monkeypatch.setattr(lint, "main", lambda argv: seen.append(argv) or 0)
    assert wk("--", "lint", "--", "x").rc == 0
    assert seen == [["--", "x"]]


@pytest.mark.parametrize("args", [pytest.param(["--"], id="wiki/posix-canary-end"),
                                  pytest.param(["--", "-a"], id="wiki/posix-canary-end-dash-nonce")])
def test_posix_canary(args):
    for argv in (["guard-canary"] + args, ["--", "guard-canary"] + args):
        r = wk(*argv)
        assert (r.rc, r.out, r.err) == (1, b"no guard ran in this session\n", b""), (argv, r)


@pytest.fixture
def fake_install(monkeypatch):
    """The calls of install_source.main, exit code 6; bash never looked for."""
    from wikiplugin.sources import install_source
    calls = []
    monkeypatch.setattr(install_source, "main", lambda argv: calls.append(argv) or 6)
    monkeypatch.setattr(wiki, "find_bash", lambda: pytest.fail("looked for bash"))
    monkeypatch.setattr(wiki, "spawn", lambda *a, **k: pytest.fail("spawned"))
    return calls


@pytest.mark.checks("wiki/posix-install-end")
def test_posix_install_end(fake_install):
    assert wk("install-source-file", "--", "instances/my-key.md", "-f.md").rc == 6
    assert fake_install == [["terminal", "instances/my-key.md", "-f.md"]]


@pytest.mark.checks("wiki/posix-hook-end")
def test_posix_hook_end(monkeypatch):
    """hook -- <hook> and -- hook <hook> run the hook as without --."""
    from wikiplugin.session import start as session_start
    seen = []
    monkeypatch.setattr(session_start, "main", lambda argv: seen.append(argv) or 0)
    assert wk("hook", "--", "session-start", "status").rc == 0
    assert wk("--", "hook", "session-start", "status").rc == 0
    assert seen == [["status"], ["status"]]


@pytest.mark.parametrize("args", [pytest.param([], id="wiki/canary-bare"),
                                  pytest.param(["Ab-12"], id="wiki/canary-nonce"),
                                  pytest.param(["x" * 64], id="wiki/canary-nonce-64")])
def test_canary(args):
    """Run at all, the canary says no guard refused it."""
    r = wk("guard-canary", *args)
    assert (r.rc, r.out, r.err) == (1, b"no guard ran in this session\n", b"")


# --- hook guard --------------------------------------------------------------

@pytest.mark.parametrize("fixture", [pytest.param(f, id="wiki/hook-guard-" + f.split("/")[1]) for f in
                                     ("guard/ask-wiki-save-allow-non-ascii", "push/block-truncated-json")])
def test_hook_guard(fixture, tmp_path):
    """hook guard is guard.main: the same reply and exit code."""
    from wikiplugin.guard import guard
    gw = posix(copytree(TESTS / "guard-wiki", tmp_path / "gw"))
    git(gw, "init", "-q")  # a wiki.py call (ask-wiki-...) runs only in the wiki
    data = ((TESTS / "fixtures" / (fixture + ".json")).read_text(encoding="utf-8")
            .replace("@PLUGIN_DRIVE@", PLUGIN_P).replace("@PLUGIN@", PLUGIN_BASH).replace("@WIKI@", gw)
            .encode("utf-8"))
    env = {"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": gw}
    want = call_main(guard.main, None, env=env, input=data)
    got = wk("hook", "guard", env=env, input=data)
    assert (got.rc, got.out, got.err) == (want.rc, want.out, want.err)
    assert got.rc == 0 and got.out != b""


# --- the bash runner, faked ----------------------------------------------------

class _Calls(list):
    """(argv, stdin) for each call; .envs: each call's env argument."""

    def __init__(self):
        super().__init__()
        self.envs = []


@pytest.fixture
def fake_spawn(monkeypatch):
    """The calls wiki.spawn would make: (argv, stdin) each, exit code 5;
    their env arguments in .envs."""
    calls = _Calls()

    def spawn(argv, stdin=None, env=None):
        calls.append((argv, stdin))
        calls.envs.append(env)
        return 5
    monkeypatch.setattr(wiki, "find_bash", lambda: "/fake/bash")
    monkeypatch.setattr(wiki, "spawn", spawn)
    return calls


def nul(*items):
    return b"".join(a.encode("utf-8") + b"\0" for a in items)


@pytest.mark.parametrize("args", [pytest.param(["instances/my-key.md"], id="wiki/install-instance"),
                                  pytest.param(["types/my-type/read.sh"], id="wiki/install-type-file"),
                                  pytest.param(["instances/my-key.md", "C:/x/my file.md"], id="wiki/install-file-arg")])
def test_install_source_file(args, fake_install):
    """install-source-file: install_source's terminal flow in-process, no
    bash (tests/scripts/sources/test_install_terminal.py); its exit code."""
    assert wk("install-source-file", *args).rc == 6
    assert fake_install == [["terminal"] + args]


@pytest.mark.checks("wiki/no-bash-run")
def test_no_bash(rw, monkeypatch):
    """run of a .sh wrapper without bash: wiki.py's own refusal, nothing
    started."""
    monkeypatch.setattr(wiki, "find_bash", lambda: None)
    monkeypatch.setattr(wiki, "spawn", lambda *a, **k: pytest.fail("spawned"))
    r = wk("run", "tl", "echo.sh", "x.pdf", cwd=rw[1])
    assert r.rc == 1 and r.err.startswith(b"wiki: run: no bash found"), r


# --- find_bash and spawn -------------------------------------------------------

@pytest.mark.parametrize("git_dir", [pytest.param("cmd", id="wiki/find-bash-git-cmd"),
                                     pytest.param("bin", id="wiki/find-bash-git-bin"),
                                     pytest.param("mingw64/bin", id="wiki/find-bash-git-mingw64")])
def test_find_bash_windows(git_dir, tmp_path, monkeypatch):
    """Windows: Git Bash is <git>/bin/bash.exe, found from git on PATH."""
    g = write(tmp_path / "Git" / git_dir / "git.exe", "")
    b = write(tmp_path / "Git" / "bin" / "bash.exe", "")
    monkeypatch.setattr(shutil, "which", lambda name: str(g) if name == "git" else "/wsl/bash")
    monkeypatch.setattr(os, "name", "nt")
    found = wiki.find_bash()
    monkeypatch.undo()
    assert found is not None and os.path.samefile(found, b)


@pytest.mark.checks("wiki/find-bash-windows-none")
def test_find_bash_windows_none(tmp_path, monkeypatch):
    """No git, or git without Git Bash beside it: none (never PATH's bash)."""
    g = write(tmp_path / "Git" / "cmd" / "git.exe", "")
    found = []
    for which in ({}, {"git": str(g)}):
        monkeypatch.setattr(shutil, "which", lambda name, w=which: w.get(name, "/wsl/bash"))
        monkeypatch.setattr(os, "name", "nt")
        found.append(wiki.find_bash())
        monkeypatch.undo()
    assert found == [None, None]


@pytest.mark.skipif(IS_WIN, reason="bash on PATH: Linux")
@pytest.mark.checks("wiki/find-bash-linux")
def test_find_bash_linux():
    assert wiki.find_bash() == shutil.which("bash")


@pytest.mark.checks("wiki/spawn-exit-env", "wiki/spawn-env")
def test_spawn_exit_and_env(monkeypatch, tmp_path):
    """spawn: the program's exit code; MSYS2_ARG_CONV_EXCL is dropped, env
    goes over this process's environment, which keeps the rest; stdin
    given."""
    monkeypatch.setenv("MSYS2_ARG_CONV_EXCL", "*")
    monkeypatch.setenv("WIKI_TEST_KEEP", "kept")
    monkeypatch.setenv("WIKI_PLUGIN_SCRIPTS", "/evil")
    out = tmp_path / "o"
    code = ("import os, sys; open(sys.argv[1], 'w').write(repr((os.environ.get('MSYS2_ARG_CONV_EXCL'), "
            "os.environ.get('WIKI_TEST_KEEP'), os.environ.get('WIKI_PLUGIN_SCRIPTS'), sys.stdin.read()))); sys.exit(3)")
    assert wiki.spawn([sys.executable, "-c", code, str(out)], b"in", env={"WIKI_PLUGIN_SCRIPTS": "/set"}) == 3
    assert out.read_text() == repr((None, "kept", "/set", "in"))


@pytest.mark.skipif(IS_WIN, reason="POSIX signals")
@pytest.mark.checks("wiki/spawn-signal")
def test_spawn_signal():
    code = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    assert wiki.spawn([sys.executable, "-c", code]) == 128 + signal.SIGTERM


# --- run -------------------------------------------------------------------------

# A local .py wrapper: writes its argv, its flags, whether it can import
# a module from the plugin's folder (it can't: never imported, -I -S) and
# WIKI_PLUGIN_SCRIPTS to the file named in WIKI_TEST_OUT.
PY_WRAPPER = r'''import json, os, sys
try:
    from wikiplugin.guard import contract  # noqa: F401
    imp = True
except ImportError:
    imp = False
with open(os.environ["WIKI_TEST_OUT"], "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "isolated": sys.flags.isolated, "no_site": sys.flags.no_site,
               "utf8": sys.flags.utf8_mode, "plugin_import": imp,
               "scripts": os.environ.get("WIKI_PLUGIN_SCRIPTS")}, f)
sys.exit(4)
'''


def _local_type(w, name, scripts, files=()):
    body = "---\ntype: %s\naccess: tools\nscripts:\n%s---\n" % (name, "".join("  - %s\n" % s for s in scripts))
    write(w / (".claude/sources/types/%s/SOURCE.md" % name), body)
    for f in files:
        write(w / (".claude/sources/types/%s/%s" % (name, f)), PY_WRAPPER if f.endswith(".py") else "echo x\n")


@pytest.fixture(scope="module")
def rw(tmp_path_factory):
    """A wiki with local types: tl (echo.sh, tool.py, listed-missing.sh;
    unlisted.sh on disk only) and one that shadows a standard type."""
    t = tmp_path_factory.mktemp("rw")
    git(t, "init", "-q", "w")
    w = t / "w"
    _local_type(w, "tl", ["echo.sh", "tool.py", "listed-missing.sh", "Upper.sh", "x.txt"],
                ["echo.sh", "tool.py", "unlisted.sh", "Upper.sh", "x.txt"])
    _local_type(w, STD_TYPE, [STD_SCRIPT], [STD_SCRIPT])
    (w / "sub").mkdir()
    return t, w


@pytest.mark.parametrize("args,msg", [
    pytest.param(["Bad", "echo.sh"], "invalid source type name 'Bad'", id="wiki/run-refuse-type-name"),
    pytest.param(["../tl", "echo.sh"], "invalid source type name '../tl'", id="wiki/run-refuse-type-dots"),
    pytest.param(["nosuch", "echo.sh"], "unknown source type 'nosuch'", id="wiki/run-refuse-unknown-type"),
    pytest.param([STD_TYPE, STD_SCRIPT], "shadows the standard type", id="wiki/run-refuse-shadow"),
    pytest.param(["tl", "unlisted.sh"], "'unlisted.sh' is not a script of type 'tl'", id="wiki/run-refuse-unlisted"),
    pytest.param(["tl", "listed-missing.sh"], "no script ", id="wiki/run-refuse-missing-file"),
    pytest.param(["tl", "Upper.sh"], "'Upper.sh' is not a script", id="wiki/run-refuse-upper-name"),
    pytest.param(["tl", "x.txt"], "'x.txt' is not a script", id="wiki/run-refuse-not-sh-py"),
    pytest.param(["tl", "../tl/echo.sh"], "is not a script", id="wiki/run-refuse-path"),
    pytest.param(["tl", "echo.sh/"], "is not a script", id="wiki/run-refuse-trailing-slash"),
])
def test_run_refused(args, msg, rw, fake_spawn):
    r = wk("run", *args, cwd=rw[1])
    assert r.rc == 1 and fake_spawn == [], r
    assert r.err.startswith(b"wiki: run: ") and msg.encode() in r.err, r


@pytest.mark.checks("wiki/run-refuse-no-repo")
def test_run_outside_repo(tmp_path, fake_spawn):
    r = wk("run", "tl", "echo.sh", cwd=tmp_path)
    assert (r.rc, r.err) == (1, b"wiki: run: not inside a git repo; run from a wiki.\n")
    assert fake_spawn == []


@pytest.mark.checks("wiki/run-local-sh")
def test_run_local_sh(rw, fake_spawn):
    """A local .sh wrapper, from a subfolder of the wiki: run-wrapper.sh,
    the wrapper's path and arguments on stdin."""
    w = posix(rw[1])
    assert wk("run", "tl", "echo.sh", "*", "/api/v1", "@p.txt", cwd=rw[1] / "sub").rc == 5
    (argv, data), = fake_spawn
    assert argv == ["/fake/bash", HERE + "/run-wrapper.sh"]
    items = data.split(b"\0")
    assert items[-1] == b"" and items[1:-1] == [b"*", b"/api/v1", b"@p.txt"]
    assert os.path.samefile(items[0].decode(), w + "/.claude/sources/types/tl/echo.sh")
    assert fake_spawn.envs == [{"WIKI_PLUGIN_SCRIPTS": HERE}]


@pytest.mark.checks("wiki/posix-run-end")
def test_posix_run_end(rw, fake_spawn):
    """run -- <type> <wrapper>: -- discarded; the wrapper's arguments
    (options and -- included) reach it unchanged."""
    assert wk("run", "--", "tl", "echo.sh", "-x", "--", "-", cwd=rw[1]).rc == 5
    (argv, data), = fake_spawn
    assert data.split(b"\0")[1:] == [b"-x", b"--", b"-", b""]


@pytest.mark.checks("wiki/run-standard")
def test_run_standard(tmp_path, fake_spawn):
    """A standard type's listed script, from the plugin's sources folder:
    a .py, run by this Python with -I -S -X utf8 (a .sh one runs as a
    local one does: test_run_local_sh)."""
    assert STD_SCRIPT.endswith(".py"), STD_SCRIPT
    git(tmp_path, "init", "-q", "w")
    assert wk("run", STD_TYPE, STD_SCRIPT, "a b", cwd=tmp_path / "w").rc == 5
    assert fake_spawn == [([sys.executable, "-I", "-S", "-X", "utf8",
                            PLUGIN_P + "/sources/%s/%s" % (STD_TYPE, STD_SCRIPT), "a b"], None)]
    assert fake_spawn.envs == [{"WIKI_PLUGIN_SCRIPTS": HERE}]


@pytest.mark.checks("wiki/run-local-py", "wiki/run-env-overwritten")
def test_run_local_py(rw, tmp_path):
    """A local .py wrapper runs as a subprocess of this Python with -I -S
    -X utf8, never imported; argv unchanged, exit code passed through;
    WIKI_PLUGIN_SCRIPTS names the plugin's scripts folder, never an
    inherited one."""
    out = tmp_path / "out.json"
    args = ["*", "@p.txt", "æøå", "a b", "/api/v1"]
    r = wk("run", "tl", "tool.py", *args, cwd=rw[1],
           env={"WIKI_TEST_OUT": posix(out), "WIKI_PLUGIN_SCRIPTS": "/evil"})
    assert r.rc == 4, r
    got = json.loads(out.read_text(encoding="utf-8"))
    assert os.path.samefile(got.pop("scripts"), SCRIPTS)
    assert got == {"argv": args, "isolated": 1, "no_site": 1, "utf8": 1, "plugin_import": False}


# --- an old Python ----------------------------------------------------------------

def _old_python(argv, monkeypatch):
    """wiki.py run as a script on Python 3.9 (sys.version_info set)."""
    monkeypatch.setattr(sys, "version_info", (3, 9, 0, "final", 0))
    monkeypatch.setattr(sys, "argv", [WIKI_PY] + argv)
    return call_main(lambda: runpy.run_path(WIKI_PY, run_name="__main__"), None)


@pytest.mark.checks("wiki/old-python-guard")
def test_old_python_guard(monkeypatch):
    """hook guard: a JSON deny naming the floor, exit 0, nothing on stderr;
    on Windows also the py launcher."""
    r = _old_python(["hook", "guard"], monkeypatch)
    assert r.rc == 0 and r.err == b"", r
    reply = json.loads(r.out)["hookSpecificOutput"]
    assert reply["hookEventName"] == "PreToolUse" and reply["permissionDecision"] == "deny"
    reason = reply["permissionDecisionReason"]
    assert reason.startswith("wiki guard: Python 3.11 or later is needed, ") and " is 3.9." in reason
    assert reason.endswith("; refusing (fail closed).")
    assert ("py launcher" in reason) == IS_WIN


@pytest.mark.checks("wiki/old-python-guard-end-of-options")
def test_old_python_guard_end(monkeypatch):
    """-- hook guard and hook -- guard on an old Python: the same JSON deny."""
    r = _old_python(["--", "hook", "guard"], monkeypatch)
    assert r.rc == 0 and r.err == b"", r
    assert json.loads(r.out)["hookSpecificOutput"]["permissionDecision"] == "deny"
    r = _old_python(["hook", "--", "guard"], monkeypatch)
    assert r.rc == 0 and r.err == b"", r
    assert json.loads(r.out)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.checks("wiki/old-python-session-start")
def test_old_python_session_start(monkeypatch):
    """session_start's JSON shape, both clients' keys, the message as the text."""
    r = _old_python(["hook", "session-start", "status"], monkeypatch)
    assert r.rc == 0 and r.err == b"" and r.out.endswith(b"\n"), r
    reply = json.loads(r.out)
    text = reply["additionalContext"]
    assert reply == {"additionalContext": text,
                     "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}
    assert text.startswith("wiki: Python 3.11 or later is needed") and text.endswith(".\n"), text


@pytest.mark.checks("wiki/old-python-cloud-update")
def test_old_python_cloud_update(monkeypatch):
    r = _old_python(["hook", "cloud-update"], monkeypatch)
    assert (r.rc, r.out, r.err) == (0, b"", b"")


@pytest.mark.parametrize("argv", [pytest.param(["lint"], id="wiki/old-python-command"),
                                  pytest.param([], id="wiki/old-python-no-command")])
def test_old_python_command(argv, monkeypatch):
    r = _old_python(argv, monkeypatch)
    assert r.rc == 1 and r.out == b"" and r.err.startswith(b"wiki: Python 3.11 or later is needed"), r


def annotations(node):
    """The annotations a def or an annotated name under node holds."""
    for f in ast.walk(node):
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = f.args
            yield from (x.annotation for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]
                        if x is not None)
            yield getattr(f, "returns", None)
        elif isinstance(f, ast.AnnAssign):
            yield f.annotation


def assert_parses_on_37(path, whole):
    """path compiles on Python 3.7, so an old Python gets its reply: no
    __future__ import, walrus or match. Before its version gate, or in the
    whole file but the gate's own imports (whole: the gate is in main, the
    `if sys.version_info >= FLOOR:` only imports), imports of sys and os
    only, and every annotation a string or a plain name (evaluated at def
    time on the old Python)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 7))
    assert not any(isinstance(n, ast.ImportFrom) and n.module == "__future__" for n in tree.body)
    assert not any(isinstance(n, (ast.NamedExpr, ast.Match)) for n in ast.walk(tree))
    gate = next((i for i, n in enumerate(tree.body)
                 if isinstance(n, ast.If) and "version_info" in ast.unparse(n.test)), None)
    assert gate is not None, "no version gate"
    checked = tree.body[:gate] + (tree.body[gate + 1:] if whole else [])
    if whole:
        assert all(isinstance(n, (ast.Import, ast.ImportFrom, ast.Expr)) for n in tree.body[gate].body)
    for n in checked:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            assert isinstance(n, ast.Import) and {a.name for a in n.names} <= {"os", "sys"}
        for x in annotations(n):
            assert x is None or isinstance(x, ast.Name) or (
                isinstance(x, ast.Constant) and isinstance(x.value, str)), ast.unparse(x)


@pytest.mark.checks("wiki/parses-on-3.7")
def test_parses_on_37():
    """wiki.py compiles on Python 3.7: its gate is at module level."""
    assert_parses_on_37(SCRIPTS / "wiki.py", whole=False)


@pytest.mark.checks("wiki-context/parses-on-3.7")
def test_wiki_context_parses_on_37():
    """wiki_context.py, the wiki-context server's own entry point, too: its
    version check is in main, so everything outside the gate's imports runs
    on the old Python."""
    assert_parses_on_37(PLUGIN.parent / "wiki-context-mcp" / "server" / "wiki_context.py", whole=True)


@pytest.mark.skipif(not IS_WIN, reason="the py launcher: Windows")
@pytest.mark.checks("wiki/py-launcher-probe")
def test_py_launcher_probe():
    """The hooks start Python on Windows as `py -3` (phase 1b): it must be
    there and 3.11 or later (CI's windows-latest included). Prints what it
    found (pytest -rP shows it)."""
    r = subprocess.run(["py", "-3", "-c", "import sys; print(sys.version.split()[0], sys.executable)"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print("py -3:", r.returncode, r.stdout.decode(errors="replace").strip())
    assert r.returncode == 0, r.stdout
    major, minor = (int(x) for x in r.stdout.decode().split()[0].split(".")[:2])
    assert (major, minor) >= (3, 11), r.stdout
