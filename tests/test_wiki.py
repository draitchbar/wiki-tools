"""wiki.py, the plugin's one entry point, in-process (docs/adr.md, 6):
each command's dispatch, usage errors, the canary, `run` and its refusals,
the bash-backed commands with the bash runner faked, and the replies on a
Python older than the floor. The process boundary (run-wrapper.sh, Git
Bash, real arguments) is in test_run_wrapper.py; the shims' boundary runs
are each script's own BOUNDARY cases, which go through wiki.py now."""

import ast
import json
import os
import runpy
import shutil
import signal
import subprocess
import sys

import contract
import pytest
import wiki

from conftest import IS_WIN, PLUGIN, PLUGIN_BASH, PLUGIN_P, SCRIPTS, TESTS, call_main, copytree, git, posix, write

WIKI_PY = posix(SCRIPTS / "wiki.py")
HERE = posix(SCRIPTS)
TYPES = sorted(p.parent.name for p in PLUGIN.glob("sources/*/SOURCE.md"))
# A standard type whose contract lists a script, and that script.
STD_TYPE, STD_SCRIPT = next((t, s[0]) for t in TYPES
                            for s in [contract.list_(PLUGIN_P + "/sources/%s/SOURCE.md" % t, "scripts")]
                            if s and s[0].endswith(".sh"))


_CANARY_DIRS = wiki.canary_dirs


@pytest.fixture(autouse=True)
def _canary_in_tmp(monkeypatch, tmp_path_factory):
    """No test leaves a canary marker outside the test's temp folders (the
    clients' real plugin data folders): canary_dirs() must name only those."""
    base = os.path.realpath(tmp_path_factory.getbasetemp())

    def in_tmp(env=None):
        dirs = _CANARY_DIRS(env)
        assert all(os.path.realpath(d).startswith(base) for d in dirs), dirs
        return dirs
    monkeypatch.setattr(wiki, "canary_dirs", in_tmp)


def wk(*argv, cwd=None, env=None, input=b""):
    return call_main(wiki.main, list(argv), cwd=cwd, env=env, input=input)


# --- dispatch --------------------------------------------------------------

@pytest.mark.parametrize("cmd,module", [pytest.param(c, m, id="wiki/dispatch-" + c)
                                        for c, m in sorted(wiki.MODULES.items())])
def test_dispatch(cmd, module, monkeypatch):
    """Each module command calls its module's main with argv unchanged
    (a shim's --plugin included) and returns its exit code."""
    mod = __import__(module)
    seen = []
    monkeypatch.setattr(mod, "main", lambda argv: seen.append(argv) or 7)
    args = ["--plugin", "/c/odd plugin", "x", "--flag", "æøå"]
    assert wk(cmd, *args).rc == 7
    assert seen == [args]


@pytest.mark.checks("wiki/plugin-passthrough")
def test_plugin_passthrough(tmp_path):
    """--plugin from a shim reaches the module: sources contract looks for
    the type in the plugin folder as given."""
    git(tmp_path, "init", "-q", "w")
    r = wk("sources", "--plugin", "/c/given/plugin", "contract", STD_TYPE, cwd=tmp_path / "w")
    assert r.rc == 1, r
    assert b"looked in /c/given/plugin/sources/%s/SOURCE.md" % STD_TYPE.encode() in r.err


