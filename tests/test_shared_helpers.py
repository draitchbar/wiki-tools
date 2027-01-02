"""The helpers the scripts share: lower() in hookjson.py (the
guard's lean import), plugin_arg() in contract.py, read_text(), replace_file(),
safe_git_args(), git(), git_out(), toplevel(), contracts_of() and the one main (run_main, Die,
home, cache_dir) in sourcelib.py; and a check that no script defines its
own copy again. And conftest.py's own shared
setup: its stand-ins for toplevel() and guard.git_top() against the real
ones (which every other test here gets), its copied repositories, its
Git Bash paths."""

import ast
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from wikiplugin.guard import contract, guard, hookjson
from wikiplugin.ingest import decode_download, expand_saved, file_snapshot, ocr
from wikiplugin.lint import lint
from wikiplugin.lint import model as lint_model
from wikiplugin.save import save
from wikiplugin.setup import copilot_allows, wiki_check
from wikiplugin.shared import sourcelib, validation
from wikiplugin.shared.sourcelib import home
from wikiplugin.sources import install_source, permissions, sources

import conftest
from conftest import (
    IS_WIN,
    SCRIPTS,
    call_main,
    cloud_on,
    git,
    msys,
    norm,
    posix,
    script_modules,
    short_name,
    write,
)

pytestmark = pytest.mark.usefixtures("real_git")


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
    assert lint_model.lower is hookjson.lower


@pytest.mark.checks("shared/read-text")
def test_read_text(tmp_path):
    p = tmp_path / "f.md"
    p.write_bytes(b"a\r\nb\xff\n")
    t = sourcelib.read_text(str(p))
    assert t == "a\r\nb\udcff\n"
    assert t.encode("utf-8", "surrogateescape") == b"a\r\nb\xff\n"
    assert sourcelib.read_text(str(tmp_path / "missing")) == ""
    assert sourcelib.read_text(str(tmp_path)) == ""


@pytest.mark.parametrize("make", [
    pytest.param(lambda p: None, id="shared/unreadable-missing"),
    pytest.param(lambda p: p.mkdir(parents=True), id="shared/unreadable-folder"),
])
def test_unreadable_is_empty(tmp_path, monkeypatch, make):
    """A sync log or user settings file that can't be read gives no keys, no rules."""
    monkeypatch.setattr(contract, "raw_home", lambda: posix(tmp_path))
    make(tmp_path / "raw/sync-log.md")
    make(tmp_path / ".claude/settings.json")
    assert validation.manual_keys(posix(tmp_path)) == []
    assert permissions.user_rules() == []


@pytest.mark.checks("shared/replace-file")
def test_replace_file(tmp_path, monkeypatch):
    p = write(tmp_path / "f", "old\n")
    p.chmod(0o640)
    sourcelib.replace_file(str(p), b"a\r\n\xff", ".t-")
    assert p.read_bytes() == b"a\r\n\xff"
    monkeypatch.chdir(tmp_path)
    sourcelib.replace_file("new", b"n", ".t-")  # no folder part: the current folder
    assert (tmp_path / "new").read_bytes() == b"n"
    assert sorted(os.listdir(tmp_path)) == ["f", "new"]
    if not IS_WIN:
        assert [stat.S_IMODE((tmp_path / n).stat().st_mode) for n in ("f", "new")] == [0o640, 0o600]


@pytest.mark.checks("shared/replace-file-fails")
@pytest.mark.parametrize("step", ["fdopen", "stat", "chmod", "replace"])
def test_replace_file_fails(tmp_path, monkeypatch, step):
    """A failed step on a read-only file: the file as it was, no temporary
    file left, also where a read-only file can't be deleted (Windows)."""
    p = write(tmp_path / "f", "old\n")
    p.chmod(stat.S_IREAD)
    real_unlink, real_step, real_stat = os.unlink, getattr(os, step), os.stat

    def unlink(f, *, dir_fd=None):
        if not real_stat(f).st_mode & stat.S_IWRITE:
            raise PermissionError(13, "Access is denied")
        real_unlink(f, dir_fd=dir_fd)

    def fail(f, *args, **kw):
        if step == "fdopen":
            os.close(f)
        elif step == "stat" and f != str(p):
            return real_step(f, *args, **kw)
        raise PermissionError(13, "refused")
    with monkeypatch.context() as m:
        m.setattr(os, "unlink", unlink)
        m.setattr(os.path, "exists", lambda f: True)
        m.setattr(os, step, fail)
        with pytest.raises(PermissionError, match="refused"):
            sourcelib.replace_file(str(p), b"new\n", ".t-")
    assert os.listdir(tmp_path) == ["f"]
    assert p.read_bytes() == b"old\n" and not p.stat().st_mode & stat.S_IWRITE
    p.chmod(0o600)


