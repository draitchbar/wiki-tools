"""The helpers the scripts share: lower() in hookjson.py (the
guard's lean import), read_text(), git(), git_out(), toplevel(), and the
one main (run_main, Die, home, cache_dir) in sourcelib.py; and a check
that no script defines its own copy again."""

import ast
import os
import subprocess
import sys

import pytest

import copilot_allows
import decode_download
import expand_saved
import file_snapshot
import hookjson
import install_source
import lint
import ocr
import sourcelib
import sources
import wiki_check
from conftest import SCRIPTS, call_main, git, posix, write
from sourcelib import home


@pytest.fixture
def outside(tmp_path, monkeypatch):
    """A folder git won't find a work tree above."""
    d = tmp_path / "plain"
    d.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return d


@pytest.fixture
def repo(tmp_path):
    d = tmp_path / "repo"
    d.mkdir()
    git(d, "init", "-q")
    return d


@pytest.mark.checks("shared/lower")
def test_lower():
    assert hookjson.lower("ABC xyz Æ Å İ") == "abc xyz Æ Å İ"
    assert lint.lower is hookjson.lower


@pytest.mark.checks("shared/read-text")
def test_read_text(tmp_path):
    p = tmp_path / "f.md"
    p.write_bytes(b"a\r\nb\xff\n")
    t = sourcelib.read_text(str(p))
    assert t == "a\r\nb\udcff\n"
    assert t.encode("utf-8", "surrogateescape") == b"a\r\nb\xff\n"
    assert sourcelib.read_text(str(tmp_path / "missing")) == ""
    assert sourcelib.read_text(str(tmp_path)) == ""


@pytest.mark.checks("shared/git")
def test_git(repo, outside, monkeypatch):
    rc, o = sourcelib.git(posix(repo), "rev-parse", "--show-toplevel")
    assert rc == 0 and o.endswith("\n") and os.path.samefile(o.rstrip("\n"), repo)
    rc, o = sourcelib.git(posix(outside), "rev-parse", "--show-toplevel")
    assert rc != 0 and o == ""
    # No -C for an empty or missing root: git runs in the current folder.
    monkeypatch.chdir(repo)
    for root in (None, ""):
        rc, o = sourcelib.git(root, "rev-parse", "--show-toplevel")
        assert rc == 0 and os.path.samefile(o.rstrip("\n"), repo)


