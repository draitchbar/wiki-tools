"""`wiki.py install-source-file <target> [<file>]`: the user's installer in
Python (install_source.py's terminal flow), no bash. In-process through
wiki.main (docs/adr.md, 6): the refusals, inside a session too (CLAUDECODE,
COPILOT_CLI), the content from a file or stdin, where the y/N answer comes
from, CRLF and non-ASCII input; the launcher's recorded output
(tests/fixtures/install/edge.out) replayed through the Python flow, byte for
byte, and against install-source-file.sh for line-break characters other
than \\n and the in-session refusal. One end-to-end run: pwsh with a file
argument, the answer piped in. install-source-file.sh stays the full bash
flow (tests/test_install.py)."""

import io
import os
import shutil
import subprocess
import sys

import install_source
import pytest
import wiki

from conftest import GMAIL_READER, IS_WIN, SCRIPTS, SCRIPTS_P, TESTS, call_main, git, norm, posix, write

GM = "---\nkey: gmail\ntype: gmail\nlabels: X\n" + GMAIL_READER + "---\n"
GM_FILE = ".claude/sources/instances/gmail.md"
BK = (TESTS / "guard-wiki/.claude/sources/types/bookish/SOURCE.md").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_bash(monkeypatch):
    """The Python flow never starts bash (Windows without Git Bash)."""
    monkeypatch.setattr(wiki, "find_bash", lambda: pytest.fail("looked for bash"))
    monkeypatch.setattr(wiki, "spawn", lambda *a, **k: pytest.fail("spawned"))


@pytest.fixture
def w(tmp_path):
    """A wiki (git, CLAUDE.md) and an empty home: (wiki, env)."""
    git(tmp_path, "init", "-q", "w")
    write(tmp_path / "w/CLAUDE.md", "# W\n")
    (tmp_path / "home").mkdir()
    return tmp_path / "w", {"HOME": posix(tmp_path / "home")}


def isf(wiki_dir, env, *args, input=b"", extra=None):
    return call_main(wiki.main, ["install-source-file", *args], cwd=wiki_dir,
                     env=dict(env, **(extra or {})), input=input)


def txt(b):
    return b.decode("utf-8", "surrogateescape")


# --- the flow ------------------------------------------------------------------

@pytest.mark.checks("install-terminal/new-file-arg")
def test_new_file_arg(w):
    """A file argument: the new file shown indented, the answer a line of stdin, written."""
    d, env = w
    write(d / "in.md", GM)
    r = isf(d, env, "instances/gmail.md", "in.md", input=b"y\n")
    assert r.rc == 0, r
    out = txt(r.out)
    assert out.startswith("\nNew file %s:\n  ---\n  key: gmail\n" % GM_FILE), out
    assert "\n  ---\n\nInstall it? [y/N] Installed %s.\n" % GM_FILE in out, out
    assert (d / GM_FILE).read_bytes() == GM.encode()
    assert "git add -- %s" % GM_FILE in out


@pytest.mark.checks("install-terminal/diff")
def test_diff(w):
    d, env = w
    write(d / GM_FILE, GM)
    write(d / "in.md", GM + "Changed.\n")
    r = isf(d, env, "instances/gmail.md", "in.md", input=b"yes\n")
    assert r.rc == 0, r
    out = txt(r.out)
    assert "\nChanges to %s:\n--- current\n+++ pasted\n@@ " % GM_FILE in out, out
    assert "\n ---\n+Changed.\n\nInstall it? [y/N] Installed" in out, out
    assert (d / GM_FILE).read_bytes() == (GM + "Changed.\n").encode()


@pytest.mark.checks("install-terminal/unchanged")
def test_unchanged(w):
    """Already exactly this: said on stdout, exit 0, no prompt."""
    d, env = w
    write(d / GM_FILE, GM)
    write(d / "in.md", GM.replace("\n", "\r\n"))
    r = isf(d, env, "instances/gmail.md", "in.md", input=b"y\n")
    assert r.rc == 0 and "already exactly this; nothing to do." in txt(r.out), r
    assert "Install it?" not in txt(r.out)