@pytest.mark.checks("shared/safe-git-args")
def test_safe_git_args():
    assert sourcelib.safe_git_args("/a b/off") == ["-c", "core.hooksPath=/a b/off", "-c", "http.sslVerify=true"]
    assert sourcelib.EMPTY_HOOKS == contract.PLUGIN + "/git-hooks-off"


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


# --- conftest.py's stand-ins for toplevel() and guard.git_top() -------------

def _repo(d):
    d.mkdir(parents=True, exist_ok=True)
    assert git(d, "init", "-q") == 0
    return d


def _config(text):
    def make(t):
        d = _repo(t / "r")
        with open(d / ".git/config", "ab") as f:
            f.write(text.replace("@T@", posix(t)).encode())
        return d
    return make


def _in_outer(name, fill):
    """A folder in a repository (r), its content made by fill."""
    def make(t):
        d = _repo(t / "r") / name
        d.mkdir()
        fill(d)
        return d
    return make


def _outer(t):
    return t / "r"


def _sub(t):
    d = _repo(t / "r") / "sub" / "deep"
    d.mkdir(parents=True)
    return d


def _committed(t):
    d = _repo(t / "r")
    git(d, "commit", "-q", "--allow-empty", "-m", "x")
    return d


def _worktree(t):
    git(_committed(t), "worktree", "add", "-q", posix(t / "wt"))
    (t / "wt" / "sub").mkdir()
    return t / "wt"


def _submodule(t):
    _committed(t)
    git(_repo(t / "super"), "-c", "protocol.file.allow=always", "submodule", "add", "-q", posix(t / "r"), "mod")
    return t / "super" / "mod"


def _link(target, link, folder=True):
    try:
        os.symlink(target, link, target_is_directory=folder)
    except (OSError, NotImplementedError):
        pytest.skip("no symlinks here")
    return link


def _git_link(t):
    _repo(t / "r")
    (t / "other").mkdir()
    _link(t / "r" / ".git", t / "other" / ".git")
    return t / "other"


def _elsewhere(t):
    (t / "elsewhere").mkdir()
    return _config("[core]\n\tworktree = @T@/elsewhere\n")(t)


def _bad_head(t):
    write(_repo(t / "r") / ".git/HEAD", "not a ref\n")
    return t / "r"


def _head_link(t):
    """HEAD a link to a file with a ref: git takes only a link to refs/..."""
    gd = _repo(t / "r") / ".git"
    (gd / "HEAD").rename(gd / "head-file")
    _link("head-file", gd / "HEAD", folder=False)
    return t / "r"


def _commondir(t):
    write(_repo(t / "r") / ".git/commondir", posix(_repo(t / "main")) + "/.git\n")
    return t / "r"


def _config_worktree(t):
    write(_worktree(t).parent / "r/.git/worktrees/wt/config.worktree", "[core]\n\tbare = false\n")
    return t / "wt"


def _dotdot(t):
    _sub(t)
    return posix(t) + "/r/sub/../sub/"