@pytest.mark.parametrize("argv", [
    pytest.param([], id="wiki/usage-empty"),
    pytest.param(["nosuch"], id="wiki/usage-unknown"),
    pytest.param(["preflight"], id="wiki/usage-preflight"),
    pytest.param(["preflight", "nosuch"], id="wiki/usage-preflight-client"),
    pytest.param(["preflight", "--"], id="wiki/usage-preflight-end-only"),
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
    pytest.param(["preflight", "-p", "claude"], "preflight: unknown option '-p'", id="wiki/posix-preflight-option"),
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
    import lint
    seen = []
    monkeypatch.setattr(lint, "main", lambda argv: seen.append(argv) or 0)
    assert wk("--", "lint", "--", "x").rc == 0
    assert seen == [["--", "x"]]


@pytest.fixture
def homes(tmp_path):
    """The canary's folders in tmp_path: env (the clients' homes too, so no
    default folder is the real one) and the four folders, made."""
    env = {"CLAUDE_CONFIG_DIR": posix(tmp_path / "claude"), "COPILOT_HOME": posix(tmp_path / "copilot"),
           "CLAUDE_PLUGIN_DATA": posix(tmp_path / "data"), "WIKI_CANARY_DIR": posix(tmp_path / "canary")}
    dirs = [tmp_path / "data", tmp_path / "canary", tmp_path / "claude/plugins/data/wiki-wiki-tools",
            tmp_path / "copilot/plugin-data/wiki-tools/wiki"]
    for d in dirs:
        d.mkdir(parents=True)
    return env, dirs


@pytest.mark.parametrize("args", [pytest.param(["--"], id="wiki/posix-canary-end"),
                                  pytest.param(["--", "-a"], id="wiki/posix-canary-end-dash-nonce")])
def test_posix_canary(args, homes):
    for argv in (["guard-canary"] + args, ["--", "guard-canary"] + args):
        r = wk(*argv, env=homes[0])
        assert (r.rc, r.out, r.err) == (1, b"no guard ran in this session\n", b""), (argv, r)


@pytest.fixture
def fake_install(monkeypatch):
    """The calls of install_source.main, exit code 6; bash never looked for."""
    import install_source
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
    import session_start
    seen = []
    monkeypatch.setattr(session_start, "main", lambda argv: seen.append(argv) or 0)
    assert wk("hook", "--", "session-start", "status").rc == 0
    assert wk("--", "hook", "session-start", "status").rc == 0
    assert seen == [["status"], ["status"]]


@pytest.mark.parametrize("args", [pytest.param([], id="wiki/canary-bare"),
                                  pytest.param(["Ab-12"], id="wiki/canary-nonce"),
                                  pytest.param(["x" * 64], id="wiki/canary-nonce-64")])
def test_canary(args, homes):
    """Run at all, the canary says no guard refused it."""
    r = wk("guard-canary", *args, env=homes[0])
    assert (r.rc, r.out, r.err) == (1, b"no guard ran in this session\n", b"")


@pytest.mark.checks("wiki/canary-marker")
def test_canary_marker(homes):
    """With a nonce, a canary-ran-<nonce> marker in every canary folder
    (canary_dirs()), for the start command's probe; none without one."""
    env, dirs = homes
    assert wk("guard-canary", env=env).rc == 1
    assert [list(d.iterdir()) for d in dirs] == [[]] * 4
    assert wk("guard-canary", "n-1", env=env).rc == 1
    assert [sorted(p.name for p in d.iterdir()) for d in dirs] == [["canary-ran-n-1"]] * 4


@pytest.mark.checks("wiki/canary-marker-errors-ignored")
def test_canary_marker_errors(homes, tmp_path):
    """A folder that doesn't exist gets no marker (none is made); one that
    can't take it (a file) is skipped; the canary's reply is the same."""
    env = dict(homes[0], CLAUDE_PLUGIN_DATA=posix(tmp_path / "missing"),
               WIKI_CANARY_DIR=posix(write(tmp_path / "afile", "x")))
    r = wk("guard-canary", "n-2", env=env)
    assert (r.rc, r.out, r.err) == (1, b"no guard ran in this session\n", b"")
    assert not (tmp_path / "missing").exists()
    assert (tmp_path / "copilot/plugin-data/wiki-tools/wiki/canary-ran-n-2").is_file()


def test_canary_dirs(monkeypatch):
    """The folders in order, without repeats or empty values; the clients'
    default plugin data folders below the home when their homes aren't set."""
    env = {"CLAUDE_PLUGIN_DATA": "/d", "COPILOT_PLUGIN_DATA": "/d", "WIKI_CANARY_DIR": "",
           "CLAUDE_CONFIG_DIR": "/c", "COPILOT_HOME": "/p"}
    assert _CANARY_DIRS(env) == ["/d", "/c/plugins/data/wiki-wiki-tools", "/p/plugin-data/wiki-tools/wiki"]
    monkeypatch.setattr(os.path, "expanduser", lambda p: "/h")
    assert _CANARY_DIRS({}) == [os.path.join("/h", ".claude") + "/plugins/data/wiki-wiki-tools",
                                    os.path.join("/h", ".copilot") + "/plugin-data/wiki-tools/wiki"]


# --- preflight -----------------------------------------------------------------

@pytest.mark.parametrize("argv,want", [
    pytest.param(["preflight", "claude"], ["claude"], id="wiki/preflight-dispatch"),
    pytest.param(["preflight", "--", "copilot", "-p", "--", "x y"], ["copilot", "-p", "--", "x y"],
                 id="wiki/preflight-end-of-options"),
    pytest.param(["--", "preflight", "claude", "-x"], ["claude", "-x"], id="wiki/preflight-args-as-given"),
])
def test_preflight_dispatch(argv, want, monkeypatch):
    """preflight.main gets the client and its arguments as given (one
    leading -- discarded), its exit code passed through."""
    import preflight
    seen = []
    monkeypatch.setattr(preflight, "main", lambda a: seen.append(a) or 5)
    assert wk(*argv).rc == 5
    assert seen == [want]


# --- hook guard --------------------------------------------------------------

@pytest.mark.parametrize("fixture", [pytest.param(f, id="wiki/hook-guard-" + f.split("/")[1]) for f in
                                     ("push/block-git-push", "guard/pass-ordinary-bash",
                                      "guard/ask-save-sh-allow-non-ascii", "push/block-truncated-json")])
def test_hook_guard(fixture, tmp_path):
    """hook guard is guard.main: the same reply and exit code."""
    import guard
    gw = posix(copytree(TESTS / "guard-wiki", tmp_path / "gw"))
    data = ((TESTS / "fixtures" / (fixture + ".json")).read_text(encoding="utf-8")
            .replace("@PLUGIN_DRIVE@", PLUGIN_P).replace("@PLUGIN@", PLUGIN_BASH).replace("@WIKI@", gw)
            .encode("utf-8"))
    env = {"HOME": "/home/u", "USERPROFILE": None, "CLAUDE_PROJECT_DIR": gw}
    want = call_main(guard.main, None, env=env, input=data)
    got = wk("hook", "guard", env=env, input=data)
    assert (got.rc, got.out, got.err) == (want.rc, want.out, want.err)
    assert got.rc == 0 and (got.out == b"") == fixture.startswith("guard/pass-")


# --- bash-backed commands, the runner faked -----------------------------------

@pytest.fixture
def fake_spawn(monkeypatch):
    """The calls wiki.spawn would make: (argv, stdin) each, exit code 5."""
    calls = []
    monkeypatch.setattr(wiki, "find_bash", lambda: "/fake/bash")
    monkeypatch.setattr(wiki, "spawn", lambda argv, stdin=None: calls.append((argv, stdin)) or 5)
    return calls


def nul(*items):
    return b"".join(a.encode("utf-8") + b"\0" for a in items)


@pytest.mark.parametrize("cmd,args", [
    pytest.param("decode-download", ["--raw", "k", "C:/in put.bin", "a/*.pdf"], id="wiki/decode-download-wrapped"),
    pytest.param("ocr", ["@p.txt", "dan+eng"], id="wiki/ocr-wrapped"),
    pytest.param("ocr", [], id="wiki/ocr-no-args-wrapped"),
])
def test_bash_backed(cmd, args, fake_spawn):
    """The command's .sh runs through run-wrapper.sh, its arguments on stdin."""
    assert wk(cmd, *args).rc == 5
    assert fake_spawn == [(["/fake/bash", HERE + "/run-wrapper.sh"],
                           nul(HERE + "/%s.sh" % cmd, *args))]


@pytest.mark.parametrize("args", [pytest.param(["instances/my-key.md"], id="wiki/install-instance"),
                                  pytest.param(["types/my-type/read.sh"], id="wiki/install-type-file"),
                                  pytest.param(["instances/my-key.md", "C:/x/my file.md"], id="wiki/install-file-arg")])
def test_install_source_file(args, fake_install):
    """install-source-file: install_source's terminal flow in-process, no
    bash (tests/test_install_terminal.py); its exit code."""
    assert wk("install-source-file", *args).rc == 6
    assert fake_install == [["terminal"] + args]


@pytest.mark.parametrize("cmd,args", [pytest.param("ocr", ["x.pdf"], id="wiki/no-bash-ocr")])
def test_no_bash(cmd, args, monkeypatch):
    monkeypatch.setattr(wiki, "find_bash", lambda: None)
    monkeypatch.setattr(wiki, "spawn", lambda *a, **k: pytest.fail("spawned"))
    r = wk(cmd, *args)
    assert r.rc == 1 and r.err.startswith(b"wiki: %s: no bash found" % cmd.encode())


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


@pytest.mark.checks("wiki/spawn-exit-env")
def test_spawn_exit_and_env(monkeypatch, tmp_path):
    """spawn: the program's exit code; MSYS2_ARG_CONV_EXCL is dropped, the
    rest of the environment kept; stdin given."""
    monkeypatch.setenv("MSYS2_ARG_CONV_EXCL", "*")
    monkeypatch.setenv("WIKI_TEST_KEEP", "kept")
    out = tmp_path / "o"
    code = ("import os, sys; open(sys.argv[1], 'w').write(repr((os.environ.get('MSYS2_ARG_CONV_EXCL'), "
            "os.environ.get('WIKI_TEST_KEEP'), sys.stdin.read()))); sys.exit(3)")
    assert wiki.spawn([sys.executable, "-c", code, str(out)], b"in") == 3
    assert out.read_text() == repr((None, "kept", "in"))


@pytest.mark.skipif(IS_WIN, reason="POSIX signals")
@pytest.mark.checks("wiki/spawn-signal")
def test_spawn_signal():
    code = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    assert wiki.spawn([sys.executable, "-c", code]) == 128 + signal.SIGTERM


# --- run -------------------------------------------------------------------------

# A local .py wrapper: writes its argv, its flags and whether it can import
# a module from the plugin's folder (it can't: never imported, -I -S) to
# the file named in WIKI_TEST_OUT.
PY_WRAPPER = r'''import json, os, sys
try:
    import contract  # noqa: F401
    imp = True
except ImportError:
    imp = False
with open(os.environ["WIKI_TEST_OUT"], "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "isolated": sys.flags.isolated, "no_site": sys.flags.no_site,
               "utf8": sys.flags.utf8_mode, "plugin_import": imp}, f)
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


@pytest.mark.checks("wiki/posix-run-end")
def test_posix_run_end(rw, fake_spawn):
    """run -- <type> <wrapper>: -- discarded; the wrapper's arguments
    (options and -- included) reach it unchanged."""
    assert wk("run", "--", "tl", "echo.sh", "-x", "--", "-", cwd=rw[1]).rc == 5
    (argv, data), = fake_spawn
    assert data.split(b"\0")[1:] == [b"-x", b"--", b"-", b""]


@pytest.mark.checks("wiki/run-standard-sh")
def test_run_standard_sh(tmp_path, fake_spawn):
    """A standard type's listed script, from the plugin's sources folder."""
    git(tmp_path, "init", "-q", "w")
    assert wk("run", STD_TYPE, STD_SCRIPT, "a b", cwd=tmp_path / "w").rc == 5
    assert fake_spawn == [(["/fake/bash", HERE + "/run-wrapper.sh"],
                           nul(PLUGIN_P + "/sources/%s/%s" % (STD_TYPE, STD_SCRIPT), "a b"))]


@pytest.mark.checks("wiki/run-local-py")
def test_run_local_py(rw, tmp_path):
    """A local .py wrapper runs as a subprocess of this Python with -I -S
    -X utf8, never imported; argv unchanged, exit code passed through."""
    out = tmp_path / "out.json"
    args = ["*", "@p.txt", "æøå", "a b", "/api/v1"]
    r = wk("run", "tl", "tool.py", *args, cwd=rw[1], env={"WIKI_TEST_OUT": posix(out)})
    assert r.rc == 4, r
    assert json.loads(out.read_text(encoding="utf-8")) == {
        "argv": args, "isolated": 1, "no_site": 1, "utf8": 1, "plugin_import": False}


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


@pytest.mark.checks("wiki/parses-on-3.7")
def test_parses_on_37():
    """wiki.py compiles on Python 3.7, so an old Python gets its reply."""
    src = (SCRIPTS / "wiki.py").read_text(encoding="utf-8")
    tree = ast.parse(src, feature_version=(3, 7))
    assert not any(isinstance(n, ast.ImportFrom) and n.module == "__future__" for n in tree.body)
    assert not any(isinstance(n, (ast.NamedExpr, ast.Match)) for n in ast.walk(tree))
    # Before the gate: imports of sys and os only, and every annotation a
    # string or a plain name (evaluated at def time on the old Python).
    for n in tree.body:
        if isinstance(n, ast.If) and "version_info" in ast.unparse(n.test):
            break
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            assert isinstance(n, ast.Import) and {a.name for a in n.names} <= {"os", "sys"}
        for f in ast.walk(n):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = f.args
                anns = [x.annotation for x in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]
                        if x is not None]
                anns.append(getattr(f, "returns", None))
            elif isinstance(f, ast.AnnAssign):
                anns = [f.annotation]
            else:
                continue
            for x in anns:
                assert x is None or isinstance(x, ast.Name) or (
                    isinstance(x, ast.Constant) and isinstance(x.value, str)), ast.unparse(x)
    else:
        pytest.fail("no version gate")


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