@pytest.mark.parametrize("answer", [pytest.param(b"n\n", id="install-terminal/answer-no"),
                                    pytest.param(b"", id="install-terminal/answer-eof"),
                                    pytest.param(b"yep\n", id="install-terminal/answer-other")])
def test_not_installed(answer, w):
    d, env = w
    write(d / "in.md", GM)
    r = isf(d, env, "instances/gmail.md", "in.md", input=answer)
    assert r.rc == 1 and txt(r.out).endswith("Install it? [y/N] Not installed.\n"), r
    assert not (d / GM_FILE).exists()


@pytest.mark.checks("install-terminal/refused-check")
def test_refused_check(w):
    """A check's refusal: exit 1, the reasons on stderr, nothing written."""
    d, env = w
    write(d / "in.md", "---\nkey: mail\ntype: gmail\nlabels: X\n---\n")
    r = isf(d, env, "instances/gmail.md", "in.md", input=b"y\n")
    assert r.rc == 1 and r.out == b"", r
    assert txt(r.err).startswith("install-source-file: not installed; fix these"), r
    assert "key 'mail' doesn't match the file name" in txt(r.err)
    assert not (d / GM_FILE).exists()


@pytest.mark.parametrize("var", [pytest.param("CLAUDECODE", id="install-terminal/refused-claude-code"),
                                 pytest.param("COPILOT_CLI", id="install-terminal/refused-copilot-cli")])
def test_refused_in_session(var, w, monkeypatch):
    """Inside an agent session: refused before anything is read."""
    d, env = w
    write(d / "in.md", GM)
    monkeypatch.setattr(install_source, "_read", lambda p: pytest.fail("read " + p))
    for args in (["instances/gmail.md", "in.md"], ["instances/gmail.md"]):
        r = isf(d, env, *args, input=GM.encode(), extra={var: "1", "WIKI_INSTALL_ANSWER": "y"})
        assert r.rc == 1 and r.out == b"", r
        assert r.err == (b"install-source-file: run this in a terminal outside Claude Code and "
                         b"Copilot CLI; it writes protected files.\n"), r
    assert not (d / GM_FILE).exists()


@pytest.mark.checks("install-terminal/refused-no-file")
def test_refused_no_file(w):
    d, env = w
    r = isf(d, env, "instances/gmail.md", "nosuch.md", input=b"y\n")
    assert r.rc == 1 and r.err.startswith(b"install-source-file: cannot read nosuch.md: "), r


@pytest.mark.checks("install-terminal/refused-outside-wiki")
def test_refused_outside_wiki(tmp_path):
    write(tmp_path / "in.md", GM)
    r = isf(tmp_path, {}, "instances/gmail.md", "in.md", input=b"y\n")
    assert r.rc == 1 and r.err == b"install-source-file: not inside a git repo; run it from the wiki.\n", r


# --- stdin, the terminal ------------------------------------------------------

@pytest.mark.checks("install-terminal/stdin-terminal-answer")
def test_stdin_terminal_answer(w, monkeypatch):
    """The content on stdin (not a terminal; Linux, macOS): the answer from
    /dev/tty, not stdin."""
    d, env = w
    monkeypatch.setattr(install_source, "_windows", lambda: False)
    monkeypatch.setattr(install_source, "open_terminal", lambda: io.BytesIO(b"y\r\n"))
    r = isf(d, env, "instances/gmail.md", input=GM.encode())
    assert r.rc == 0 and "Install it? [y/N] Installed" in txt(r.out), r
    assert (d / GM_FILE).read_bytes() == GM.encode()


@pytest.mark.checks("install-terminal/stdin-no-terminal")
def test_stdin_no_terminal(w, monkeypatch):
    """The content on stdin and no terminal to ask on (no /dev/tty): refused before reading."""
    d, env = w
    monkeypatch.setattr(install_source, "_windows", lambda: False)
    monkeypatch.setattr(install_source, "open_terminal", lambda: None)
    monkeypatch.setattr(install_source, "_stdin", lambda: pytest.fail("read stdin"))
    r = isf(d, env, "instances/gmail.md", input=GM.encode())
    assert r.rc == 1 and r.out == b"", r
    assert r.err == (b"install-source-file: no terminal to ask on; pass the file as an argument: "
                     b"wiki.py install-source-file instances/gmail.md <file>\n"), r
    assert not (d / GM_FILE).exists()