# (id, make(t) -> the folder asked about, want(t) -> its top or None for
# none, by). by "python": work_tree answers; "git": it must leave it to git.
LAYOUTS = [
    ("top", lambda t: _repo(t / "r"), _outer, "python"),
    ("subfolder", _sub, _outer, "python"),
    ("dotdot", _dotdot, _outer, "python"),
    ("detached", lambda t: git(_committed(t), "checkout", "-q", "--detach") or t / "r", _outer, "python"),
    ("nested", lambda t: _repo(_repo(t / "r") / "nested"), lambda t: t / "r" / "nested", "python"),
    ("worktree", _worktree, lambda t: t / "wt", "python"),
    ("worktree-subfolder", lambda t: _worktree(t) / "sub", lambda t: t / "wt", "python"),
    ("submodule", _submodule, lambda t: t / "super" / "mod", "git"),
    ("link-to-subfolder", lambda t: _link(_sub(t), t / "link"), _outer, "python"),
    ("git-folder-link", _git_link, lambda t: t / "other", "python"),
    ("empty-git", _in_outer("in", lambda d: (d / ".git").mkdir()), _outer, "python"),
    ("no-repo", lambda t: t, None, "python"),
    ("missing-folder", lambda t: _repo(t / "r") / "gone", None, "python"),
    ("a-file", lambda t: write(_repo(t / "r") / "f", "x"), None, "python"),
    # Left to git: anything but a full .git folder or a linked worktree.
    ("bare-below", _in_outer("bare.git", lambda d: git(d, "init", "-q", "--bare")), None, "git"),
    ("bare-below-inside", lambda t: _in_outer("bare.git", lambda d: git(d, "init", "-q", "--bare"))(t) / "refs",
     None, "git"),
    ("head-only", _in_outer("in", lambda d: write(d / ".git/HEAD", "ref: refs/heads/main\n")), _outer, "git"),
    ("no-refs", _in_outer("in", lambda d: _repo(d) and (d / ".git/refs").rename(d / ".git/gone")), _outer, "git"),
    ("junk-git-file", _in_outer("in", lambda d: write(d / ".git", "junk\n")), None, "git"),
    ("dangling-git-file", _in_outer("in", lambda d: write(d / ".git", "gitdir: ../gone\n")), None, "git"),
    ("head-no-ref", _bad_head, None, "git"),
    ("head-link", _head_link, None, "git"),
    ("commondir", _commondir, _outer, "git"),
    ("config-worktree", _config_worktree, lambda t: t / "wt", "git"),
    ("core-bare", _config("[core]\n\tbare = true\n"), None, "git"),
    ("core-bare-no-value", _config("[core]\n\tbare\n"), None, "git"),
    ("core-worktree", _elsewhere, lambda t: t / "elsewhere", "git"),
    ("bad-config", _config("[core\n"), None, "git"),
    ("inside-git", lambda t: _repo(t / "r") / ".git", None, "git"),
    ("inside-git-refs", lambda t: _repo(t / "r") / ".git" / "refs", None, "git"),
]


def _agree(p, want, by):
    """The two stand-ins and the two real functions say want for folder p."""
    p, want = posix(p), posix(os.path.realpath(want)) if want else ""
    assert [real(p) for real in (conftest.real_toplevel, conftest.real_git_top)] == [want, want]
    assert (conftest.fast_toplevel(p), conftest.fast_git_top(p)) == (want, want)
    assert conftest.work_tree(p) == (want if by == "python" else None)


@pytest.fixture
def ceiling(tmp_path, monkeypatch):
    """tmp_path, above which git doesn't look."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", posix(os.path.realpath(tmp_path.parent)))
    return tmp_path


@pytest.mark.parametrize("make, want, by", [pytest.param(*c[1:], id="shared/top-" + c[0]) for c in LAYOUTS])
def test_top_parity(ceiling, make, want, by):
    p = make(ceiling)
    _agree(p, want and want(ceiling), by)


@pytest.mark.checks("shared/top-current-folder")
def test_top_current_folder(ceiling, monkeypatch):
    monkeypatch.chdir(_sub(ceiling))
    want = posix(os.path.realpath(ceiling / "r"))
    for root in (None, "", "."):
        assert conftest.real_toplevel(root) == conftest.fast_toplevel(root) == want, root
    assert conftest.real_git_top("") == conftest.fast_git_top("") == ""


@pytest.mark.checks("shared/top-ceiling")
def test_top_ceiling(ceiling, monkeypatch):
    """A ceiling and the folders above it are not looked at, unless it is
    the folder asked about; a relative entry is left to git."""
    d = _sub(ceiling)
    real = posix(os.path.realpath(d))
    for stop, want, by in ((real, _outer, "python"), (os.path.dirname(real), None, "python"), ("r", _outer, "git")):
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", stop)
        _agree(d, want and want(ceiling), by)


@pytest.mark.checks("shared/top-environment")
def test_top_environment(ceiling, monkeypatch):
    """GIT_DIR, GIT_WORK_TREE alone, or no git on PATH: not the lookup's answer."""
    d, other = _repo(ceiling / "r"), _repo(ceiling / "other")
    with monkeypatch.context() as m:
        m.setenv("GIT_DIR", str(other / ".git"))
        m.setenv("GIT_WORK_TREE", str(other))
        _agree(d, other, "git")
        m.delenv("GIT_DIR")
        _agree(d, other, "git")
    monkeypatch.setenv("PATH", str(ceiling))
    assert conftest.work_tree(posix(d)) is None


