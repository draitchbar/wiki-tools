"""wiki.py's bash runs across the process boundary (docs/adr.md, 6): a
real Python starting wiki.py, which starts bash (Linux) or Git Bash found
from git (Windows) on run-wrapper.sh. `run` of a local type's .sh wrapper
gets awkward arguments unchanged (no glob, no @file, no path conversion);
one case each for the bash-backed commands ocr and decode-download;
install-source-file, which runs in Python without bash (its other process
case, pwsh, is in test_install_terminal.py); run-wrapper.sh's own refusal;
`hook guard` failing closed. What wiki.py decides runs in-process in
test_wiki.py.

These are process cases only (their in-process twins are test_wiki.py's),
so not `boundary` markers: each is named in BOUNDARY with the boundary risk
it covers (docs/development.md, "Tests"), and `bnd` gives its check name."""

import base64
import shutil
import sys

import pytest

from conftest import SCRIPTS, SCRIPTS_P, git, posix, write

BOUNDARY = {
    "arguments-unchanged": "Git Bash from a native program globs, reads @file and converts paths; "
                           "NUL-separated stdin and no MSYS2_ARG_CONV_EXCL must avoid all three",
    "exit-code": "the wrapper's exit code through bash, run-wrapper.sh and wiki.py",
    "ocr": "a bash-backed command through run-wrapper.sh: its argument and its stderr",
    "decode-download": "a bash-backed command that runs Python again (py-run.sh) and writes the cache",
    "install-source-file": "the target and the file on wiki.py's command line, the answer on its stdin, "
                           "a refusal's exit code and stderr; no bash",
    "wrapper-empty-stdin": "run-wrapper.sh given nothing fails closed instead of reading commands",
    "guard-import-fails": "a guard that can't be imported blocks the call (exit 2)",
    "guard-run-fails": "a guard whose run() raises blocks the call (exit 2)",
}


def bnd(name):
    assert name in BOUNDARY
    return pytest.mark.checks("run-wrapper/boundary-" + name)

# The wrapper prints each argument NUL-terminated, then whether
# MSYS2_ARG_CONV_EXCL reached it.
ECHO = 'for a; do printf "%s\\0" "$a"; done; printf "conv=%s" "${MSYS2_ARG_CONV_EXCL-unset}"\n'
# A file p.txt and a folder lib/ with a file exist, so an expansion would show.
ODD = ["*", "lib/*", "/api/v1", "@p.txt", "æøå", "a b", "/c/x", "C:/y", "-e", "", "$HOME", "'s'"]


def wiki_py(run, *args, cwd, env=None, input=b""):
    """wiki.py through a real Python, as a hook or a skill starts it."""
    return run([sys.executable, "-I", "-S", "-X", "utf8", SCRIPTS_P + "/wiki.py"] + list(args),
               cwd=cwd, env=env, input=input)


@pytest.fixture(scope="module")
def ew(tmp_path_factory):
    t = tmp_path_factory.mktemp("ew")
    git(t, "init", "-q", "w")
    w = t / "w"
    write(w / ".claude/sources/types/echo-type/SOURCE.md",
          "---\ntype: echo-type\naccess: tools\nscripts:\n  - echo.sh\n---\n")
    write(w / ".claude/sources/types/echo-type/echo.sh", ECHO)
    write(w / "p.txt", "from p.txt\n")
    write(w / "lib/a.txt", "x\n")
    write(w / "CLAUDE.md", "x\n")
    write(w / ".claude/sources/instances/k.md", "---\nkey: k\ntype: echo-type\n---\n")
    return t, w


@bnd("arguments-unchanged")
def test_arguments_unchanged(ew, run):
    r = wiki_py(run, "run", "echo-type", "echo.sh", *ODD, cwd=ew[1], env={"MSYS2_ARG_CONV_EXCL": "*"})
    assert r.rc == 0 and r.err == b"", r
    *args, tail = r.out.decode("utf-8").split("\0")
    assert args == ODD
    assert tail == "conv=unset"