@pytest.mark.checks("install-terminal/stdin-answer-env")
def test_stdin_answer_env(w, monkeypatch):
    """WIKI_INSTALL_ANSWER (tests): no terminal needed, the answer echoed."""
    d, env = w
    monkeypatch.setattr(install_source, "open_terminal", lambda: pytest.fail("terminal"))
    r = isf(d, env, "instances/gmail.md", input=GM.encode(), extra={"WIKI_INSTALL_ANSWER": "y"})
    assert r.rc == 0 and "Install it? [y/N] y\nInstalled" in txt(r.out), r


@pytest.mark.checks("install-terminal/windows-not-console")
def test_windows_not_console(w, monkeypatch):
    """Windows, the content on stdin but stdin no console (a redirect, a
    pipe, Git Bash's mintty): CONIN$ would be a hidden console nobody can
    type into, so refused before stdin is read."""
    d, env = w
    monkeypatch.setattr(install_source, "_windows", lambda: True)
    monkeypatch.setattr(install_source, "open_terminal", lambda: pytest.fail("opened CONIN$"))
    monkeypatch.setattr(install_source, "_stdin", lambda: pytest.fail("read stdin"))
    r = isf(d, env, "instances/gmail.md", input=GM.encode())
    assert r.rc == 1 and r.out == b"", r
    assert r.err == (b"install-source-file: no terminal to ask on; pass the file as an argument: "
                     b"wiki.py install-source-file instances/gmail.md <file>\n"), r


@pytest.mark.checks("install-terminal/windows-console-paste")
def test_windows_console_paste(w, monkeypatch):
    """Windows, stdin the console (a paste): the answer from CONIN$."""
    d, env = w
    monkeypatch.setattr(install_source, "_windows", lambda: True)
    monkeypatch.setattr(install_source, "_isatty", lambda s: True)
    monkeypatch.setattr(install_source, "open_terminal", lambda: io.BytesIO(b"y\r\n"))
    r = isf(d, env, "instances/gmail.md", input=GM.encode())
    assert r.rc == 0 and "Install it? [y/N] Installed" in txt(r.out), r


def _closed_stdin(argv):
    sys.stdin = None
    return wiki.main(argv)


@pytest.mark.checks("install-terminal/stdin-closed")
def test_stdin_closed(w, monkeypatch):
    """A closed stdin (`<&-`) is end of input: no answer with a file, nothing pasted without."""
    d, env = w
    write(d / "in.md", GM)
    r = call_main(_closed_stdin, ["install-source-file", "instances/gmail.md", "in.md"], cwd=d, env=env)
    assert r.rc == 1 and txt(r.out).endswith("Install it? [y/N] Not installed.\n"), r
    monkeypatch.setattr(install_source, "open_terminal", lambda: io.BytesIO(b"y\n"))
    monkeypatch.setattr(install_source, "_windows", lambda: False)
    r = call_main(_closed_stdin, ["install-source-file", "instances/gmail.md"], cwd=d, env=env)
    assert r.rc == 1 and r.err == b"install-source-file: nothing pasted; nothing installed.\n", r
    assert not (d / GM_FILE).exists()


@pytest.mark.checks("install-terminal/terminal-path")
def test_terminal_path(tmp_path, monkeypatch):
    """CONIN$ on Windows, /dev/tty elsewhere; opened for reading, None when it can't be."""
    assert install_source.terminal_path("nt") == "CONIN$"
    assert install_source.terminal_path("posix") == "/dev/tty"
    f = write(tmp_path / "tty", "y\n")
    monkeypatch.setattr(install_source, "terminal_path", lambda: str(f))
    t = install_source.open_terminal()
    assert t is not None
    with t:
        assert t.readline() == b"y\n"
    monkeypatch.setattr(install_source, "terminal_path", lambda: str(tmp_path / "none"))
    assert install_source.open_terminal() is None