@pytest.mark.checks("shared/top-git-bash-native")
def test_top_git_bash_native(ceiling, monkeypatch):
    """git_top opens a Git Bash folder (/c/x) through guard.native, and so
    does its stand-in: with native as on Windows, on every system."""
    d = _sub(ceiling)
    monkeypatch.setattr(guard, "native", lambda p: posix(d) if p == "/c/x" else p)
    want = posix(os.path.realpath(ceiling / "r"))
    assert guard.git_top("/c/x") == conftest.fast_git_top("/c/x") == want


@pytest.mark.checks("shared/top-git-bash-windows")
@pytest.mark.skipif(not IS_WIN, reason="Git Bash's /c/... form is Windows only")
def test_top_git_bash_windows(ceiling, monkeypatch):
    """The guard opens /c/...; toplevel, which has no such step, takes a
    path from / as Windows does: on the current drive."""
    d = posix(os.path.realpath(_sub(ceiling)))
    want = posix(os.path.realpath(ceiling / "r"))
    assert msys(d).startswith("/")
    assert guard.git_top(msys(d)) == conftest.fast_git_top(msys(d)) == want
    monkeypatch.chdir(ceiling)
    assert d[1:3] == ":/"
    assert conftest.real_toplevel(d[2:]) == conftest.fast_toplevel(d[2:]) == want


@pytest.mark.checks("shared/top-short-name-windows")
@pytest.mark.skipif(not IS_WIN, reason="8.3 names are Windows only")
def test_top_short_name_windows(short_names_tmp):
    d = _repo(short_names_tmp("top") / "a folder with a long name")
    _agree(short_name(d), d, "python")


@pytest.mark.checks("shared/top-drive-case-windows")
@pytest.mark.skipif(not IS_WIN, reason="drive letters are Windows only")
def test_top_drive_case_windows(ceiling):
    d = posix(_repo(ceiling / "r"))
    for p in (d[0].lower() + d[1:], d[0].upper() + d[1:]):
        _agree(p, d, "python")


@pytest.mark.checks("shared/top-real-call")
def test_top_real_call(repo, monkeypatch):
    """The real functions, which the stand-ins hide from most tests, ask
    git and return its answer; the stand-ins don't start it here."""
    seen = []

    def run(argv, **kw):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, b"/the/answer\n", b"")
    monkeypatch.setattr(subprocess, "run", run)
    d = posix(repo)
    assert (sourcelib.toplevel(d), guard.git_top(d)) == ("/the/answer", "/the/answer")
    assert seen == [["git", "-C", d, "rev-parse", "--show-toplevel"]] * 2
    assert conftest.fast_toplevel(d) == conftest.fast_git_top(d) == posix(os.path.realpath(repo))
    assert len(seen) == 2


# --- conftest.py's copied repositories and paths ----------------------------

def _git_out(d, *args):
    return subprocess.run(["git", "-C", str(d)] + list(args), stdout=subprocess.PIPE, check=True).stdout.decode()


@pytest.mark.checks("shared/init-copy")
def test_init_copy(tmp_path):
    """git(d, "init", "-q"): a copy of git's own new repository, that git's
    maintenance settings aside; each its own."""
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    a.mkdir()
    assert git(a, "init", "-q") == git(tmp_path, "init", "-q", "b") == git(tmp_path, "init", "-q", "--template=", "c") == 0
    assert conftest._but_config(a / ".git") == conftest._but_config(b / ".git") == conftest._but_config(c / ".git")
    assert (a / ".git/config").read_text() == (c / ".git/config").read_text() + conftest.NO_MAINTENANCE
    git(a, "commit", "-q", "--allow-empty", "-m", "x")
    git(tmp_path, "init", "-q", "d")
    assert conftest._but_config(tmp_path / "d" / ".git") == conftest._but_config(b / ".git")
    assert git(a, "init", "-q") == 0 and _git_out(a, "log", "--format=%s") == "x\n"  # a repository stays