@bnd("exit-code")
def test_exit_code(ew, run, tmp_path):
    """The wrapper's exit code passes through bash and wiki.py."""
    w = ew[1]
    write(w / ".claude/sources/types/exit-type/SOURCE.md",
          "---\ntype: exit-type\naccess: tools\nscripts:\n  - exit.sh\n---\n")
    write(w / ".claude/sources/types/exit-type/exit.sh", 'exit "$1"\n')
    assert wiki_py(run, "run", "exit-type", "exit.sh", "6", cwd=w).rc == 6


@bnd("ocr")
def test_ocr(ew, run):
    """ocr.sh through run-wrapper.sh: its own check of the argument."""
    r = wiki_py(run, "ocr", "no such*.pdf", cwd=ew[1])
    assert (r.rc, r.err) == (1, b"ocr: no such file: no such*.pdf\n"), r


@bnd("decode-download")
def test_decode_download(ew, run, tmp_path):
    """decode-download.sh through run-wrapper.sh, and decode_download.py
    behind it: the file lands in the source cache."""
    home = tmp_path / "home"
    home.mkdir()
    inp = write(tmp_path / "in.b64", base64.b64encode("hello æ\n".encode()).decode() + "\n")
    r = wiki_py(run, "decode-download", "k", posix(inp), "sub dir/out.txt", cwd=ew[1],
                env={"HOME": posix(home)})
    assert r.rc == 0, r
    assert r.out.startswith(b"decode-download: wrote ") and r.out.endswith(b"/.cache/wiki-sources/w/k/sub dir/out.txt (9 bytes)\n"), r
    assert (home / ".cache/wiki-sources/w/k/sub dir/out.txt").read_bytes() == "hello æ\n".encode()


@bnd("install-source-file")
def test_install_source_file(ew, run):
    """install-source-file in Python: the target and the file on wiki.py's
    command line, the answer on stdin (never a terminal); refused here by
    install_source.py's check, nothing written."""
    f = write(ew[0] / "k2 in.md", "---\nkey: other\ntype: echo-type\n---\n")
    r = wiki_py(run, "install-source-file", "instances/k2.md", posix(f), cwd=ew[1], input=b"y\n")
    assert r.rc == 1 and r.out == b"", r
    assert b"key 'other' doesn't match the file name" in r.err, r
    assert not (ew[1] / ".claude/sources/instances/k2.md").exists()


@bnd("wrapper-empty-stdin")
def test_wrapper_empty_stdin(run, tmp_path):
    """Empty stdin: exit 2. Text without a NUL is one item, a script path,
    never commands."""
    assert run(["bash", SCRIPTS_P + "/run-wrapper.sh"], cwd=tmp_path).rc == 2
    r = run(["bash", SCRIPTS_P + "/run-wrapper.sh"], cwd=tmp_path, input=b"echo ran\n")
    assert r.rc != 0 and b"ran" not in r.out, r


@pytest.fixture
def broken_guard(tmp_path):
    """A plugin copy with wiki.py and a guard.py given as text."""
    d = tmp_path / "plug" / "scripts"
    d.mkdir(parents=True)
    shutil.copy(SCRIPTS / "wiki.py", d / "wiki.py")

    def _make(text):
        write(d / "guard.py", text)
        return posix(d / "wiki.py")
    return _make


@pytest.mark.parametrize("name,text,exc", [
    pytest.param("guard-import-fails", "raise RuntimeError('broken')\n", b"RuntimeError",
                 id="run-wrapper/boundary-guard-import-fails"),
    pytest.param("guard-run-fails", "def run():\n    raise KeyError('x')\n", b"KeyError",
                 id="run-wrapper/boundary-guard-run-fails"),
])
def test_hook_guard_fails_closed(name, text, exc, broken_guard, run, tmp_path):
    """wiki.py hook guard: exit 2 and the fail-closed line, nothing on stdout."""
    assert name in BOUNDARY
    w = broken_guard(text)
    r = run([sys.executable, "-I", "-S", "-X", "utf8", w, "hook", "guard"], cwd=tmp_path,
            input=b'{"tool_name": "Bash", "tool_input": {"command": "ls"}}')
    assert r.rc == 2 and r.out == b"", r
    assert r.err.replace(b"\r\n", b"\n") == b"wiki guard: guard.py failed (%s); refusing (fail closed).\n" % exc