@pytest.mark.checks("install-terminal/tty-target-first")
def test_tty_target_first(tmp_path, monkeypatch):
    """On a terminal, the target is checked before the paste is asked for."""
    monkeypatch.setattr(install_source, "_isatty", lambda s: True)
    monkeypatch.setattr(install_source, "open_terminal", lambda: pytest.fail("terminal"))
    r = isf(tmp_path, {}, "instances/gmail.md", input=GM.encode())
    assert r.rc == 1 and r.err == b"install-source-file: not inside a git repo; run it from the wiki.\n", r


@pytest.mark.checks("install-terminal/tty-paste-prompt")
def test_tty_paste_prompt(w, monkeypatch):
    """On a terminal: the paste prompt on stderr, with this platform's end-of-input key."""
    d, env = w
    monkeypatch.setattr(install_source, "_isatty", lambda s: True)
    monkeypatch.setattr(install_source, "open_terminal", lambda: io.BytesIO(b"y\n"))
    r = isf(d, env, "instances/gmail.md", input=GM.encode())
    assert r.rc == 0, r
    key = "Ctrl-Z and Enter" if IS_WIN else "Ctrl-D"
    assert txt(r.err) == ("Paste the content of %s, then press %s on an empty line\n(safer for a "
                          "long file: save it and run this again with the file as an argument):\n"
                          % (GM_FILE, key)), r


@pytest.mark.checks("install-terminal/interrupted")
def test_interrupted(w, monkeypatch):
    d, env = w

    def ctrl_c(p):
        raise KeyboardInterrupt
    monkeypatch.setattr(install_source, "_read", ctrl_c)
    r = isf(d, env, "instances/gmail.md", "in.md")
    assert r.rc == 130 and r.err == b"\ninstall-source-file: interrupted.\n", r


# --- content ------------------------------------------------------------------

@pytest.mark.checks("install-terminal/crlf")
def test_crlf(w):
    d, env = w
    write(d / "in.md", "---\r\nkey: gmail\r\ntype: gmail\r\nlabels: Y\r\n---")
    r = isf(d, env, "instances/gmail.md", "in.md", input=b"y\n")
    assert r.rc == 0 and b"\r" not in r.out, r
    assert (d / GM_FILE).read_bytes() == b"---\nkey: gmail\ntype: gmail\nlabels: Y\n---\n"


@pytest.mark.checks("install-terminal/non-ascii")
def test_non_ascii(w):
    """Non-ASCII content and file name: shown and written as given."""
    d, env = w
    text = GM.replace("labels: X", "labels: Æble, Øl, Å")
    write(d / "sø" / "kilde æ.md", text)
    r = isf(d, env, "instances/gmail.md", "sø/kilde æ.md", input=b"y\n")
    assert r.rc == 0, r
    assert "\n  labels: Æble, Øl, Å\n" in txt(r.out)
    assert (d / GM_FILE).read_bytes() == text.encode("utf-8")


@pytest.mark.checks("install-terminal/type-file")
def test_type_file(w):
    """A local type's contract, then its script, from files."""
    d, env = w
    write(d / "c.md", BK)
    r = isf(d, env, "types/bookish/SOURCE.md", "c.md", input=b"y\n")
    assert r.rc == 0 and "script 'fetch.sh' is listed but missing (install it next)" in txt(r.out), r
    write(d / "f.sh", "#!/bin/bash\necho hi\n")
    r = isf(d, env, "types/bookish/fetch.sh", "f.sh", input=b"y\n")
    assert r.rc == 0 and "Installed .claude/sources/types/bookish/fetch.sh." in txt(r.out), r