# Each attributes file after the same files without it, on a file whose
# committed bytes it changes: the line ends, the $Id$ text.
_NOTE = '{"note": "$Id: x$"}\n'
CLOUD_FILES = [
    ({}, None),
    ({".gitignore": ".claude/settings.wiki.json\n"}, ".claude/settings.wiki.json\n!.claude/settings.wiki.json\n"),
    ({".gitignore": "x"}, "x"),
    ({".gitignore": "x\r\n"}, "x\n"),
    ({".gitignore": "x\r\n", ".gitattributes": "* text\n"}, "x\n"),
    ({".claude/settings.wiki.json": _NOTE}, None),
    ({".claude/settings.wiki.json": _NOTE, ".claude/.gitattributes": "*.json ident\n"}, None),
    ({".claude/.gitignore": "settings.wiki.json\n"}, "!.claude/settings.wiki.json\n"),
]


@pytest.mark.checks("shared/cloud-on-copy")
def test_cloud_on_copy(tmp_path):
    """The copied commit is the one git makes, for each set of files; a wiki
    with an edited .git gets the real one, and nothing passes from one wiki
    to the next with the same files."""
    seen = set()
    for i, (files, ignore) in enumerate(CLOUD_FILES):
        ds = [_repo(tmp_path / ("%s%d" % (n, i))) for n in ("edited", "first", "second")]
        write(ds[0] / ".git/hooks/post-commit", "#!/bin/sh\n")
        write(ds[0] / ".git/info/exclude", "secret\n")
        for d in ds:
            for name, text in files.items():
                write(d / name, text)
            cloud_on(d)
            assert ((d / ".gitignore").read_text() if (d / ".gitignore").exists() else None) == ignore
            if d is ds[1]:
                write(d / ".git/hooks/post-commit", "#!/bin/sh\n")
                write(d / ".git/info/exclude", "secret\n")
        commits = [_git_out(d, "log", "--format=%an %s", "--root", "--raw", "--no-abbrev") for d in ds]
        assert commits[0] == commits[1] == commits[2] and commits[0].startswith("t cloud sessions on\n"), commits
        assert "settings.wiki.json" in commits[0]
        seen.add(commits[0])
        assert _git_out(ds[2], "status", "--porcelain", "--", ".claude/settings.wiki.json", ".gitignore") == ""
        assert [(d / ".git/hooks/post-commit").exists() and (d / ".git/info/exclude").read_text() == "secret\n"
                for d in ds] == [True, True, False]
        assert not (ds[2] / ".git/info").exists()
    assert len(seen) == len(CLOUD_FILES)  # each file in the key counts
    # The files of the first set, with a line of its own in .git/config.
    d = _repo(tmp_path / "configured")
    with open(d / ".git/config", "ab") as f:
        f.write(b"[own]\n\tline = 1\n")
    config = (d / ".git/config").read_bytes()
    cloud_on(d)
    assert (d / ".git/config").read_bytes() == config
    assert _git_out(d, "log", "--format=%s") == "cloud sessions on\n"
    # The same, but its own .git ignores the settings file.
    d = _repo(tmp_path / "excluded")
    write(d / ".git/info/exclude", ".claude/settings.wiki.json\n")
    cloud_on(d)
    assert (d / ".gitignore").read_text() == "!.claude/settings.wiki.json\n"


def _short_names(monkeypatch, tmp_path, makes):
    """conftest's short_names_tmp as on Windows: makes(folder) says whether
    the folder's volume makes 8.3 names; the system's temp folder is
    tmp_path/system, pytest's tmp_path/pytest."""
    monkeypatch.setattr(conftest, "IS_WIN", True)
    monkeypatch.setattr(conftest, "_makes_short_names", lambda d: makes(posix(d)))
    (tmp_path / "system").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "system"))

    def mktemp(name):
        (tmp_path / "pytest" / name).mkdir(parents=True)
        return tmp_path / "pytest" / name
    return conftest._short_names(mktemp)


@pytest.mark.checks("shared/short-names-pytest")
def test_short_names_pytest(monkeypatch, tmp_path):
    new = next(_short_names(monkeypatch, tmp_path, lambda d: True))
    assert new("a") == tmp_path / "pytest" / "a"
    assert not list((tmp_path / "system").iterdir())