@pytest.mark.checks("shared/git-missing")
def test_git_missing(repo, monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("git")
    monkeypatch.setattr(subprocess, "run", boom)
    assert sourcelib.git(posix(repo), "status") == (1, "")
    assert sourcelib.git_out(posix(repo), "status") is None
    assert sourcelib.toplevel(posix(repo)) == ""


@pytest.mark.checks("shared/git-out")
def test_git_out(repo, outside):
    write(repo / "a", "x\n")
    git(repo, "add", "a")
    git(repo, "commit", "-qm", "one\n\n")
    assert sourcelib.git_out(posix(repo), "log", "-1", "--format=%B") == "one"
    assert sourcelib.git_out(posix(repo), "status", "--porcelain") == ""
    assert sourcelib.git_out(posix(outside), "status", "--porcelain") is None


@pytest.mark.checks("shared/toplevel")
def test_toplevel(repo, outside, monkeypatch):
    (repo / "sub").mkdir()
    assert os.path.samefile(sourcelib.toplevel(posix(repo / "sub")), repo)
    assert sourcelib.toplevel(posix(outside)) == ""
    monkeypatch.chdir(repo / "sub")
    assert os.path.samefile(sourcelib.toplevel(None), repo)
    monkeypatch.chdir(outside)
    assert sourcelib.toplevel(None) == ""


@pytest.mark.checks("shared/wiki-root")
def test_wiki_root(repo, outside, monkeypatch):
    """Two callers, two messages: lint needs a work tree, install-source-file
    one with a CLAUDE.md."""
    monkeypatch.chdir(outside)
    with pytest.raises(lint.Die, match="not inside a git repo; run from a wiki."):
        lint.wiki_root()
    with pytest.raises(install_source.Die, match="not inside a git repo; run it from the wiki."):
        install_source.wiki_root()
    monkeypatch.chdir(repo)
    assert os.path.samefile(lint.wiki_root(), repo)
    with pytest.raises(install_source.Die, match="has no CLAUDE.md"):
        install_source.wiki_root()
    write(repo / "CLAUDE.md", "x\n")
    assert os.path.samefile(install_source.wiki_root(), repo)


@pytest.mark.checks("shared/no-copies")
def test_no_copies():
    """The shared helpers are defined once (wiki_settings.py the one home of
    clean_env and CONFIG); the guard stays off sourcelib and wiki_settings, and
    nothing below readers.py and reader_checks.py imports them."""
    own = {"hookjson.py": {"lower"}, "wiki_settings.py": {"clean_env", "CONFIG"},
           "sourcelib.py": {"read_text", "git", "git_out", "toplevel", "run_main", "Die", "home", "cache_dir"}}
    shared = {"lower", "_text", "read_text", "git", "git_out", "toplevel", "run_main", "Die", "home", "cache_dir",
              "clean_env", "CONFIG"}
    for f in sorted(SCRIPTS.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        defs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        defs |= {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
                 for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
        assert defs & shared == own.get(f.name, set()), f.name
    for name in ("guard.py", "guard_copilot.py"):
        guard = ast.parse((SCRIPTS / name).read_text(encoding="utf-8"))
        mods = {a.name for n in ast.walk(guard) if isinstance(n, ast.Import) for a in n.names}
        mods |= {n.module for n in ast.walk(guard) if isinstance(n, ast.ImportFrom)}
        assert "sourcelib" not in mods and not {"lint", "sources", "sync_status", "wiki_settings"} & mods, name
    # readers.py imports contract and sourcelib, reader_checks.py also
    # readers; never the reverse (nor the guard).
    for name, banned in (("guard.py", {"readers", "reader_checks"}), ("guard_copilot.py", {"readers", "reader_checks"}),
                         ("contract.py", {"readers", "reader_checks"}),
                         ("sourcelib.py", {"readers", "reader_checks"}), ("readers.py", {"reader_checks"})):
        tree = ast.parse((SCRIPTS / name).read_text(encoding="utf-8"))
        mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not banned & (mods | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}), name


@pytest.mark.checks("shared/guard-copilot-imports")
def test_guard_copilot_imports():
    """guard_copilot.py, a guard-side module guard.py imports: at run time
    it imports only contract and hookjson of the plugin's modules, never
    guard (no circular import); guard's names only under TYPE_CHECKING."""
    tree = ast.parse((SCRIPTS / "guard_copilot.py").read_text(encoding="utf-8"))
    mods = set()
    for n in tree.body:
        if isinstance(n, ast.If):
            continue  # if TYPE_CHECKING: annotation-only imports
        mods |= {a.name for a in n.names} if isinstance(n, ast.Import) else set()
        mods |= {n.module} if isinstance(n, ast.ImportFrom) else set()
    assert mods <= {"__future__", "re", "contract", "hookjson"}, mods
    assert all(isinstance(n.test, ast.Name) and n.test.id == "TYPE_CHECKING"
               for n in tree.body if isinstance(n, ast.If))


@pytest.mark.checks("shared/die-bound")
def test_die_bound():
    """Each script binds the one Die, so lint.Die and the others resolve."""
    for mod in (lint, install_source, wiki_check, sources, file_snapshot, ocr, decode_download, expand_saved,
                copilot_allows):
        assert mod.Die is sourcelib.Die, mod.__name__


def _fails(exc):
    def fn(argv):
        sourcelib.out("before")
        raise exc
    return fn


class _Refusal(Exception):
    pass


@pytest.mark.parametrize("fn, kw, rc, err", [
    pytest.param(_fails(sourcelib.Die("no such key")), {}, 1, b"p: no such key\n", id="shared/run-main-die"),
    pytest.param(_fails(_Refusal("mixed")), {"refusals": (_Refusal,)}, 1, b"p: mixed\n",
                 id="shared/run-main-refusal"),
    pytest.param(_fails(sourcelib.GitBashPath("/tmp/x is a Git Bash path")), {}, 3,
                 b"p: /tmp/x is a Git Bash path\n", id="shared/run-main-git-bash-path"),
    pytest.param(_fails(_Refusal("mixed")), {}, 3, b"p: internal error: _Refusal: mixed\n",
                 id="shared/run-main-internal"),
    pytest.param(_fails(KeyError("k")), {"internal": 1}, 1, b"p: internal error: KeyError: 'k'\n",
                 id="shared/run-main-internal-code"),
])
def test_run_main_errors(fn, kw, rc, err):
    """Each exit code and the prefix; stdout flushed before stderr."""
    r = call_main(lambda argv: sourcelib.run_main("p", fn, argv, **kw), ["a"])
    assert (r.rc, r.out, r.err) == (rc, b"before\n", err), r
    assert r.merged == b"before\n" + err, r


@pytest.mark.checks("shared/run-main-rc")
def test_run_main_rc():
    """fn's own exit code, with its argv."""
    def fn(argv):
        sourcelib.out(" ".join(argv))
        return 5
    r = call_main(lambda argv: sourcelib.run_main("p", fn, argv), ["a", "b"])
    assert (r.rc, r.out, r.err) == (5, b"a b\n", b""), r


@pytest.mark.checks("shared/run-main-flushes")
def test_run_main_flushes(monkeypatch):
    """stdout and its buffer are flushed at the end, also after a refusal."""
    flushed = []

    class Stdout:
        def __init__(self, name, buffer=None):
            self.name, self.buffer = name, buffer

        def flush(self):
            flushed.append(self.name)
    monkeypatch.setattr(sys, "stdout", Stdout("stdout", Stdout("stdout.buffer")))
    assert sourcelib.run_main("p", lambda argv: 0, []) == 0
    assert flushed == ["stdout", "stdout.buffer"]
    flushed.clear()
    monkeypatch.setattr(sourcelib, "err", lambda s: flushed.append("err: " + s))
    monkeypatch.setattr(sourcelib, "out", lambda s: None)
    assert sourcelib.run_main("p", _fails(sourcelib.Die("x")), []) == 1
    assert flushed == ["err: p: x", "stdout", "stdout.buffer"]


@pytest.mark.checks("shared/home")
def test_home(monkeypatch):
    monkeypatch.setenv("HOME", "C:\\Users\\u")
    assert home() == "C:/Users/u"
    monkeypatch.delenv("HOME")
    monkeypatch.setenv("USERPROFILE", "/home/u")
    assert home() == "/home/u"
    monkeypatch.delenv("USERPROFILE")
    with pytest.raises(sourcelib.Die, match="^HOME is not set.$"):
        home()


@pytest.mark.checks("shared/cache-dir")
def test_cache_dir(monkeypatch):
    monkeypatch.setenv("HOME", "/home/u")
    monkeypatch.delenv("USERPROFILE", raising=False)
    assert sourcelib.cache_dir("/w/my wiki", "notes") == "/home/u/.cache/wiki-sources/my wiki/notes"
    assert sourcelib.cache_dir("C:/w/wiki/", "k") == "/home/u/.cache/wiki-sources/wiki/k"
    monkeypatch.delenv("HOME")
    with pytest.raises(sourcelib.Die, match="^HOME is not set.$"):
        sourcelib.cache_dir("/w/wiki", "k")