@pytest.mark.checks("install-terminal/refused-unlisted-py")
def test_refused_unlisted_py(w):
    """A .py wrapper the type's contract doesn't list: refused, as a .sh
    one is (`wiki.py run` wouldn't run it)."""
    d, env = w
    write(d / "c.md", BK)
    assert isf(d, env, "types/bookish/SOURCE.md", "c.md", input=b"y\n").rc == 0
    write(d / "x.py", "import sys\n")
    r = isf(d, env, "types/bookish/x.py", "x.py", input=b"y\n")
    assert r.rc == 1 and r.out == b"", r
    assert "x.py isn't listed under scripts: in types/bookish/SOURCE.md" in txt(r.err), r
    assert not (d / ".claude/sources/types/bookish/x.py").exists()


# --- the launcher's recorded output, through the Python flow --------------------

def _blocks(text):
    """edge.out: {case name: its block}, in order."""
    out = {}
    for part in text.split("== ")[1:]:
        name, _, body = part.partition("\n")
        out[name] = "== %s\n%s" % (name, body)
    return out


@pytest.mark.checks("install-terminal/edge-parity")
def test_edge_parity(tmp_path):
    """install-edge's cases (test_install.py), with the same wikis and
    steps, through install_source.main(["terminal", ...]) (the targets
    wiki.py would refuse included): the output install-source-file.sh
    recorded, byte for byte (stdout, stderr, exit code)."""
    t = tmp_path
    want = _blocks((TESTS / "fixtures/install/edge.out").read_bytes().decode("utf-8", "surrogateescape"))
    got = {}
    (t / "ie-home").mkdir()

    def ie(name, d, answer, target, content):
        r = call_main(install_source.main, ["terminal", target], cwd=d, input=content.encode("utf-8"),
                      env={"WIKI_INSTALL_ANSWER": answer, "HOME": posix(t / "ie-home")})
        block = "rc=%d\n-- out\n%s-- err\n%s" % (r.rc, txt(r.out), txt(r.err))
        got[name] = "== %s\n%s\n" % (name, norm(block.rstrip("\n"), t))
        return txt(r.out)

    (t / "ie-plain").mkdir()
    ie("no-git", t / "ie-plain", "y", "instances/a.md", "---\n")
    git(t, "init", "-q", "ie-nocm")
    ie("no-claude-md", t / "ie-nocm", "y", "instances/a.md", "---\n")
    d = t / "iew"
    git(t, "init", "-q", "iew")
    write(d / "CLAUDE.md", "# W\n")
    (d / "sub").mkdir()
    ie("dot-prefix", d, "y", "./instances/gmail.md", GM)
    ie("claude-prefix", d / "sub", "y", ".claude/sources/instances/gmail.md", GM + "x\n")
    ie("nested-type", d, "y", "types/a/b/c.sh", "x\n")
    ie("empty-type", d, "y", "types//c.sh", "x\n")
    ie("bare-instances", d, "y", "instances/.md", "x\n")
    ie("upper-key", d, "y", "instances/Gmail.md", GM)
    ie("only-cr", d, "y", "instances/gmail.md", "\r\r")
    ie("no-final-newline", d, "n", "instances/gmail.md", "---\nkey: gmail\ntype: gmail\nlabels: Y\n---")
    ie("utf8-first-line", d, "y", "instances/x.md", "æøå" * 21 + "\n")
    write(d / ".claude/settings.json", '{"permissions": {"allow": [,]}}')
    ie("bad-json", d, "y", "instances/gmail.md", GM + "y\n")
    write(d / ".claude/settings.json", '{"permissions": {"allow": [], "deny": []}}')
    ie("codebase-all-rules", d, "y", "instances/code.md", "---\nkey: code\ntype: codebase\nroots:\n  - /x\n---\n")
    lc = ie("local-contract", d, "y", "types/bookish/SOURCE.md", BK.rstrip("\n") + "\n")
    ie("local-contract-again", d, "y", "types/bookish/SOURCE.md", BK.rstrip("\n") + "\n")
    ie("local-bad-instance", d, "y", "instances/bk.md", "---\nkey: bk\ntype: bookish\nshelf: TODO\n---\n")
    from test_install import settings_with
    write(d / ".claude/settings.json", settings_with(lc))
    ie("no-rules-missing", d, "y", "instances/gmail.md", GM + "z\n")
    assert list(got) == list(want)
    for name in want:
        assert got[name] == want[name], name