@pytest.mark.checks("shared/short-names-fallback")
def test_short_names_fallback(monkeypatch, tmp_path):
    """Only the system's volume makes them (not pytest's, asked in its
    short-names folder): new folders there, removed at the
    end, a read-only file too (deleting one fails, as on Windows)."""
    gen = _short_names(monkeypatch, tmp_path, lambda d: not d.endswith("/short-names"))
    new = next(gen)
    a, b = new("a"), new("a")
    assert a != b and a.is_dir() and b.is_dir()
    assert a.parent.parent == b.parent.parent == Path(os.path.realpath(tmp_path / "system"))
    write(a / "object", "x").chmod(stat.S_IREAD)
    real = os.unlink

    def unlink(p, *, dir_fd=None):
        if not os.stat(p, **({} if dir_fd is None else {"dir_fd": dir_fd})).st_mode & stat.S_IWRITE:
            raise PermissionError(13, "read-only", p)
        real(p, **({} if dir_fd is None else {"dir_fd": dir_fd}))
    monkeypatch.setattr(os, "unlink", unlink)
    assert next(gen, None) is None
    assert not list((tmp_path / "system").iterdir())


@pytest.mark.checks("shared/short-names-long-spelling")
def test_short_names_long_spelling(monkeypatch, tmp_path):
    """The system's temp folder under another name (a link here, an 8.3 name
    on a Windows runner): the new folder comes back resolved."""
    gen = _short_names(monkeypatch, tmp_path, lambda d: not d.endswith("/short-names"))
    monkeypatch.setattr(tempfile, "tempdir", str(_link(tmp_path / "system", tmp_path / "alias")))
    a = next(gen)("a")
    assert posix(a) == posix(os.path.realpath(a))
    gen.close()


@pytest.mark.checks("shared/short-names-none")
def test_short_names_none(monkeypatch, tmp_path):
    """No volume makes them: a failure in CI, a skip elsewhere."""
    new = next(_short_names(monkeypatch, tmp_path, lambda d: False))
    for ci, want in (("true", pytest.fail.Exception), (None, pytest.skip.Exception)):
        if ci:
            monkeypatch.setenv("CI", ci)
        else:
            monkeypatch.delenv("CI")
        # Both caught: a skip let through would skip this test, not fail it.
        with pytest.raises((pytest.fail.Exception, pytest.skip.Exception), match="8.3") as e:
            new("a")
        assert e.type is want, ci


@pytest.mark.checks("shared/cygpath-windows")
@pytest.mark.skipif(not IS_WIN, reason="Git Bash's paths are Windows only")
def test_cygpath_windows(tmp_path):
    """A path below the worker's temp folder, spelled without asking cygpath."""
    p = posix(tmp_path) + "/a b/f"
    assert conftest._BASE and p.startswith(posix(conftest._BASE) + "/")
    assert conftest._cygpath(p) == conftest._cygpath_ask(p) != ""
    assert norm(conftest._cygpath_ask(p), tmp_path) == "@TMP@/a b/f"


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


@pytest.mark.parametrize("argv, want", [
    pytest.param([], (None, []), id="shared/plugin-arg-none"),
    pytest.param(["--plugin"], (None, ["--plugin"]), id="shared/plugin-arg-alone"),
    pytest.param(["--plugin", "/p", "list"], ("/p", ["list"]), id="shared/plugin-arg-folder"),
    pytest.param(["--plugin", ""], ("", []), id="shared/plugin-arg-empty"),
    pytest.param(["--plugin", "/p", "--plugin", "/q"], ("/p", ["--plugin", "/q"]), id="shared/plugin-arg-repeated"),
    pytest.param(["list", "--plugin", "/p"], (None, ["list", "--plugin", "/p"]), id="shared/plugin-arg-later"),
    pytest.param(["--plugin=/p"], (None, ["--plugin=/p"]), id="shared/plugin-arg-equals"),
])
def test_plugin_arg(argv, want):
    """Only a leading --plugin with a folder counts, once, as given."""
    given = list(argv)
    assert contract.plugin_arg(argv) == want
    assert argv == given


