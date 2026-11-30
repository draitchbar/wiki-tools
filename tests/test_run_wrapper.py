"""wiki.py's bash runs across the process boundary (docs/adr.md, 6): a
real Python starting wiki.py, which starts bash (Linux) or Git Bash found
from git (Windows) on run-wrapper.sh. `run` of a local type's .sh wrapper
gets awkward arguments unchanged (no glob, no @file, no path conversion);
one case each for the bash-backed commands ocr, decode-download and
install-source-file. What wiki.py decides runs in-process in test_wiki.py."""

import base64
import sys

import pytest

from conftest import SCRIPTS_P, git, posix, write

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


@pytest.mark.checks("run-wrapper/arguments-unchanged")
def test_arguments_unchanged(ew, run):
    r = wiki_py(run, "run", "echo-type", "echo.sh", *ODD, cwd=ew[1], env={"MSYS2_ARG_CONV_EXCL": "*"})
    assert r.rc == 0 and r.err == b"", r
    *args, tail = r.out.decode("utf-8").split("\0")
    assert args == ODD
    assert tail == "conv=unset"


@pytest.mark.checks("run-wrapper/exit-code")
def test_exit_code(ew, run, tmp_path):
    """The wrapper's exit code passes through bash and wiki.py."""
    w = ew[1]
    write(w / ".claude/sources/types/exit-type/SOURCE.md",
          "---\ntype: exit-type\naccess: tools\nscripts:\n  - exit.sh\n---\n")
    write(w / ".claude/sources/types/exit-type/exit.sh", 'exit "$1"\n')
    assert wiki_py(run, "run", "exit-type", "exit.sh", "6", cwd=w).rc == 6


@pytest.mark.checks("run-wrapper/ocr")
def test_ocr(ew, run):
    """ocr.sh through run-wrapper.sh: its own check of the argument."""
    r = wiki_py(run, "ocr", "no such*.pdf", cwd=ew[1])
    assert (r.rc, r.err) == (1, b"ocr: no such file: no such*.pdf\n"), r


@pytest.mark.checks("run-wrapper/decode-download")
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


@pytest.mark.checks("run-wrapper/install-source-file")
def test_install_source_file(ew, run):
    """install-source-file.sh: the target on its command line, the file on
    its stdin; refused here by install_source.py's check."""
    r = wiki_py(run, "install-source-file", "instances/k2.md", cwd=ew[1],
                input=b"---\nkey: other\ntype: echo-type\n---\n")
    assert r.rc == 1, r
    assert b"key 'other' doesn't match the file name" in r.err, r