# Line-break characters other than \n, which str.splitlines would split on.
ODD = "a\fb\vc\x1cd\x1de\x1ef\x85g h i\n"


@pytest.mark.parametrize("current", [pytest.param(None, id="install-terminal/odd-breaks-new"),
                                     pytest.param(GM + "old\n", id="install-terminal/odd-breaks-diff")])
def test_odd_breaks(current, tmp_path, run):
    """Only \\n ends a line: the new file or the diff shows as the bash
    flow (sed, diff -u) shows it, byte for byte."""
    outs = []
    for flow in ("bash", "python"):
        git(tmp_path, "init", "-q", flow)
        d = tmp_path / flow
        write(d / "CLAUDE.md", "# W\n")
        if current is not None:
            write(d / GM_FILE, current)
        env = {"HOME": posix(tmp_path), "WIKI_INSTALL_ANSWER": "n"}
        if flow == "bash":
            r = run(["bash", SCRIPTS_P + "/install-source-file.sh", "instances/gmail.md"], cwd=d,
                    input=(GM + ODD).encode(), env=dict(env, CLAUDECODE=None))
        else:
            r = call_main(install_source.main, ["terminal", "instances/gmail.md"], cwd=d,
                          input=(GM + ODD).encode(), env=env)
        assert r.rc == 1, (flow, r)
        outs.append(r.out)
    assert outs[0] == outs[1]
    assert ("  " + ODD if current is None else "+" + ODD).encode() in outs[1]


@pytest.mark.parametrize("var", [pytest.param("CLAUDECODE", id="install-terminal/bash-refused-claude-code"),
                                 pytest.param("COPILOT_CLI", id="install-terminal/bash-refused-copilot-cli")])
def test_bash_refused_in_session(var, tmp_path, run):
    """install-source-file.sh refuses inside either session, with the Python flow's message."""
    r = run(["bash", SCRIPTS_P + "/install-source-file.sh", "instances/gmail.md"], cwd=tmp_path,
            input=GM.encode(), env={var: "1", "WIKI_INSTALL_ANSWER": "y"})
    py = call_main(install_source.main, ["terminal", "instances/gmail.md"], cwd=tmp_path, env={var: "1"})
    assert (r.rc, r.out) == (1, b"") and r.err == py.err != b"", (r, py)


# --- end to end: pwsh, a file argument ------------------------------------------

@pytest.mark.checks("install-terminal/e2e-pwsh-file-arg")
def test_e2e_pwsh_file_arg(w):
    """The user's line in PowerShell 7: the call form with a file argument,
    the answer piped to stdin; no bash involved. Process boundary: pwsh's
    argument passing and the native command's stdin and stdout."""
    pwsh = shutil.which("pwsh")
    if pwsh is None:
        if IS_WIN:
            pytest.fail("pwsh (PowerShell 7) not on PATH")
        pytest.skip("no pwsh on PATH")
    d, env = w
    write(d / "my file.md", GM.replace("labels: X", "labels: Ærø"))
    ps1 = write(d.parent / "install.ps1",
                "Set-Location -LiteralPath '%s'\n"
                "'y' | & '%s' -I -S -X utf8 '%s' install-source-file instances/gmail.md 'my file.md'\n"
                "exit $LASTEXITCODE\n" % (posix(d), sys.executable, posix(SCRIPTS / "wiki.py")))
    e = {k: v for k, v in os.environ.items()
         if k not in ("CLAUDECODE", "COPILOT_CLI", "WIKI_INSTALL_ANSWER", "MSYS2_ARG_CONV_EXCL")}
    e.update(env, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.autocrlf", GIT_CONFIG_VALUE_0="false")
    r = subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-File", posix(ps1)], env=e,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    out = r.stdout.decode("utf-8", "replace").replace("\r", "")
    assert r.returncode == 0, (r, out, r.stderr)
    assert "\n  labels: Ærø\n" in out and "Install it? [y/N] Installed %s." % GM_FILE in out, out
    assert (d / GM_FILE).read_bytes() == GM.replace("labels: X", "labels: Ærø").encode("utf-8")