@pytest.mark.checks("shared/contracts-of")
def test_contracts_of(tmp_path):
    """The keys as given, in their order (one with a space too); a type that
    doesn't resolve, or no instance file, is skipped; one key at a time."""
    root, plugin = posix(tmp_path / "w"), posix(tmp_path / "p")
    std = write(tmp_path / "p/sources/notes/SOURCE.md", "---\naccess: tools\n---\n")
    for k, t in (("b", "notes"), ("odd", "nosuch"), ("a c", "notes")):
        write(tmp_path / ("w/.claude/sources/instances/%s.md" % k), "---\ntype: %s\n---\n" % t)
    asked = []

    def keys():
        for k in ("b", "odd", "gone", "a c"):
            asked.append(k)
            yield k
    got = sourcelib.contracts_of(root, plugin, keys())
    assert asked == []
    assert next(got) == ("b", contract.instance_dir(root) + "/b.md", posix(std))
    assert asked == ["b"]
    assert list(got) == [("a c", contract.instance_dir(root) + "/a c.md", posix(std))]


@pytest.mark.parametrize("mod, sink, args, native", [
    pytest.param(save, "run", [], False, id="shared/plugin-given-save"),
    pytest.param(install_source, "check", ["check", "t", "d"], True, id="shared/plugin-given-install-source"),
    pytest.param(lint, "report", [], True, id="shared/plugin-given-lint"),
])
def test_plugin_given(tmp_path, monkeypatch, mod, sink, args, native):
    """The folder after --plugin is the plugin used; without it, the script's own."""
    (tmp_path / "wiki").mkdir()
    seen = []

    def stub(*a):
        seen.append(a[-1])
        return ("", 0) if mod is lint else 0

    monkeypatch.setattr(mod, sink, stub)
    if mod is lint:
        monkeypatch.setattr(lint, "wiki_root", lambda: str(tmp_path))
    given = posix(tmp_path / "plug")
    for argv in (["--plugin", given, *args], args):
        r = call_main(mod.main, argv, cwd=tmp_path)
        assert r.rc == 0, r
    assert seen == [sourcelib.native(given) if native else given, contract.PLUGIN]


def _skips_contract_error(loop):
    """A for loop with a `try:` whose ContractError handler only continues."""
    return any(h.type is not None and "ContractError" in ast.unparse(h.type)
               and len(h.body) == 1 and isinstance(h.body[0], ast.Continue)
               for t in ast.walk(loop) if isinstance(t, ast.Try) for h in t.handlers)


def _is_empty(value):
    """A literal "", [], () or {}. Not None, which tells a file that can't be
    read from an empty one; read_text() can't."""
    return ((isinstance(value, ast.Constant) and value.value == "")
            or (isinstance(value, (ast.List, ast.Tuple)) and not value.elts)
            or (isinstance(value, ast.Dict) and not value.keys))


def _reads_text(block):
    """A `try:` that opens a file "rb" and decodes with surrogateescape, and
    whose OSError handler only returns or assigns an empty value."""
    calls = [n for s in block.body for n in ast.walk(s) if isinstance(n, ast.Call)]
    opens = any(isinstance(c.func, ast.Name) and c.func.id == "open" and "'rb'" in map(ast.unparse, c.args) for c in calls)
    decodes = any(isinstance(c.func, ast.Attribute) and c.func.attr == "decode" and "surrogateescape" in ast.unparse(c)
                  for c in calls)
    return opens and decodes and any(
        h.type is not None and "OSError" in ast.unparse(h.type) and len(h.body) == 1
        and isinstance(h.body[0], (ast.Return, ast.Assign)) and _is_empty(h.body[0].value) for h in block.handlers)


def inline_copies(tree):
    """The helpers written out in a module, one entry per place: the text
    "--plugin", a loop that skips unreadable contracts, a whole file read as
    text where one that can't be read counts as empty."""
    found = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and n.value == "--plugin":
            found.append("plugin_arg")
        elif isinstance(n, ast.For) and _skips_contract_error(n):
            found.append("contracts_of")
        elif isinstance(n, ast.Try) and _reads_text(n):
            found.append("read_text")
    return sorted(found)


READ = """try:
    with open(p, "rb") as fh:
        text = fh.read().decode("utf-8", errors="surrogateescape")
except OSError:
    %s
"""


@pytest.mark.parametrize("text, want", [
    pytest.param('if argv[:1] == ["--plugin"] and len(argv) > 1:\n    pass\n', ["plugin_arg"],
                 id="shared/inline-plugin"),
    pytest.param('if len(argv) > 1 and argv[0] == "--plugin":\n    pass\n', ["plugin_arg"],
                 id="shared/inline-plugin-first"),
    pytest.param('bad = any(a.startswith("--plugin=") for a in argv)\n', [], id="shared/inline-plugin-near-miss"),
    pytest.param("for k in keys:\n    try:\n        c = load(k)\n    except contract.ContractError:\n"
                 "        continue\n    use(c)\n", ["contracts_of"], id="shared/inline-contracts"),
    pytest.param("for k in keys:\n    if k:\n        try:\n            c = load(k)\n"
                 "        except contract.ContractError:\n            continue\n", ["contracts_of"],
                 id="shared/inline-contracts-nested"),
    pytest.param("for k in keys:\n    try:\n        c = load(k)\n    except contract.ContractError:\n"
                 "        out(k)\n        continue\n    use(c)\n", [], id="shared/inline-contracts-near-miss"),
    pytest.param(READ % "return []", ["read_text"], id="shared/inline-read-text"),
    pytest.param(READ % 'text = ""', ["read_text"], id="shared/inline-read-text-assigned"),
    pytest.param('with open(p, "rb") as fh:\n    text = fh.read().decode("utf-8", errors="surrogateescape")\n', [],
                 id="shared/inline-read-text-no-try"),
    pytest.param(READ % "raise Die(p) from None", [], id="shared/inline-read-text-raises"),
    pytest.param(READ % "return None", [], id="shared/inline-read-text-none"),
])
def test_inline_copies(text, want):
    assert inline_copies(ast.parse(text)) == want


@pytest.mark.checks("shared/no-copies")
def test_no_copies():
    """The shared helpers are defined once (wiki_settings.py the one home of
    clean_env and CONFIG), nor written out inline. Who may import whom:
    test_structure.py."""
    own = {"wikiplugin/guard/hookjson.py": {"lower"}, "wikiplugin/guard/contract.py": {"plugin_arg"}, "wikiplugin/shared/wiki_settings.py": {"clean_env", "CONFIG"},
           "wikiplugin/shared/sourcelib.py": {"read_text", "replace_file", "git", "git_out", "toplevel", "run_main", "Die", "home", "cache_dir",
                            "contracts_of"}}
    shared = {"lower", "_text", "read_text", "replace_file", "git", "git_out", "toplevel", "run_main", "Die", "home", "cache_dir",
              "clean_env", "CONFIG", "plugin_arg", "contracts_of"}
    # guard.py refuses --plugin; sources.py's one loop goes over types, not instances;
    # contract.py (read_lines) is loaded by the guard and can't import sourcelib.py.
    inline = {"wikiplugin/guard/contract.py": ["plugin_arg", "read_text"], "wikiplugin/guard/guard.py": ["plugin_arg"],
              "wikiplugin/shared/sourcelib.py": ["contracts_of", "read_text"],
              "wikiplugin/sources/sources.py": ["contracts_of"]}
    for name, f in script_modules().items():
        tree = ast.parse(f.read_text(encoding="utf-8"))
        defs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        defs |= {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
                 for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
        assert defs & shared == own.get(name, set()), name
        assert inline_copies(tree) == inline.get(name, []), name


@pytest.mark.checks("shared/guard-copilot-imports")
def test_guard_copilot_imports():
    """guard/copilot.py, which guard.py imports: at run time it imports only
    contract and hookjson of the plugin's modules, never guard (no circular
    import); guard's names only under TYPE_CHECKING."""
    tree = ast.parse((SCRIPTS / "wikiplugin/guard/copilot.py").read_text(encoding="utf-8"))
    mods = set()
    for n in tree.body:
        if isinstance(n, ast.If):
            continue  # if TYPE_CHECKING: annotation-only imports
        mods |= {a.name for a in n.names} if isinstance(n, ast.Import) else set()
        mods |= {"%s.%s" % (n.module, a.name) for a in n.names} if isinstance(n, ast.ImportFrom) else set()
    assert {m for m in mods if not m.startswith("wikiplugin.")} <= {"__future__.annotations", "re"}, mods
    assert {".".join(m.split(".")[:3]) for m in mods if m.startswith("wikiplugin.")} == {
        "wikiplugin.guard.contract", "wikiplugin.guard.hookjson"}, mods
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
